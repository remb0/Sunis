"""Shared configuration for the controller, migration and dashboard."""
from datetime import time
import math
import re

DOMAIN = "sunis"
MODES = ("shadow", "automatic", "paused")

# Field order is also the order in the settings UI.
FIELDS = {}

def field(key, label, default, help_text, *, group="Comfort", unit="", low=None,
          high=None, advice=None, kind="number", domain=None, optional=False):
    FIELDS[key] = dict(label=label, default=default, help=help_text, group=group,
                       unit=unit, min=low, max=high, advice=advice,
                       kind=kind, domain=domain, optional=optional)

field("wind_limit", "Max. windsnelheid", 28, "Overschrijding vraagt direct om intrekken.", group="Weerbeveiliging", unit="km/u", low=1, high=150, advice="Volg de specificatie van het scherm.")
field("gust_limit", "Max. windvlaag", None, "Aparte grens voor pieken. Configureer ook een windvlaagbron.", group="Weerbeveiliging", unit="km/u", low=1, high=180, optional=True, advice="Volg de specificatie van het scherm.")
field("wind_release", "Vrijgave windsnelheid", None, "Na een weeralarm start de wachttijd pas onder deze windsnelheid. Leeg gebruikt de alarmgrens.", group="Weerbeveiliging", unit="km/u", low=0, high=150, optional=True, advice="Volg de specificatie van het scherm.")
field("gust_release", "Vrijgave windvlaag", None, "Na een weeralarm start de wachttijd pas zodra ook de windvlagen voldoende afnemen. Leeg gebruikt de vlaaggrens.", group="Weerbeveiliging", unit="km/u", low=0, high=180, optional=True, advice="Volg de specificatie van het scherm.")
field("rain_limit", "Max. verwachte regen", 0, "Totale verwachte neerslag in het interval van de gekozen sensor.", group="Weerbeveiliging", unit="mm", low=0, high=100, advice=0)
field("weather_age", "Max. ouderdom weerdata", 45, "Tijd sinds de laatste HA-rapportage. Bij oudere data blokkeert uitschuiven.", group="Weerbeveiliging", unit="min", low=1, high=180, advice=45)
field("weather_grace", "Intrekken bij bronuitval na", 0, "Wachttijd vanaf het ontdekken van ontbrekende essentiële weerdata. Nul vraagt direct om intrekken.", group="Weerbeveiliging", unit="min", low=0, high=60, advice=0)
field("weather_clear", "Rustig weer vóór vrijgave", 15, "Wind en regen moeten na een alarm zo lang binnen de grenzen blijven.", group="Weerbeveiliging", unit="min", low=0, high=120, advice=15)
field("inside_min", "Min. binnentemperatuur", 21, "Onder deze temperatuur is extra zonnewarmte welkom. Leeg schakelt het criterium uit.", unit="°C", low=-20, high=50, optional=True, advice=21)
field("outside_min", "Min. buitentemperatuur", 21, "Onder deze buitentemperatuur houdt de regeling het scherm ingetrokken. Leeg schakelt het criterium uit.", unit="°C", low=-30, high=60, optional=True, advice=21)
field("irradiance_min", "Instraling voor uitschuiven", 370, "Het scherm schuift uit vanaf deze instraling.", unit="W/m²", low=0, high=1500, advice=370)
field("irradiance_retract", "Instraling voor intrekken", 320, "Onder deze grens mag de comfortregeling intrekken. Het verschil voorkomt beweging bij korte wolken.", unit="W/m²", low=0, high=1500, advice=320)
field("uv_min", "Min. UV-index", None, "Aanvullend comfortcriterium. Leeg toont de waarde zonder voorwaarde.", low=0, high=20, optional=True, advice="Leeg laten als instraling volstaat.")
field("azimuth_min", "Azimut vanaf", 74, "Start van het gevelbereik. Een bereik mag door het noorden lopen.", unit="°", low=0, high=360, advice="Kalibreer op directe zon bij de schuifpui.")
field("azimuth_max", "Azimut tot", 360, "Einde van het gevelbereik. Tot kalibratie blijft de bestaande ondergrens bruikbaar.", unit="°", low=0, high=360, advice="Kalibreer op directe zon bij de schuifpui.")
field("elevation_min", "Min. zonnehoogte", 21, "Laagste zonnehoek waarbij het scherm schaduw levert.", unit="°", low=-10, high=90, advice=21)
field("start", "Begintijd", "07:15", "Vanaf deze lokale tijd mag het scherm uitschuiven.", group="Tijd en bediening", kind="time", advice="07:15")
field("end", "Eindtijd", "19:30", "Op deze lokale tijd vraagt de regeling om intrekken. Een tijdvak mag doorlopen over middernacht.", group="Tijd en bediening", kind="time", advice="19:30")
field("month_start", "Startmaand", 4, "Eerste maand van het seizoen. 1 = januari.", group="Tijd en bediening", low=1, high=12, kind="integer", advice=4)
field("month_end", "Eindmaand", 9, "Laatste maand van het seizoen. 12 = december.", group="Tijd en bediening", low=1, high=12, kind="integer", advice=9)
field("stable", "Comfortcriterium stabiel", 15, "Een wijziging van comfortdoel moet zo lang aanhouden.", group="Tijd en bediening", unit="min", low=0, high=120, advice=15)
field("cooldown", "Wachttijd na motorcommando", 30, "Remt comfortbewegingen. Intrekken bij weeralarm of eindtijd gaat voor.", group="Tijd en bediening", unit="min", low=0, high=180, advice=30)
field("override_minutes", "Duur handmatige schaduw", 120, "Standaardduur van de knop Tijdelijke schaduw.", group="Tijd en bediening", unit="min", low=1, high=720, kind="integer", advice=120)
field("notify_service", "Mobiele meldingsactie", "", "Kies bijvoorbeeld notify.mobile_app_telefoon. Leeg schakelt meldingen uit.", group="Meldingen en export", kind="text", optional=True)
field("notify_enabled", "Actiemeldingen", True, "Stuurt de reden van een motorverzoek of fout.", group="Meldingen en export", kind="boolean")
field("notify_shadow", "Meldingen in schaduwmodus", False, "Meldt een gewijzigde beslissing met een actie om de flow in Home Assistant te openen.", group="Meldingen en export", kind="boolean", advice=False)
field("dashboard_path", "Meldingslink", "", "Relatief dashboardpad, bijvoorbeeld /lovelace/sunis.", group="Meldingen en export", kind="text", optional=True)
field("sheets_entry", "Google Sheets-configuratie", "", "Kies de bestaande Google Sheets-configuratie voor optionele export.", group="Meldingen en export", kind="text", optional=True)
field("sheets_interval", "Gegevens naar Google Sheets", 0, "Nul stuurt alleen gewijzigde besluiten en motoracties. Eén stuurt ook iedere minuut een momentopname.", group="Meldingen en export", unit="min", low=0, high=120, kind="integer", advice=0)

SOURCE_DEFS = {
    "cover": ("Scherm", "cover", "Uitschuiven = open_cover, intrekken = close_cover."),
    "wind": ("Windsnelheid", "sensor", "Verwachte eenheid km/u, m/s, mph of kn."),
    "gust": ("Windvlaag", "sensor", "Wordt een extra blokkade zodra een vlaaggrens is opgegeven."),
    "rain": ("Regenverwachting", "sensor", "Verwacht een totale hoeveelheid in mm, bijvoorbeeld voor de komende 60 minuten."),
    "local_wind": ("Lokaal windalarm", "binary_sensor", "Koppel alleen een geverifieerd alarm. De stand On wordt als windalarm behandeld."),
    "inside": ("Binnentemperatuur", "sensor", "Verwacht °C of °F."),
    "outside": ("Buitentemperatuur", "sensor", "Verwacht °C of °F."),
    "irradiance": ("Instraling", "sensor", "Verwacht W/m²."),
    "uv": ("UV-index", "sensor", "Optionele UV-meting."),
    "sun": ("Zonpositie", "sun", "Sun-entiteit met azimuth- en elevation-attributen."),
    "weather": ("Weerkaart", "weather", "Optionele koppeling voor de actuele weersituatie."),
}
REQUIRED_SOURCES = {"cover", "wind", "rain", "irradiance", "sun"}
for source, (label, domain, help_text) in SOURCE_DEFS.items():
    field(source + "_entity", label, "sun.sun" if source == "sun" else "",
          help_text, group="Bronnen", kind="entity", domain=domain,
          optional=source not in REQUIRED_SOURCES)

DEFAULTS = {key: value["default"] for key, value in FIELDS.items()}

LEGACY = {
    "wind_limit": ("input_number.sunscreen_set_windsnelheid",),
    "rain_limit": ("input_number.sunscreen_set_rain", "input_number.sunscreen_set_regen"),
    "inside_min": ("input_number.sunscreen_set_min_inside_temp",),
    "outside_min": ("input_number.sunscreen_set_min_outside_temp",),
    "irradiance_min": ("input_number.sunscreen_set_irradiance",),
    "uv_min": ("input_number.sunscreen_uv_index_threshold",),
    "azimuth_min": ("input_number.sunscreen_set_azimuth", "input_number.sunscreen_valid_azimuth"),
    "elevation_min": ("input_number.sunscreen_set_elevation", "input_number.sunscreen_valid_elevation"),
    "month_start": ("input_number.sunscreen_season_start_month",),
    "month_end": ("input_number.sunscreen_season_end_month",),
    "start": ("input_datetime.sunscreen_set_begintijd",),
    "end": ("input_datetime.sunscreen_set_eindtijd",),
    "notify_enabled": ("input_boolean.sunscreen_notifications",),
}

def validate(settings, *, require_sources=True):
    """Normalize saved settings and reject invalid or ambiguous inputs."""
    result = DEFAULTS.copy()
    for key, value in settings.items():
        spec = FIELDS.get(key)
        if spec is None:
            raise ValueError(f"Onbekende instelling: {key}")
        kind = spec["kind"]
        try:
            if kind in {"number", "integer"}:
                if value in ("", None) and spec["optional"]:
                    value = None
                else:
                    if isinstance(value, bool):
                        raise ValueError
                    value = float(value)
                    if not math.isfinite(value) or not spec["min"] <= value <= spec["max"]:
                        raise ValueError
                    if kind == "integer":
                        if not value.is_integer():
                            raise ValueError
                        value = int(value)
            elif kind == "time":
                if not isinstance(value, str) or not re.fullmatch(r"\d{2}:\d{2}", value):
                    raise ValueError
                time.fromisoformat(value)
            elif kind == "boolean":
                if not isinstance(value, bool):
                    raise ValueError
            elif not isinstance(value, str) or len(value) > 250:
                raise ValueError
            elif kind == "entity" and value and not re.fullmatch(spec["domain"] + r"\.[a-z0-9_]+", value):
                raise ValueError
            result[key] = value
        except (ValueError, TypeError, OverflowError):
            raise ValueError(f"Ongeldige waarde voor {spec['label']}.") from None
    if require_sources:
        for source in sorted(REQUIRED_SOURCES):
            if not result[source + "_entity"]:
                raise ValueError(f"Kies een bron voor {SOURCE_DEFS[source][0]}.")
    if result["gust_limit"] is not None and not result["gust_entity"]:
        raise ValueError("Kies een windvlaagbron of maak de vlaaggrens leeg.")
    for source in ("wind", "gust"):
        release, limit = result[source + "_release"], result[source + "_limit"]
        if release is not None and (limit is None or release > limit):
            raise ValueError(f"{FIELDS[source + '_release']['label']} vereist een gelijke of hogere alarmgrens.")
    if result["notify_service"] and not re.fullmatch(r"notify\.[a-z0-9_]+", result["notify_service"]):
        raise ValueError("Kies een actie uit het notify-domein.")
    if result["dashboard_path"] and (not result["dashboard_path"].startswith("/") or result["dashboard_path"].startswith(("//", "/\\"))):
        raise ValueError("Gebruik een lokaal dashboardpad.")
    if result["irradiance_retract"] > result["irradiance_min"]:
        raise ValueError("De intrekgrens voor instraling moet op of onder de uitschuifgrens liggen.")
    if result["start"] == result["end"]:
        raise ValueError("Begintijd en eindtijd moeten verschillen.")
    return result
