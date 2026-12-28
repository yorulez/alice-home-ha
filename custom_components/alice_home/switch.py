from __future__ import annotations

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import AliceHomeCoordinator
from .entity import AliceHomeEntity
from .grouping import all_exposed

CONTROL_NAMES = {
    "en": {"exposure": "Publish to Alice", "temperature": "Temperature", "humidity": "Humidity", "state": "State"},
    "ru": {"exposure": "Публиковать в Алисе", "temperature": "Температура", "humidity": "Влажность", "state": "Состояние"},
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: AliceHomeCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities: dict[str, AliceExposureSwitch | AliceGroupExposureSwitch] = {}

    def sync_entities() -> None:
        desired = {f"{device_id}_exposure": (False, device_id) for device_id in coordinator.data}
        desired.update({
            f"{group_id}_all_exposure": (True, group_id)
            for group_id, group in coordinator.groups.items() if len(group["members"]) > 1
        })
        for unique_id in set(entities) - desired.keys():
            hass.async_create_task(entities.pop(unique_id).async_remove())
        new_entities = []
        for unique_id in desired.keys() - entities.keys():
            is_group, key = desired[unique_id]
            entity = AliceGroupExposureSwitch(coordinator, key) if is_group else AliceExposureSwitch(coordinator, key)
            entities[unique_id] = entity
            new_entities.append(entity)
        if new_entities:
            async_add_entities(new_entities)

    sync_entities()
    entry.async_on_unload(coordinator.async_add_listener(sync_entities))


class AliceExposureSwitch(AliceHomeEntity, SwitchEntity):
    _attr_icon = "mdi:account-voice"
    _attr_extra_state_attributes = {"alice_home_control": True}

    def __init__(self, coordinator: AliceHomeCoordinator, device_id: str) -> None:
        super().__init__(coordinator, device_id)
        self._attr_unique_id = f"{device_id}_exposure"

    @property
    def name(self) -> str:
        group_id = self.coordinator.membership.get(self.device_id)
        group = self.coordinator.groups.get(group_id, {})
        control = group.get("controls", {}).get(self.device_id, {"translation_key": "exposure"})
        key = control.get("translation_key")
        names = CONTROL_NAMES.get(self.coordinator.hass.config.language, CONTROL_NAMES["en"])
        return names[key] if key else control["name"]

    @property
    def is_on(self) -> bool:
        return bool(self.device["exposed"])

    async def async_turn_on(self, **kwargs) -> None:
        await self.coordinator.async_set_exposure([self.device_id], True)

    async def async_turn_off(self, **kwargs) -> None:
        await self.coordinator.async_set_exposure([self.device_id], False)


class AliceGroupExposureSwitch(CoordinatorEntity[AliceHomeCoordinator], SwitchEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "all_exposure"
    _attr_icon = "mdi:checkbox-multiple-marked-outline"

    def __init__(self, coordinator: AliceHomeCoordinator, group_id: str) -> None:
        super().__init__(coordinator)
        self.group_id = group_id
        self._publication_group = coordinator.groups[group_id]
        self._attr_unique_id = f"{group_id}_all_exposure"

    @property
    def publication_group(self):
        return self.coordinator.groups.get(self.group_id, self._publication_group)

    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(
            identifiers={(DOMAIN, self.group_id)},
            name=str(self.publication_group["name"]),
            manufacturer="Alice Home",
            model=str(self.publication_group["source_id"]),
        )

    @property
    def is_on(self) -> bool:
        members = [key for key in self.publication_group["members"] if key in self.coordinator.data]
        return all_exposed(members, self.coordinator.data)

    @property
    def extra_state_attributes(self):
        members = [key for key in self.publication_group["members"] if key in self.coordinator.data]
        return {
            "alice_home_control": True,
            "enabled_count": sum(bool(self.coordinator.data[key]["exposed"]) for key in members),
            "total_count": len(members),
        }

    async def async_turn_on(self, **kwargs) -> None:
        await self.coordinator.async_set_exposure(list(self.publication_group["members"]), True)

    async def async_turn_off(self, **kwargs) -> None:
        await self.coordinator.async_set_exposure(list(self.publication_group["members"]), False)
