from __future__ import annotations

from datetime import timedelta
import asyncio
import logging
from typing import Any

from aiohttp import ClientError
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import AliceHomeApiError, AliceHomeClient
from .entity_filter import is_internal_entity
from .grouping import group_devices

LOGGER = logging.getLogger(__package__)


class AliceHomeCoordinator(DataUpdateCoordinator[dict[str, dict[str, Any]]]):
    def __init__(
        self,
        hass: HomeAssistant,
        client: AliceHomeClient,
        go2rtc_http_url: str,
        connection_id: str,
    ) -> None:
        super().__init__(
            hass,
            LOGGER,
            name="Alice Home",
            update_interval=timedelta(seconds=30),
        )
        self.client = client
        self.go2rtc_http_url = go2rtc_http_url.rstrip("/")
        self.go2rtc_streams: set[str] = set()
        self.connection_id = connection_id
        self.groups: dict[str, dict[str, Any]] = {}
        self.membership: dict[str, str] = {}
        self._exposure_lock = asyncio.Lock()

    async def async_set_exposure(self, device_ids: list[str], exposed: bool) -> None:
        async with self._exposure_lock:
            try:
                for device_id in device_ids:
                    if device_id in self.data and bool(self.data[device_id]["exposed"]) != exposed:
                        await self.client.set_exposed(device_id, exposed)
            finally:
                # Reflect confirmed server state, including partially failed bulk requests.
                await self.async_request_refresh()

    async def _async_update_data(self) -> dict[str, dict[str, Any]]:
        try:
            devices = await self.client.devices()
        except (AliceHomeApiError, ClientError) as error:
            raise UpdateFailed(str(error)) from error

        self.go2rtc_streams = set()
        if self.go2rtc_http_url:
            try:
                async with self.client.session.get(
                    f"{self.go2rtc_http_url}/api/streams"
                ) as response:
                    if response.ok:
                        self.go2rtc_streams = set((await response.json()).keys())
            except (ClientError, TypeError, ValueError):
                LOGGER.debug("go2rtc is unavailable", exc_info=True)
        registry = er.async_get(self.hass)
        result = {}
        for device in devices:
            if device.get("source_id") == "home_assistant":
                entity_id = str(device.get("native_id", ""))
                registered = registry.async_get(entity_id)
                state = self.hass.states.get(entity_id)
                attributes = dict(state.attributes) if state else {}
                attributes.setdefault("friendly_name", device.get("name", ""))
                if is_internal_entity(
                    entity_id, attributes, registered.platform if registered else None
                ):
                    continue
            result[str(device["id"])] = device
        device_registry = dr.async_get(self.hass)
        sources = {}
        for device in result.values():
            if device["source_id"] != "home_assistant":
                continue
            native_id = str(device["native_id"])
            registered = registry.async_get(native_id)
            physical = device_registry.async_get(registered.device_id) if registered and registered.device_id else None
            if physical:
                state = self.hass.states.get(native_id)
                sources[native_id] = {
                    "device_id": physical.id,
                    "device_name": physical.name_by_user or physical.name,
                    "entity_name": registered.name or registered.original_name,
                    "device_class": (state.attributes.get("device_class") if state else None),
                }
        self.groups, self.membership = group_devices(result, sources, self.connection_id)
        return result
