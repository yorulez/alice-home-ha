from __future__ import annotations

from collections.abc import Callable

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import AliceHomeCoordinator
from .entity import AliceHomeEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: AliceHomeCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities: dict[str, AliceExposureSwitch] = {}

    def sync_entities() -> None:
        current = set(coordinator.data)
        for device_id in set(entities) - current:
            hass.async_create_task(entities.pop(device_id).async_remove())
        new_entities = [
            AliceExposureSwitch(coordinator, device_id)
            for device_id in current - set(entities)
        ]
        if new_entities:
            entities.update((entity.device_id, entity) for entity in new_entities)
            async_add_entities(new_entities)

    sync_entities()
    entry.async_on_unload(coordinator.async_add_listener(sync_entities))


class AliceExposureSwitch(AliceHomeEntity, SwitchEntity):
    _attr_translation_key = "exposure"
    _attr_icon = "mdi:account-voice"
    _attr_extra_state_attributes = {"alice_home_control": True}

    def __init__(self, coordinator: AliceHomeCoordinator, device_id: str) -> None:
        super().__init__(coordinator, device_id)
        self._attr_unique_id = f"{device_id}_exposure"

    @property
    def is_on(self) -> bool:
        return bool(self.device["exposed"])

    async def async_turn_on(self, **kwargs) -> None:
        await self.coordinator.client.set_exposed(self.device_id, True)
        await self.coordinator.async_request_refresh()

    async def async_turn_off(self, **kwargs) -> None:
        await self.coordinator.client.set_exposed(self.device_id, False)
        await self.coordinator.async_request_refresh()
