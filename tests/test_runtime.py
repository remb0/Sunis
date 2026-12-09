"""Exercise Home Assistant's actual state machine and service registry."""
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from homeassistant.core import Context, HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.sunis.config_flow import legacy_values
from custom_components.sunis.runtime import Controller
from test_engine import BASE, NOON


class RuntimeTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.hass = HomeAssistant(self.temp.name)
        self.clock = NOON
        self.addCleanup(patch.stopall)
        patch.object(dt_util, "now", lambda *_args: self.clock).start()
        self.settings = BASE | {"weather_clear": 0, "weather_age": 180, "stable": 0}
        self.entry = SimpleNamespace(entry_id="test", data=self.settings)
        self.calls = []
        self.exports = []
        self.notifications = []
        for service in ("open_cover", "close_cover"):
            async def record(call):
                self.calls.append(call.service)
            self.hass.services.async_register("cover", service, record)
        async def export(call):
            self.exports.append(call.data)
        async def notify(call):
            self.notifications.append(call.data)
        self.hass.services.async_register("google_sheets", "append_sheet", export)
        self.hass.services.async_register("notify", "mobile_app_test", notify)
        self.hass.states.async_set("cover.test", "closed", {"current_position": 0, "supported_features": 3})
        self.weather(8)
        self.hass.states.async_set("sensor.rain", "0", {"unit_of_measurement": "mm"})
        self.hass.states.async_set("sensor.irradiance", "580", {"unit_of_measurement": "W/m²"})
        self.hass.states.async_set("sensor.inside", "75.2", {"unit_of_measurement": "°F"})
        self.hass.states.async_set("sensor.outside", "25", {"unit_of_measurement": "°C"})
        self.hass.states.async_set("sun.sun", "above_horizon", {"azimuth": 183, "elevation": 44})
        self.controller = Controller(self.hass, self.entry)
        self.controller.start()
        await self.hass.async_block_till_done()

    async def asyncTearDown(self):
        await self.controller.stop()
        await self.hass.async_stop(force=True)

    def weather(self, value, unit="km/h"):
        self.hass.states.async_set("sensor.wind", str(value), {"unit_of_measurement": unit})

    async def configure(self, operation, value, revision=None):
        await self.controller.update(operation, value, revision, Context())
        await self.hass.async_block_till_done()

    async def test_shadow_then_safety_beats_cooldown_and_manual(self):
        self.assertEqual(self.calls, [])
        self.assertEqual(self.controller.snapshot["target"], "open")
        await self.configure("mode", "automatic")
        self.assertEqual(self.calls, ["open_cover"])
        self.hass.states.async_set("cover.test", "open", {"current_position": 100, "supported_features": 3})
        await self.configure("override", "open")
        self.weather(9, "m/s")
        await self.hass.async_block_till_done()
        self.assertEqual(self.calls, ["open_cover", "close_cover"])
        self.assertEqual(self.controller.snapshot["code"], "weather_alarm")
        self.assertEqual(self.controller.history[0]["cause"], "sensor.wind")

    async def test_draft_persists_only_after_save_and_conflicts_are_rejected(self):
        draft = self.settings | {"irradiance_min": 650}
        self.assertEqual(self.controller.preview(draft)["draft"]["target"], "closed")
        self.assertEqual(self.controller.settings["irradiance_min"], 370)
        await self.configure("settings", draft, 0)
        self.assertEqual((await self.controller.store.async_load())["settings"]["irradiance_min"], 650)
        with self.assertRaisesRegex(ValueError, "intussen gewijzigd"):
            await self.configure("settings", self.settings, 0)
        self.assertEqual(self.calls, [])

    async def test_notification_and_periodic_sheets_while_shadowing(self):
        await self.configure("settings", self.settings | {
            "notify_service": "notify.mobile_app_test", "notify_shadow": True,
            "dashboard_path": "/lovelace/sunis", "sheets_entry": "test-sheet", "sheets_interval": 1,
        }, 0)
        self.weather(31)
        await self.hass.async_block_till_done()
        self.assertEqual(self.notifications[-1]["data"]["actions"][0]["uri"], "/lovelace/sunis")
        self.assertEqual(self.exports[-1]["data"]["wind"], "31.0")
        before = len(self.exports)
        self.clock += timedelta(minutes=1)
        await self.controller.evaluate("Minuutcontrole")
        await self.hass.async_block_till_done()
        self.assertGreater(len(self.exports), before)
        self.assertEqual(self.calls, [])

    async def test_legacy_import(self):
        self.hass.states.async_set("input_number.sunscreen_set_irradiance", "410")
        self.hass.states.async_set("input_number.sunscreen_irradiance_hysteresis", "35")
        self.hass.states.async_set("input_datetime.sunscreen_set_begintijd", "08:00:00")
        self.hass.states.async_set("timer.sunscreen_delay", "idle", {"duration": "0:12:00"})
        imported = legacy_values(self.hass)
        self.assertEqual(imported["irradiance_retract"], 375)
        self.assertEqual(imported["start"], "08:00")
        self.assertEqual(imported["cooldown"], 12)
        self.assertEqual(self.calls, [])
