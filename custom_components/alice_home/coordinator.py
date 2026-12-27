from __future__ import annotations

from datetime import timedelta
import logging
from typing import Any

from aiohttp import ClientError
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import AliceHomeApiError, AliceHomeClient

LOGGER = logging.getLogger(__package__)


class AliceHomeCoordinator(DataUpdateCoordinator[dict[str, dict[str, Any]]]):
    def __init__(
        self,
        hass: HomeAssistant,
        client: AliceHomeClient,
        go2rtc_http_url: str,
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
        return {str(device["id"]): device for device in devices}
