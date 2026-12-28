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

PLATFORMS = [Platform.CAMERA, Platform.SWITCH]


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    return True


def _cleanup_stale_entities(
    hass: HomeAssistant,
    entry: ConfigEntry,
    coordinator: AliceHomeCoordinator,
) -> None:
    valid_unique_ids = {
        f"{device_id}_exposure" for device_id in coordinator.data
    }
    valid_unique_ids.update(
        f"{group_id}_all_exposure" for group_id, group in coordinator.groups.items()
        if len(group["members"]) > 1
    )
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
        (DOMAIN, group_id) for group_id in coordinator.groups
    }
    registry = dr.async_get(hass)
    stale_device_ids = [
        device.id
        for device in dr.async_entries_for_config_entry(registry, entry.entry_id)
        if not device.identifiers & valid_identifiers
    ]
    for device_id in stale_device_ids:
        # Never delete a physical device or a wrapper used by another integration.
        device = registry.async_get(device_id)
        if device and device.config_entries == {entry.entry_id}:
            registry.async_remove_device(device_id)


def _sync_registry(hass: HomeAssistant, entry: ConfigEntry, coordinator: AliceHomeCoordinator) -> None:
    """Move existing entities before removing their obsolete per-entity devices."""
    devices = dr.async_get(hass)
    entities = er.async_get(hass)
    targets = {}
    for group_id, group in coordinator.groups.items():
        target = devices.async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={(DOMAIN, group_id)},
            name=str(group["name"]), manufacturer="Alice Home", model=str(group["source_id"]),
        )
        for member in group["members"]:
            targets[f"{member}_exposure"] = target.id
            targets[f"{member}_camera"] = target.id
        targets[f"{group_id}_all_exposure"] = target.id
    for entity in list(entities.entities.values()):
        if entity.config_entry_id != entry.entry_id or entity.platform != DOMAIN:
            continue
        target_id = targets.get(entity.unique_id)
        if target_id and entity.device_id != target_id:
            entities.async_update_entity(entity.entity_id, device_id=target_id)
    _cleanup_stale_entities(hass, entry, coordinator)
    _cleanup_stale_devices(hass, entry, coordinator)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    session = async_get_clientsession(hass)
    client = AliceHomeClient(session, entry.data[CONF_GATEWAY_URL], entry.data[CONF_TOKEN])
    coordinator = AliceHomeCoordinator(
        hass,
        client,
        entry.data.get(CONF_GO2RTC_HTTP_URL, ""),
        entry.entry_id,
    )
    await coordinator.async_config_entry_first_refresh()
    _sync_registry(hass, entry, coordinator)
    entry.async_on_unload(coordinator.async_add_listener(lambda: _sync_registry(hass, entry, coordinator)))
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
