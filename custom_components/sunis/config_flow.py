"""Add Sunis and optionally copy existing Sunscreen helper settings."""
import probatio as vol

from homeassistant import config_entries
from homeassistant.helpers import selector

from .settings import DOMAIN, LEGACY, REQUIRED_SOURCES, SOURCE_DEFS, validate

COMMON = {
    "cover": ("cover.tuin_sunscreen", "cover.sunscreen", "cover.zonnescherm"),
    "wind": ("sensor.buienradar_wind_speed",),
    "gust": ("sensor.buienradar_wind_gust",),
    "rain": ("sensor.buienradar_precipitation_forecast_total",),
    "inside": ("sensor.woonkamer_temperature",),
    "outside": ("sensor.sunscreen_avg_buitentemperatuur", "sensor.buienradar_temperature"),
    "irradiance": ("sensor.buienradar_irradiance",),
    "uv": ("sensor.current_uv_index",),
    "sun": ("sun.sun",),
    "weather": ("weather.buienradar",),
}

def legacy_values(hass):
    """Import settings without writing to the legacy helpers."""
    values = {}
    for key, sources in LEGACY.items():
        state = next((state for entity_id in sources
                      if (state := hass.states.get(entity_id))
                      and state.state not in ("unknown", "unavailable")), None)
        if state is None:
            continue
        if key in ("start", "end"):
            values[key] = state.state[:5]
        elif key == "notify_enabled":
            values[key] = state.state == "on"
        else:
            values[key] = state.state
    timer = hass.states.get("timer.sunscreen_delay")
    if timer and (duration := timer.attributes.get("duration")):
        try:
            hours, minutes, seconds = map(int, duration.split(":"))
            values["cooldown"] = hours * 60 + minutes + seconds / 60
        except (ValueError, AttributeError):
            pass
    hysteresis = hass.states.get("input_number.sunscreen_irradiance_hysteresis")
    if "irradiance_min" in values:
        try:
            margin = float(hysteresis.state) if hysteresis else 50
            values["irradiance_retract"] = max(0, float(values["irradiance_min"]) - max(0, margin))
        except ValueError:
            pass
    return values


class SunisConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Set up an instance in shadow mode."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        self._async_abort_entries_match()
        errors = {}
        placeholders = {}
        if user_input is not None:
            source_config = {key + "_entity": value for key, value in user_input.items() if key != "migrate"}
            try:
                values = {**(legacy_values(self.hass) if user_input.get("migrate") else {}), **source_config}
                for key in ("inside", "outside", "uv"):
                    if not source_config.get(key + "_entity"):
                        values[key + "_min"] = None
                settings = validate(values)
            except ValueError as err:
                errors["base"] = "invalid_settings"
                placeholders["detail"] = str(err)
            else:
                return self.async_create_entry(title="Sunis", data=settings)
        schema = {}
        for key, (_, domain, _) in SOURCE_DEFS.items():
            existing = next((entity for entity in COMMON.get(key, ()) if self.hass.states.get(entity)), None)
            marker = vol.Required if key in REQUIRED_SOURCES else vol.Optional
            options = {"default": existing} if existing is not None else {}
            schema[marker(key, **options)] = selector.EntitySelector(selector.EntitySelectorConfig(domain=domain))
        schema[vol.Optional("migrate", default=True)] = selector.BooleanSelector()
        return self.async_show_form(step_id="user", data_schema=vol.Schema(schema),
                                    errors=errors, description_placeholders=placeholders)
