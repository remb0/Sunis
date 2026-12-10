"""Home Assistant events, weather data, motor dispatch and diagnostics."""
from collections import deque
from dataclasses import asdict
from datetime import timedelta
import asyncio
import logging
import math

from homeassistant.core import Context, callback
from homeassistant.helpers.event import async_track_state_change_event, async_track_utc_time_change
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .engine import decide, update_weather_clock
from .settings import DOMAIN, SOURCE_DEFS, validate

_LOGGER = logging.getLogger(__name__)
_SPEED = {"km/h": 1, "km/u": 1, "m/s": 3.6, "mph": 1.609344, "kn": 1.852}


def number(value):
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (ValueError, TypeError):
        return None


class Controller:
    """Persist configuration, process evaluations serially and expose the trace."""

    def __init__(self, hass, entry, saved=None):
        saved = saved or {}
        self.hass = hass
        self.entry = entry
        self.store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}")
        self.settings = validate(saved.get("settings", entry.data))
        self.revision = saved.get("revision", 0)
        self.mode = saved.get("mode", "shadow")
        self.override = saved.get("override")
        self.history = deque(saved.get("history", []), maxlen=100)
        self.clock = {"weather_latched": True}
        self.snapshot = {}
        self.lock = asyncio.Lock()
        self.listeners = set()
        self.remove_entities = None
        self.remove_tick = None
        self.pending = None
        self.next_cause = None
        self.last_signature = None
        self.last_comfort = None
        self.comfort_since = 0
        self.last_sent = saved.get("last_sent", 0)
        self.command = saved.get("command")
        self.last_export = 0
        self.external_tasks = set()
        self.external_errors = {}
        self.context = None

    def start(self):
        self.subscribe_sources()
        self.remove_tick = async_track_utc_time_change(self.hass, self.tick, second=0)
        self.schedule("Start of herladen")

    async def stop(self):
        for remove in (self.remove_entities, self.remove_tick):
            if remove:
                remove()
        if self.pending:
            self.pending.cancel()
            await asyncio.gather(self.pending, return_exceptions=True)
        for task in self.external_tasks:
            task.cancel()
        if self.external_tasks:
            await asyncio.gather(*self.external_tasks, return_exceptions=True)
        await self.store.async_save(self.data_to_store())

    @callback
    def subscribe_sources(self):
        if self.remove_entities:
            self.remove_entities()
        sources = {self.settings[key + "_entity"] for key in SOURCE_DEFS} - {""}
        self.remove_entities = async_track_state_change_event(self.hass, sources, self.state_event)

    @callback
    def state_event(self, event):
        self.schedule(event.data["entity_id"])

    @callback
    def tick(self, _now):
        self.schedule("Minuutcontrole")

    @callback
    def schedule(self, cause):
        self.next_cause = cause
        if not self.pending or self.pending.done():
            self.pending = self.hass.async_create_task(self.process_updates())

    async def process_updates(self):
        while self.next_cause:
            cause = self.next_cause
            self.next_cause = None
            await self.evaluate(cause)

    def data_to_store(self):
        return dict(settings=self.settings, revision=self.revision, mode=self.mode,
                    override=self.override, history=list(self.history),
                    last_sent=self.last_sent, command=self.command)

    def state(self, settings, key):
        entity_id = settings[key + "_entity"]
        return self.hass.states.get(entity_id) if entity_id else None

    def readings(self, settings, now):
        result = {}
        for key in ("wind", "gust", "rain", "local_wind", "inside", "outside", "irradiance", "uv"):
            state = self.state(settings, key)
            if not state or state.state in ("unknown", "unavailable"):
                continue
            if key in ("wind", "gust", "rain"):
                reported = getattr(state, "last_reported", state.last_updated)
                if (now - reported).total_seconds() > 60 * settings["weather_age"]:
                    continue
            if key == "local_wind":
                if state.state in ("on", "off"):
                    result[key] = state.state == "on"
                continue
            value = number(state.state)
            if value is None:
                continue
            unit = state.attributes.get("unit_of_measurement")
            if key in ("wind", "gust"):
                multiplier = _SPEED.get(unit)
                if multiplier is None or value < 0:
                    continue
                value *= multiplier
            elif key in ("inside", "outside"):
                if unit == "°F":
                    value = (value - 32) * 5 / 9
                elif unit != "°C":
                    continue
            elif key in ("rain", "irradiance"):
                units = {"rain": {"mm"}, "irradiance": {"W/m²", "W/m2", "W/m^2"}}
                if unit not in units[key] or value < 0:
                    continue
            result[key] = round(value, 3)
        sun = self.state(settings, "sun")
        if sun and sun.state not in ("unknown", "unavailable"):
            result.update({key: number(sun.attributes.get(key)) for key in ("azimuth", "elevation")})
        return result

    def cover_snapshot(self, settings):
        state = self.state(settings, "cover")
        return (state.state, state.attributes.get("current_position")) if state else ("unavailable", None)

    def override_target(self, now):
        return self.override["target"] if self.override and self.override["until"] > now else None

    def decision(self, settings, now, clock, cover):
        readings = self.readings(settings, now)
        args = (settings, readings, now, cover, clock)
        override = self.override_target(now.timestamp())
        first = decide(*args, override=override)
        update_weather_clock(clock, first, now.timestamp())
        current = decide(*args, override=override)
        if current.code not in {"weather_alarm", "weather_missing", "weather_wait"}:
            good_since = clock.get("weather_good_since")
            if good_since is not None and now.timestamp() - good_since >= 60 * settings["weather_clear"]:
                clock["weather_latched"] = False
        return current

    def preview(self, draft):
        now = dt_util.now()
        proposed = validate(draft)
        return {
            key: asdict(self.decision(settings, now, self.clock.copy(), self.cover_snapshot(settings)[0]))
            for key, settings in (("current", self.settings), ("draft", proposed))
        }

    async def update(self, operation, value, revision, context):
        async with self.lock:
            if operation == "settings":
                if revision != self.revision:
                    raise ValueError("De instellingen zijn intussen gewijzigd. Laad de actuele waarden opnieuw.")
                settings = validate(value)
                if self.mode != "shadow" and settings["cover_entity"] != self.settings["cover_entity"]:
                    raise ValueError("Kies Schaduw voordat je het gekoppelde scherm wijzigt.")
                await self.store.async_save({**self.data_to_store(), "settings": settings, "revision": self.revision + 1})
                changed = {key for key, value in settings.items() if value != self.settings[key]}
                self.settings = settings
                self.revision += 1
                if changed & {"wind_entity", "wind_limit", "gust_entity", "gust_limit", "rain_entity",
                              "rain_limit", "local_wind_entity", "weather_age", "cover_entity",
                              "wind_release", "gust_release"}:
                    self.clock = {"weather_latched": True}
                if changed - {"notify_service", "notify_enabled", "notify_shadow", "dashboard_path",
                              "sheets_entry", "sheets_interval", "weather_entity"}:
                    self.last_comfort = None
                if any(key.endswith("_entity") for key in changed):
                    self.subscribe_sources()
            elif operation == "mode":
                if value not in ("shadow", "automatic", "paused"):
                    raise ValueError("Onbekende modus.")
                if value == "automatic":
                    cover = self.state(self.settings, "cover")
                    if not cover or cover.state in ("unavailable", "unknown") or cover.attributes.get("supported_features", 0) & 3 != 3:
                        raise ValueError("Het scherm moet bereikbaar zijn en uitschuiven én intrekken ondersteunen.")
                    if any(item["ok"] is None for item in self.preview(self.settings)["current"]["checks"]
                           if item["group"] == "Weer" and item["active"]):
                        raise ValueError("Controleer eerst de essentiële weerbronnen.")
                await self.store.async_save({**self.data_to_store(), "mode": value, "override": None})
                self.mode = value
                self.override = None
                self.last_comfort = None
            elif operation == "override":
                if self.mode != "automatic":
                    raise ValueError("Kies Automatisch voor tijdelijke bediening.")
                if value not in ("open", "closed", "clear"):
                    raise ValueError("Onbekende handmatige keuze.")
                now = dt_util.now()
                midnight = dt_util.start_of_local_day(now.date() + timedelta(days=1))
                expiry = (now.timestamp() + 60 * self.settings["override_minutes"] if value == "open"
                          else midnight.timestamp())
                override = None if value == "clear" else {"target": value, "until": expiry}
                await self.store.async_save({**self.data_to_store(), "override": override})
                self.override = override
            self.context = context
        await self.evaluate({"settings": "Instellingen", "mode": "Modus", "override": "Handmatige keuze"}[operation])

    async def evaluate(self, cause):
        async with self.lock:
            now = dt_util.now()
            epoch = now.timestamp()
            settings = self.settings
            cover, position = self.cover_snapshot(settings)
            decision = self.decision(settings, now, self.clock, cover)
            if self.override and self.override_target(epoch) is None:
                self.override = None
                self.store.async_delay_save(self.data_to_store, 2)
            if decision.target != self.last_comfort or decision.priority:
                self.last_comfort = None if decision.priority else decision.target
                self.comfort_since = epoch
            hold_until = 0 if decision.priority else max(
                self.last_sent + 60 * settings["cooldown"],
                self.comfort_since + (0 if decision.code == "manual_open" else 60 * settings["stable"]),
            )
            weather_priority = decision.code in {"weather_alarm", "weather_missing", "weather_wait"}
            may_send = self.mode == "automatic" or (self.mode == "paused" and weather_priority)
            target = decision.target
            moving_towards = (cover, target) in {("opening", "open"), ("closing", "closed")}
            at_target = cover == target and (position is None or position == (100 if target == "open" else 0))
            action = "Geen beweging nodig"
            event = None
            if self.command and self.command["state"] == "verzonden":
                requested = self.command["target"]
                reached = cover == requested and (position is None or position == (100 if requested == "open" else 0))
                if reached:
                    self.command["state"] = "stand gemeld"
                    event = ("Stand gemeld", self.command["reason"])
                elif epoch - self.command["timestamp"] >= 120:
                    self.command["state"] = "stand niet bevestigd"
                    event = ("Stand niet bevestigd", self.command["reason"])
            signature = (self.mode, decision.code, decision.reason, target, self.override_target(epoch))
            changed = signature != self.last_signature
            if changed:
                self.last_signature = signature
                self.log(now, "Besluit", decision.reason, target, cover, cause)
            if event:
                self.log(now, *event, self.command["target"], cover, cause)
            if not may_send:
                action = "Schaduwmodus" if self.mode == "shadow" else "Gepauzeerd"
            elif target == "hold":
                action = "Wacht op de weerbron"
            elif target == "open" and cover in ("unknown", "unavailable"):
                action = "Scherm niet beschikbaar voor uitschuiven"
            elif moving_towards:
                action = "Scherm beweegt"
            elif not at_target and target in ("open", "closed"):
                same_request = self.command and self.command["target"] == target
                retry_at = self.command["timestamp"] + 120 if same_request else 0
                failed_at = self.command["timestamp"] if self.command and self.command["state"] == "fout" else 0
                wait_until = max(hold_until, retry_at, failed_at + 60)
                if epoch >= wait_until:
                    service = "open_cover" if target == "open" else "close_cover"
                    try:
                        await self.hass.services.async_call("cover", service,
                            {"entity_id": settings["cover_entity"]}, blocking=False,
                            context=self.context or Context())
                    except Exception:
                        _LOGGER.exception("Sunis cover command could not be dispatched")
                        action = "Motorverzoek mislukt"
                        status = "fout"
                    else:
                        self.last_sent = epoch
                        action = "Motorverzoek verzonden"
                        status = "verzonden"
                    self.command = dict(target=target, state=status, timestamp=epoch, reason=decision.reason)
                    self.log(now, action, decision.reason, target, cover, cause)
                    self.notify(action, decision.reason)
                    event = (action, decision.reason)
                else:
                    action = "Wachttijd actief"
                    hold_until = wait_until

            if changed and self.mode == "shadow" and settings["notify_shadow"]:
                self.notify("Sunis · Schaduw", decision.reason, shadow=True)
            sun_weather = self.state(settings, "weather")
            self.snapshot = dict(
                **asdict(decision), cover=cover, position=position, mode=self.mode,
                action=action, hold_until=hold_until if "Wachttijd" in action else 0,
                override=self.override, command=self.command, updated=epoch,
                weather=sun_weather.state if sun_weather else None,
                errors=self.external_errors.copy(),
            )
            if changed or event:
                self.store.async_delay_save(self.data_to_store, 2)
            interval = settings["sheets_interval"]
            due = bool(interval and epoch - self.last_export >= interval * 60)
            if settings["sheets_entry"] and (changed or event or due):
                self.export(now, decision, cover)
            for listener in self.listeners.copy():
                listener()
            self.context = None

    def log(self, now, action, reason, target, cover, cause):
        self.history.appendleft(dict(at=now.isoformat(), action=action, reason=reason,
                                     target=target, cover=cover, mode=self.mode, cause=cause))

    def notify(self, title, reason, shadow=False):
        settings = self.settings
        service = settings["notify_service"]
        if not service or (not shadow and not settings["notify_enabled"]):
            return
        self.side_effect("Meldingen", "notify", service.split(".", 1)[1], self.notification_data(title, reason))

    def notification_data(self, title, reason):
        data = {"title": title, "message": reason}
        path = self.settings["dashboard_path"]
        if path:
            data["data"] = {
                "clickAction": path,
                "url": path,
                "actions": [{"action": "URI", "title": "Open Sunis", "uri": path}],
            }
        return data

    def export(self, now, decision, cover):
        data = dict(Date=now.strftime("%Y-%m-%d"), Time=now.strftime("%H:%M:%S"),
                    Mode=self.mode, Cover=cover, Target=decision.target, Reason=decision.reason)
        for check in decision.checks:
            key = check["key"]
            data[key] = "" if check["actual"] is None else str(check["actual"])
            data[key + "_criterion"] = check["criterion"]
            data[key + "_ok"] = "" if check["ok"] is None else str(check["ok"])
        self.side_effect("Google Sheets", "google_sheets", "append_sheet",
                         {"config_entry": self.settings["sheets_entry"], "data": data})
        self.last_export = now.timestamp()

    def side_effect(self, key, domain, service, data):
        async def send():
            try:
                await asyncio.wait_for(self.hass.services.async_call(domain, service, data, blocking=True), 20)
            except Exception:
                _LOGGER.warning("Sunis %s call failed", key, exc_info=True)
                self.external_errors[key] = "Uitvoering mislukt. Controleer het Home Assistant-logboek."
            else:
                self.external_errors.pop(key, None)

        # A stalled external integration cannot accumulate unbounded tasks or delay cover commands.
        if len(self.external_tasks) < 8:
            task = self.hass.async_create_task(send())
            self.external_tasks.add(task)
            task.add_done_callback(self.external_tasks.discard)
