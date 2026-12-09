"""Regression cases for conditions shared by live control and preview."""
from datetime import datetime, timedelta, timezone
import unittest

from custom_components.sunis.engine import decide, update_weather_clock
from custom_components.sunis.settings import DEFAULTS, validate

BASE = {
    **DEFAULTS, "cover_entity": "cover.test", "wind_entity": "sensor.wind",
    "gust_entity": "sensor.gust", "rain_entity": "sensor.rain",
    "irradiance_entity": "sensor.irradiance", "inside_entity": "sensor.inside",
    "outside_entity": "sensor.outside",
}
READINGS = {"wind": 8, "gust": 15, "rain": 0, "inside": 24, "outside": 25,
            "irradiance": 580, "azimuth": 183, "elevation": 44, "uv": 4}
NOON = datetime(2026, 6, 18, 12, tzinfo=timezone.utc)


class EngineTest(unittest.TestCase):
    def decision(self, readings=None, *, now=NOON, cover="closed", clock=None, override=None, **settings):
        return decide(validate(BASE | settings), READINGS | (readings or {}), now,
                      cover, clock or {}, override=override)

    def test_comfort_open_and_each_legacy_threshold(self):
        self.assertEqual(self.decision().target, "open")
        for key, value in (("irradiance", 310), ("inside", 20), ("outside", 19),
                           ("azimuth", 60), ("elevation", 10), ("uv", 2)):
            with self.subTest(key=key):
                result = self.decision({key: value}, uv_min=3)
                self.assertEqual(result.target, "closed")
                self.assertFalse(next(check["ok"] for check in result.checks if check["key"] == key))

    def test_wind_rain_and_gust_override_manual_and_time(self):
        for inputs in ({"wind": 29}, {"rain": 0.1}, {"gust": 34}, {"local_wind": True}):
            with self.subTest(inputs=inputs):
                result = self.decision(inputs, now=NOON.replace(hour=22), cover="open", override="open",
                                       gust_limit=33, local_wind_entity="binary_sensor.wind",
                                       weather_grace=20)
                self.assertEqual((result.target, result.code, result.priority), ("closed", "weather_alarm", True))

    def test_weather_freshness_grace_and_latch(self):
        settings = BASE | {"weather_grace": 3, "weather_clear": 15}
        clock = {}
        missing = READINGS | {"rain": None}
        def step(readings, now):
            first = decide(settings, readings, now, "open", clock)
            update_weather_clock(clock, first, now.timestamp())
            return decide(settings, readings, now, "open", clock, override="open")
        self.assertEqual(step(missing, NOON).target, "hold")
        self.assertEqual(step(missing, NOON + timedelta(minutes=3)).target, "closed")
        self.assertEqual(step(READINGS, NOON + timedelta(minutes=4)).code, "weather_wait")
        self.assertEqual(step(READINGS, NOON + timedelta(minutes=19)).code, "manual_open")

    def test_irradiance_hysteresis(self):
        self.assertEqual(self.decision({"irradiance": 340}, cover="closed").target, "closed")
        self.assertEqual(self.decision({"irradiance": 340}, cover="open").target, "open")

    def test_end_time_and_wraparound(self):
        end = self.decision(now=NOON.replace(hour=19, minute=30), cover="open", override="open")
        self.assertEqual((end.code, end.priority), ("outside_schedule", True))
        night = self.decision({"azimuth": 358}, now=NOON.replace(month=12, hour=0),
                              start="23:00", end="02:00", month_start=11, month_end=2,
                              azimuth_min=345, azimuth_max=25)
        self.assertEqual(night.target, "open")

    def test_invalid_settings(self):
        for fields in ({"gust_limit": 30, "gust_entity": ""}, {"start": "99:00"},
                       {"irradiance_retract": 500}, {"wind_limit": "nan"},
                       {"month_start": 3.5}, {"notify_service": "cover.open_cover"},
                       {"dashboard_path": "//example.org"}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                validate(BASE | fields)

    def test_lower_release_limit_keeps_an_alarm_latched(self):
        settings = BASE | {"wind_release": 20, "weather_clear": 0}
        clock = {}
        def step(value):
            readings = READINGS | {"wind": value}
            first = decide(settings, readings, NOON, "closed", clock)
            update_weather_clock(clock, first, NOON.timestamp())
            return decide(settings, readings, NOON, "closed", clock)
        self.assertEqual(step(32).code, "weather_alarm")
        self.assertEqual(step(24).code, "weather_wait")
        self.assertEqual(step(19).code, "comfort_open")
