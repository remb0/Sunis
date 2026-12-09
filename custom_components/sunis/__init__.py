"""Sunis integration entry points."""
from pathlib import Path

from homeassistant.components.http import StaticPathConfig
from homeassistant.helpers.storage import Store

from . import api
from .runtime import Controller
from .settings import DOMAIN

PLATFORMS = ["sensor"]


async def async_setup(hass, config):
    """Register the local frontend and WebSocket API once per HA process."""
    hass.data[DOMAIN] = {}
    await hass.http.async_register_static_paths([
        StaticPathConfig("/sunis-assets", str(Path(__file__).parent / "www"), False),
    ])
    api.register(hass)
    return True


async def async_setup_entry(hass, entry):
    """Restore the controller and expose its entities."""
    saved = await Store(hass, 1, f"{DOMAIN}.{entry.entry_id}").async_load()
    controller = Controller(hass, entry, saved)
    hass.data[DOMAIN][entry.entry_id] = controller
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    controller.start()
    return True


async def async_unload_entry(hass, entry):
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    controller = hass.data[DOMAIN].pop(entry.entry_id)
    await controller.stop()
    return True


async def async_remove_entry(hass, entry):
    await Store(hass, 1, f"{DOMAIN}.{entry.entry_id}").async_remove()
