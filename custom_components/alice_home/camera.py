from __future__ import annotations

from urllib.parse import quote

from homeassistant.components.camera import Camera, CameraEntityFeature, StreamType
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import CONF_GO2RTC_RTSP_URL, DOMAIN
from .coordinator import AliceHomeCoordinator
from .entity import AliceHomeEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: AliceHomeCoordinator = hass.data[DOMAIN][entry.entry_id]
    rtsp_url = entry.data.get(CONF_GO2RTC_RTSP_URL, "")
    if not coordinator.go2rtc_http_url or not rtsp_url:
        return
    entities: dict[str, AliceHomeCamera] = {}

    def sync_entities() -> None:
        current = {
            device_id
            for device_id, device in coordinator.data.items()
            if device["source_id"] == "go2rtc"
        }
        for device_id in set(entities) - current:
            hass.async_create_task(entities.pop(device_id).async_remove())
        new_entities = [
            AliceHomeCamera(coordinator, device_id, rtsp_url)
            for device_id in current - set(entities)
        ]
        if new_entities:
            entities.update((entity.device_id, entity) for entity in new_entities)
            async_add_entities(new_entities)

    sync_entities()
    entry.async_on_unload(coordinator.async_add_listener(sync_entities))


class AliceHomeCamera(AliceHomeEntity, Camera):
    _attr_supported_features = CameraEntityFeature.STREAM
    _attr_frontend_stream_type = StreamType.HLS
    _attr_name = None

    def __init__(
        self,
        coordinator: AliceHomeCoordinator,
        device_id: str,
        rtsp_url: str,
    ) -> None:
        Camera.__init__(self)
        AliceHomeEntity.__init__(self, coordinator, device_id)
        self._rtsp_url = rtsp_url.rstrip("/")
        self._attr_unique_id = f"{device_id}_camera"

    async def stream_source(self) -> str:
        native_id = str(self.device["native_id"])
        alice_alias = f"alice_{native_id}"
        stream_name = (
            alice_alias if alice_alias in self.coordinator.go2rtc_streams else native_id
        )
        return f"{self._rtsp_url}/{quote(stream_name, safe='')}"

    @property
    def extra_state_attributes(self) -> dict[str, str]:
        return {"alice_home_device_id": self.device_id}

    async def async_camera_image(self, width: int | None = None, height: int | None = None) -> bytes | None:
        params = {"src": str(self.device["native_id"])}
        if width:
            params["width"] = str(width)
        if height:
            params["height"] = str(height)
        try:
            async with self.coordinator.client.session.get(
                f"{self.coordinator.go2rtc_http_url}/api/frame.jpeg",
                params=params,
            ) as response:
                if response.ok:
                    return await response.read()
        except Exception:
            return None
        return None
