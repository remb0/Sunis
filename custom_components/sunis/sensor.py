"""Expose the decision and operating mode to HA automations and history."""
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.components.sensor import SensorEntity

from .settings import DOMAIN


async def async_setup_entry(hass, entry, async_add_entities):
    controller = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(SunisSensor(controller, key, name, icon) for key, name, icon in (
        ("target", "Gewenste stand", "mdi:awning-outline"),
        ("mode", "Modus", "mdi:tune-variant"),
        ("reason", "Beslisreden", "mdi:source-branch"),
    ))


class SunisSensor(SensorEntity):
    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(self, controller, key, name, icon):
        self.controller = controller
        self.key = key
        self._attr_name = name
        self._attr_icon = icon
        self._attr_unique_id = f"{controller.entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, controller.entry.entry_id)},
                                            name="Sunis", model="Zonwering")

    @property
    def native_value(self):
        value = self.controller.snapshot.get(self.key)
        return value[:255] if isinstance(value, str) else value

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.controller.listeners.add(self.async_write_ha_state)
        self.async_on_remove(lambda: self.controller.listeners.discard(self.async_write_ha_state))
