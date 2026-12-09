"""Deterministic decisions. No Home Assistant APIs or side effects."""
from dataclasses import dataclass
from datetime import time

@dataclass(frozen=True)
class Decision:
    target: str
    code: str
    reason: str
    checks: list
    steps: list
    priority: bool = False
    wait_until: float = 0


def in_range(value, start, end):
    return start <= value <= end if start <= end else value >= start or value <= end


def decide(settings, readings, now, cover, runtime, *, override=None):
    """Return a desired cover state and all criteria for this sample."""
    checks = []
    steps = []

    def add(key, label, ok, actual, criterion, group, active=True):
        checks.append(dict(key=key, label=label, ok=ok, actual=actual,
                           criterion=criterion, group=group, active=active))

    weather = [
        ("wind", "Windsnelheid", settings["wind_limit"], "km/u", True),
        ("gust", "Windvlagen", settings["gust_limit"], "km/u", settings["gust_limit"] is not None),
        ("rain", "Verwachte regen", settings["rain_limit"], "mm", True),
        ("local_wind", "Lokaal windalarm", False, "", bool(settings["local_wind_entity"])),
    ]
    alarm, missing = [], []
    for key, label, limit, unit, active in weather:
        actual = readings.get(key)
        ok = None if actual is None or not active else (actual is False if key == "local_wind" else actual <= limit)
        criterion = "Uit" if key == "local_wind" else f"≤ {limit:g} {unit}" if limit is not None else "Alleen meten"
        add(key, label, ok, actual, criterion, "Weer", active)
        if active and actual is None:
            missing.append(label)
        elif ok is False:
            alarm.append(label)

    local = now.time()
    start, end = (time.fromisoformat(settings[key]) for key in ("start", "end"))
    within = start <= local < end if start < end else local >= start or local < end
    month_ok = in_range(now.month, settings["month_start"], settings["month_end"])
    add("time", "Tijdvak", within, now.strftime("%H:%M"), f"{settings['start']}–{settings['end']}", "Tijd")
    add("month", "Seizoen", month_ok, now.month, f"{settings['month_start']}–{settings['month_end']}", "Tijd")

    azimuth = readings.get("azimuth")
    add("azimuth", "Azimut", None if azimuth is None else in_range(azimuth, settings["azimuth_min"], settings["azimuth_max"]),
        azimuth, f"{settings['azimuth_min']:g}–{settings['azimuth_max']:g}°", "Comfort")
    opened = cover in {"open", "opening"}
    light_limit = settings["irradiance_retract" if opened else "irradiance_min"]
    for key, label, limit, unit in [
        ("elevation", "Zonnehoogte", settings["elevation_min"], "°"),
        ("irradiance", "Instraling", light_limit, " W/m²"),
        ("inside", "Binnentemperatuur", settings["inside_min"], " °C"),
        ("outside", "Buitentemperatuur", settings["outside_min"], " °C"),
        ("uv", "UV-index", settings["uv_min"], ""),
    ]:
        actual = readings.get(key)
        add(key, label, None if actual is None or limit is None else actual >= limit, actual,
            "Alleen meten" if limit is None else f"≥ {limit:g}{unit}", "Comfort", limit is not None)

    epoch = now.timestamp()
    def result(target, code, reason, priority=False, until=0):
        return Decision(target, code, reason, checks, steps, priority, until)

    def step(label, status, detail):
        steps.append(dict(label=label, status=status, detail=detail))

    recovery = []
    for key, label in (("wind", "Vrijgave windsnelheid"), ("gust", "Vrijgave windvlaag")):
        limit = settings[key + "_release"]
        if limit is None:
            continue
        actual = readings.get(key)
        ok = None if actual is None else actual <= limit
        active = bool(runtime.get("weather_latched"))
        if active and ok is False:
            recovery.append(label)
        add(key + "_release", label, ok, actual, f"≤ {limit:g} km/u", "Vrijgave", active)

    good_since = runtime.get("weather_good_since")
    source_since = runtime.get("weather_missing_since")
    clear_until = (good_since + 60 * settings["weather_clear"]
                   if good_since is not None and runtime.get("weather_latched") else 0)
    add("weather_clear", "Vrijgave na weeralarm", not (alarm or missing or recovery or clear_until > epoch),
        max(0, round(clear_until - epoch)), f"{settings['weather_clear']:g} min rustig weer", "Weer")

    if alarm:
        reason = "Weeralarm: " + ", ".join(alarm)
        step("Weerbeveiliging", "blocked", reason)
        return result("closed", "weather_alarm", reason, True)
    missing_until = (source_since if source_since is not None else epoch) + 60 * settings["weather_grace"]
    missing_reason = "Weerbron ontbreekt of is verouderd: " + ", ".join(missing)
    if missing and epoch >= missing_until:
        step("Weerbeveiliging", "blocked", missing_reason)
        return result("closed", "weather_missing", missing_reason, True)
    step("Weerbeveiliging", "unknown" if missing else "ok",
         missing_reason if missing else "Wind en regen binnen de grenzen")
    if override == "closed":
        step("Handmatige keuze", "neutral", "Handmatig ingetrokken")
        return result("closed", "manual_closed", "Handmatig ingetrokken", True)
    if not within or not month_ok:
        reason = "Buiten het tijdvak" if not within else "Buiten het seizoen"
        step("Tijd en seizoen", "blocked", reason)
        return result("closed", "outside_schedule", reason, True)
    step("Tijd en seizoen", "ok", "Binnen het tijdvak en seizoen")
    if missing:
        step("Weerdata", "blocked", "Wacht op de weerbron")
        return result("hold", "weather_missing", missing_reason, until=missing_until)
    if recovery:
        reason = "Wind boven vrijgavegrens: " + ", ".join(recovery)
        step("Vrijgave", "blocked", reason)
        return result("closed", "weather_wait", reason, True)
    if clear_until > epoch:
        step("Vrijgave", "blocked", "Wachten op stabiel weer")
        return result("closed", "weather_wait", "Wachten op stabiel weer", True, clear_until)
    if override == "open":
        step("Handmatige keuze", "neutral", "Tijdelijke handmatige schaduw")
        return result("open", "manual_open", "Tijdelijke handmatige schaduw")
    step("Handmatige keuze", "neutral", "Geen handmatige keuze actief")

    failures = [item["label"] for item in checks if item["group"] == "Comfort" and item["active"] and item["ok"] is not True]
    target = "closed" if failures else "open"
    reason = "Comfortcriteria: " + ", ".join(failures) if failures else "De zon staat op de gevel en alle actieve criteria voldoen"
    step("Comfort", "blocked" if failures else "ok", reason)
    return result(target, "comfort_closed" if failures else "comfort_open", reason)


def update_weather_clock(runtime, decision, now):
    """Retain the previous alarm until there has been a stable clear period."""
    weather_checks = [item for item in decision.checks if item["group"] == "Weer"
                      and item["key"] != "weather_clear" and item["active"]]
    missing = any(item["ok"] is None for item in weather_checks)
    alarm = any(item["ok"] is False for item in weather_checks)
    recovery_blocked = any(item["group"] == "Vrijgave" and item["active"] and item["ok"] is False
                           for item in decision.checks)
    if alarm or missing or recovery_blocked:
        runtime["weather_good_since"] = None
        runtime["weather_latched"] = True
    elif runtime.get("weather_good_since") is None:
        runtime["weather_good_since"] = now
    if missing:
        if runtime.get("weather_missing_since") is None:
            runtime["weather_missing_since"] = now
    else:
        runtime["weather_missing_since"] = None
