from __future__ import annotations

from typing import Any

from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import AliceHomeCoordinator


class AliceHomeEntity(CoordinatorEntity[AliceHomeCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: AliceHomeCoordinator, device_id: str) -> None:
        super().__init__(coordinator)
        self.device_id = device_id
        self._device = coordinator.data[device_id]
        self._publication_group = coordinator.groups[coordinator.membership[device_id]]

    @property
    def device(self) -> dict[str, Any]:
        current = self.coordinator.data.get(self.device_id)
        if current is not None:
            self._device = current
        return self._device

    @property
    def device_info(self) -> DeviceInfo:
        group_id = self.coordinator.membership.get(self.device_id)
        group = self.coordinator.groups.get(group_id, self._publication_group)
        self._publication_group = group
        return DeviceInfo(
            identifiers={(DOMAIN, group["id"])},
            name=str(group["name"]),
            manufacturer="Alice Home",
            model=str(group["source_id"]),
        )
