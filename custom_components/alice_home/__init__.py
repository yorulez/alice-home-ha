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

PLATFORMS = [Platform.CAMERA]


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    return True


def _sync_registry(hass: HomeAssistant, entry: ConfigEntry, coordinator: AliceHomeCoordinator) -> None:
    """Retire publication controls. Only local go2rtc cameras need HA devices."""
    devices = dr.async_get(hass)
    entities = er.async_get(hass)
    targets = {}
    if entry.data.get(CONF_GO2RTC_HTTP_URL) and entry.data.get(CONF_GO2RTC_RTSP_URL):
        for group_id, group in coordinator.groups.items():
            if group["source_id"] != "go2rtc":
                continue
            target = devices.async_get_or_create(
                config_entry_id=entry.entry_id,
                identifiers={(DOMAIN, group_id)},
                name=str(group["name"]),
                manufacturer="Alice Home",
                model="go2rtc",
            )
            for member in group["members"]:
                targets[f"{member}_camera"] = target.id

    for entity in list(entities.entities.values()):
        if entity.config_entry_id != entry.entry_id or entity.platform != DOMAIN:
            continue
        if entity.entity_id.startswith("switch.") and entity.unique_id.endswith("_exposure"):
            entities.async_remove(entity.entity_id)
        elif entity.entity_id.startswith("camera."):
            target_id = targets.get(entity.unique_id)
            if target_id is None:
                entities.async_remove(entity.entity_id)
            elif entity.device_id != target_id:
                entities.async_update_entity(entity.entity_id, device_id=target_id)

    # Keep shared devices and any device with remaining entities, even from other integrations.
    retained = set(targets.values())
    retained.update(entity.device_id for entity in entities.entities.values() if entity.device_id)
    for device in list(dr.async_entries_for_config_entry(devices, entry.entry_id)):
        if (
            device.id not in retained
            and device.config_entries == {entry.entry_id}
            and device.identifiers
            and all(domain == DOMAIN for domain, _ in device.identifiers)
        ):
            devices.async_remove_device(device.id)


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
