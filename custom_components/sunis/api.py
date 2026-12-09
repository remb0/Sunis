"""Authenticated endpoints for the Lovelace card."""
import probatio as vol

from homeassistant.auth.permissions.const import POLICY_READ
from homeassistant.components import websocket_api
from homeassistant.core import Context, callback

from .settings import DOMAIN, FIELDS


def instance(hass, connection, msg):
    controller = next(iter(hass.data[DOMAIN].values()), None)
    if controller is None:
        connection.send_error(msg["id"], "not_loaded", "Voeg de Sunis-integratie toe via Instellingen.")
        return None
    cover = controller.settings["cover_entity"]
    if not connection.user.is_admin and not connection.user.permissions.check_entity(cover, POLICY_READ):
        connection.send_error(msg["id"], "unauthorized", "Geen toegang tot het gekoppelde scherm.")
        return None
    return controller


@websocket_api.websocket_command({vol.Required("type"): "sunis/get"})
@callback
def get_status(hass, connection, msg):
    controller = instance(hass, connection, msg)
    if controller is not None:
        result = dict(status=controller.snapshot, history=list(controller.history),
                      admin=connection.user.is_admin, cover_entity=controller.settings["cover_entity"])
        if connection.user.is_admin:
            result.update(fields=FIELDS, settings=controller.settings, revision=controller.revision)
        connection.send_result(msg["id"], result)


@websocket_api.websocket_command({vol.Required("type"): "sunis/choices"})
@websocket_api.require_admin
@callback
def choices(hass, connection, msg):
    domains = {"sensor", "binary_sensor", "sun", "weather", "cover"}
    entities = {}
    for domain in sorted(domains):
        entities[domain] = [{"value": state.entity_id, "label": state.name}
                            for state in sorted(hass.states.async_all(domain), key=lambda s: s.name.casefold())]
    entities["notify_service"] = [{"value": "notify." + service, "label": service}
                                  for service in sorted(hass.services.async_services().get("notify", {}))
                                  if service.startswith("mobile_app_")]
    entities["sheets_entry"] = [{"value": entry.entry_id, "label": entry.title}
                               for entry in hass.config_entries.async_entries("google_sheets")]
    connection.send_result(msg["id"], entities)


@websocket_api.websocket_command({
    vol.Required("type"): "sunis/preview",
    vol.Required("settings"): dict,
})
@websocket_api.require_admin
@callback
def preview(hass, connection, msg):
    controller = instance(hass, connection, msg)
    if controller is not None:
        try:
            result = controller.preview(msg["settings"])
        except ValueError as err:
            connection.send_error(msg["id"], "invalid_settings", str(err))
        else:
            connection.send_result(msg["id"], result)


@websocket_api.websocket_command({
    vol.Required("type"): "sunis/update",
    vol.Required("operation"): vol.In({"mode", "settings", "override"}),
    vol.Required("value"): vol.Any(str, dict),
    vol.Optional("revision"): int,
})
@websocket_api.require_admin
@websocket_api.async_response
async def update(hass, connection, msg):
    controller = instance(hass, connection, msg)
    if controller is None:
        return
    operation = msg["operation"]
    value = msg["value"]
    if isinstance(value, dict) != (operation == "settings"):
        connection.send_error(msg["id"], "invalid_settings", "Ongeldige opdracht.")
        return
    try:
        await controller.update(operation, value, msg.get("revision"), Context(user_id=connection.user.id))
    except ValueError as err:
        connection.send_error(msg["id"], "invalid_settings", str(err))
    else:
        connection.send_result(msg["id"], {"revision": controller.revision})


def register(hass):
    for command in (get_status, choices, preview, update):
        websocket_api.async_register_command(hass, command)
