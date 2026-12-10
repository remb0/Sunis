"""Load Sunis as a custom integration and drive its real authenticated API."""
import asyncio
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
import unittest

from aiohttp import ClientSession
from homeassistant import bootstrap, loader
from homeassistant.auth.const import GROUP_ID_ADMIN, GROUP_ID_READ_ONLY
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

ROOT = Path(__file__).resolve().parents[1]


class InstallationTest(unittest.IsolatedAsyncioTestCase):
    async def test_config_flow_card_resource_and_websocket_permissions(self):
        with TemporaryDirectory() as directory:
            (Path(directory) / "custom_components").symlink_to(ROOT / "custom_components", target_is_directory=True)
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            hass = HomeAssistant(directory)
            loader.async_setup(hass)
            self.addAsyncCleanup(hass.async_stop, force=True)
            config = {"http": {"server_host": "127.0.0.1", "server_port": port}, "websocket_api": {}}
            await bootstrap.async_from_config_dict(config, hass)
            await hass.async_start()
            flow = await hass.config_entries.flow.async_init("sunis", context={"source": "user"})
            self.assertEqual(flow["type"], FlowResultType.FORM)
            entry = await hass.config_entries.flow.async_configure(flow["flow_id"], {
                "cover": "cover.test", "wind": "sensor.wind", "rain": "sensor.rain",
                "irradiance": "sensor.irradiance", "sun": "sun.sun", "migrate": False,
            })
            self.assertEqual(entry["type"], FlowResultType.CREATE_ENTRY, entry)
            await hass.async_block_till_done()
            notifications = []

            async def notify(call):
                notifications.append(call.data)

            hass.services.async_register("notify", "mobile_app_example", notify)
            base_url = f"http://127.0.0.1:{port}"
            async with ClientSession() as session:
                async with session.get(base_url + "/sunis-assets/sunis-card.js") as asset:
                    self.assertEqual(asset.status, 200)
                    self.assertIn("SunisCard", await asset.text())
                for is_admin in (True, False):
                    user = await hass.auth.async_create_user("Test", group_ids=[GROUP_ID_ADMIN if is_admin else GROUP_ID_READ_ONLY])
                    refresh = await hass.auth.async_create_refresh_token(user, client_id=base_url)
                    token = hass.auth.async_create_access_token(refresh)
                    async with session.ws_connect(base_url + "/api/websocket") as ws:
                        self.assertEqual((await ws.receive_json())["type"], "auth_required")
                        await ws.send_json({"type": "auth", "access_token": token})
                        self.assertEqual((await ws.receive_json())["type"], "auth_ok")
                        await ws.send_json({"id": 1, "type": "sunis/get"})
                        state = await ws.receive_json()
                        self.assertTrue(state["success"], state)
                        data = state["result"]
                        self.assertEqual(data["status"]["mode"], "shadow")
                        self.assertEqual(data["admin"], is_admin)
                        expected_notifications = len(notifications)
                        await ws.send_json({"id": 2, "type": "sunis/test_notification", "service": "notify.mobile_app_example"})
                        self.assertEqual((await ws.receive_json())["success"], is_admin)
                        self.assertEqual(len(notifications), expected_notifications + int(is_admin))
                        if is_admin:
                            self.assertEqual(notifications[-1], data["notification_example"])
                            await ws.send_json({"id": 3, "type": "sunis/test_notification", "service": "notify.mobile_app_missing"})
                            self.assertFalse((await ws.receive_json())["success"])
                            await ws.send_json({"id": 4, "type": "sunis/choices"})
                            self.assertTrue((await ws.receive_json())["success"])
                            draft = data["settings"] | {"wind_limit": 24}
                            await ws.send_json({"id": 5, "type": "sunis/preview", "settings": draft})
                            self.assertTrue((await ws.receive_json())["success"])
                            await ws.send_json({"id": 6, "type": "sunis/update", "operation": "settings",
                                                "value": draft, "revision": 0})
                            self.assertTrue((await ws.receive_json())["success"])
                        else:
                            await ws.send_json({"id": 6, "type": "sunis/update", "operation": "mode", "value": "paused"})
                            self.assertFalse((await ws.receive_json())["success"])
            self.assertTrue(await hass.config_entries.async_unload(entry["result"].entry_id))
            await hass.async_stop(force=True)
            await asyncio.sleep(0)
