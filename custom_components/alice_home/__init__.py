from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .api import AliceHomeClient
from .agent import AliceHomeAgent
from .const import (
    CONF_AGENT_SECRET,
    CONF_GATEWAY_URL,
    CONF_GO2RTC_HTTP_URL,
    CONF_GO2RTC_RTSP_URL,
    CONF_HOME_ID,
    CONF_TOKEN,
    DOMAIN,
)
from .coordinator import AliceHomeCoordinator
from .panel import async_setup_panel

PLATFORMS = [Platform.CAMERA, Platform.SWITCH]


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    await async_setup_panel(hass)
    return True


def _cleanup_stale_entities(
    hass: HomeAssistant,
    entry: ConfigEntry,
    coordinator: AliceHomeCoordinator,
) -> None:
    valid_unique_ids = {
        f"{device_id}_exposure" for device_id in coordinator.data
    }
    if entry.data.get(CONF_GO2RTC_HTTP_URL) and entry.data.get(CONF_GO2RTC_RTSP_URL):
        valid_unique_ids.update(
            f"{device_id}_camera"
            for device_id, device in coordinator.data.items()
            if device["source_id"] == "go2rtc"
        )
    registry = er.async_get(hass)
    stale_entity_ids = [
        entity.entity_id
        for entity in registry.entities.values()
        if entity.config_entry_id == entry.entry_id
        and entity.platform == DOMAIN
        and entity.unique_id not in valid_unique_ids
    ]
    for entity_id in stale_entity_ids:
        registry.async_remove(entity_id)


def _cleanup_stale_devices(
    hass: HomeAssistant,
    entry: ConfigEntry,
    coordinator: AliceHomeCoordinator,
) -> None:
    valid_identifiers = {
        (DOMAIN, device_id) for device_id in coordinator.data
    }
    registry = dr.async_get(hass)
    stale_device_ids = [
        device.id
        for device in dr.async_entries_for_config_entry(registry, entry.entry_id)
        if not device.identifiers & valid_identifiers
    ]
    for device_id in stale_device_ids:
        registry.async_remove_device(device_id)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    session = async_get_clientsession(hass)
    client = AliceHomeClient(session, entry.data[CONF_GATEWAY_URL], entry.data[CONF_TOKEN])
    coordinator = AliceHomeCoordinator(
        hass,
        client,
        entry.data.get(CONF_GO2RTC_HTTP_URL, ""),
    )
    await coordinator.async_config_entry_first_refresh()
    _cleanup_stale_entities(hass, entry, coordinator)
    _cleanup_stale_devices(hass, entry, coordinator)
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    agent = AliceHomeAgent(
        hass,
        session,
        entry.data[CONF_GATEWAY_URL],
        entry.data[CONF_HOME_ID],
        entry.data[CONF_AGENT_SECRET],
        entry.data.get(CONF_GO2RTC_HTTP_URL, ""),
    )
    coordinator.agent = agent
    agent.start()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    coordinator: AliceHomeCoordinator = hass.data[DOMAIN][entry.entry_id]
    agent = getattr(coordinator, "agent", None)
    if agent:
        await agent.stop()
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    hass.data[DOMAIN].pop(entry.entry_id)
    return True
