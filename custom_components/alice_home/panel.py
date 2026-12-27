from __future__ import annotations

from pathlib import Path
from typing import Any

from homeassistant.components import panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
import voluptuous as vol

from .const import DOMAIN


PANEL_URL = "alice-home-control"
PANEL_STATIC_URL = "/alice-home-frontend"


async def async_setup_panel(hass: HomeAssistant) -> None:
    frontend_dir = Path(__file__).parent / "frontend"
    await hass.http.async_register_static_paths(
        [StaticPathConfig(PANEL_STATIC_URL, str(frontend_dir), False)]
    )
    await panel_custom.async_register_panel(
        hass,
        webcomponent_name="alice-home-panel",
        frontend_url_path=PANEL_URL,
        module_url=f"{PANEL_STATIC_URL}/panel.js?v=0.2.0",
        sidebar_title="Alice Home",
        sidebar_icon="mdi:account-voice",
        require_admin=True,
        config={},
    )
    websocket_api.async_register_command(hass, websocket_entries)
    websocket_api.async_register_command(hass, websocket_set_exposure)
    websocket_api.async_register_command(hass, websocket_set_stream_source)


def _entry_payload(hass: HomeAssistant, entry_id: str) -> dict[str, Any] | None:
    coordinator = hass.data.get(DOMAIN, {}).get(entry_id)
    entry = hass.config_entries.async_get_entry(entry_id)
    if coordinator is None or entry is None:
        return None

    exposure_entities: dict[str, str] = {}
    camera_entities: dict[str, str] = {}
    registry = er.async_get(hass)
    for entity in er.async_entries_for_config_entry(registry, entry_id):
        if entity.platform != DOMAIN:
            continue
        if entity.unique_id.endswith("_exposure"):
            exposure_entities[entity.unique_id.removesuffix("_exposure")] = entity.entity_id
        elif entity.unique_id.endswith("_camera"):
            camera_entities[entity.unique_id.removesuffix("_camera")] = entity.entity_id

    devices = []
    for device_id, device in sorted(
        coordinator.data.items(), key=lambda item: str(item[1].get("name", ""))
    ):
        devices.append(
            {
                **device,
                "exposure_entity_id": exposure_entities.get(device_id),
                "camera_entity_id": camera_entities.get(device_id),
            }
        )
    return {"entry_id": entry_id, "title": entry.title, "devices": devices}


@websocket_api.websocket_command({vol.Required("type"): "alice_home/entries"})
@websocket_api.require_admin
def websocket_entries(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    entries = []
    for entry in hass.config_entries.async_entries(DOMAIN):
        payload = _entry_payload(hass, entry.entry_id)
        if payload is not None:
            entries.append(payload)
    connection.send_result(msg["id"], {"entries": entries})


async def _coordinator(hass: HomeAssistant, entry_id: str):
    coordinator = hass.data.get(DOMAIN, {}).get(entry_id)
    if coordinator is None:
        raise ValueError("config entry is not loaded")
    return coordinator


@websocket_api.websocket_command(
    {
        vol.Required("type"): "alice_home/set_exposure",
        vol.Required("entry_id"): str,
        vol.Required("device_id"): str,
        vol.Required("exposed"): bool,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_set_exposure(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    try:
        coordinator = await _coordinator(hass, msg["entry_id"])
        if msg["device_id"] not in coordinator.data:
            raise ValueError("device not found")
        await coordinator.client.set_exposed(msg["device_id"], msg["exposed"])
        await coordinator.async_request_refresh()
    except Exception as error:
        connection.send_error(msg["id"], "update_failed", str(error))
        return
    connection.send_result(msg["id"], {"success": True})


@websocket_api.websocket_command(
    {
        vol.Required("type"): "alice_home/set_stream_source",
        vol.Required("entry_id"): str,
        vol.Required("device_id"): str,
        vol.Required("stream_source"): vol.In(["go2rtc", "home_assistant"]),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_set_stream_source(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    try:
        coordinator = await _coordinator(hass, msg["entry_id"])
        device = coordinator.data.get(msg["device_id"])
        if device is None or device.get("device_type") != "devices.types.camera":
            raise ValueError("camera not found")
        await coordinator.client.set_stream_source(
            msg["device_id"], msg["stream_source"]
        )
        await coordinator.async_request_refresh()
    except Exception as error:
        connection.send_error(msg["id"], "update_failed", str(error))
        return
    connection.send_result(msg["id"], {"success": True})
