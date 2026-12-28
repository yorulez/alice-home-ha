from __future__ import annotations

import asyncio
import contextlib
from typing import Any
from urllib.parse import urlsplit, urlunsplit
import uuid

from aiohttp import ClientError, ClientSession, WSMsgType
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import device_registry as dr

from .entity_filter import is_internal_entity


DEVICE_NAMESPACE = uuid.UUID("57453c07-1f12-47ea-98b2-a0dcac2891f4")
ON_OFF = {
    "type": "devices.capabilities.on_off",
    "retrievable": True,
    "reportable": True,
}


class AliceHomeAgent:
    def __init__(
        self,
        hass: HomeAssistant,
        session: ClientSession,
        gateway_url: str,
        home_id: str,
        agent_secret: str,
        go2rtc_http_url: str,
    ) -> None:
        self.hass = hass
        self.session = session
        self.home_id = home_id
        self.agent_secret = agent_secret
        self.go2rtc_http_url = go2rtc_http_url.rstrip("/")
        parsed = urlsplit(gateway_url)
        self.ws_url = urlunsplit(
            ("wss" if parsed.scheme == "https" else "ws", parsed.netloc, "/agent/ws", "", "")
        )
        self.devices: dict[str, dict[str, Any]] = {}
        self._task: asyncio.Task[None] | None = None

    def start(self) -> None:
        self._task = self.hass.async_create_background_task(
            self._run_forever(), "Alice Home agent"
        )

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task

    def _device_id(self, source_id: str, native_id: str) -> str:
        return str(
            uuid.uuid5(DEVICE_NAMESPACE, f"{self.home_id}:{source_id}:{native_id}")
        )

    def _state_device(self, state: State) -> dict[str, Any] | None:
        entity_id = state.entity_id
        domain = entity_id.partition(".")[0]
        attributes = state.attributes
        registered = er.async_get(self.hass).async_get(entity_id)
        if is_internal_entity(
            entity_id, attributes, registered.platform if registered else None
        ):
            return None
        name = str(attributes.get("friendly_name") or entity_id)
        if entity_id.endswith("_permit_join") or "permit join" in name.lower():
            return None
        available = state.state not in {"unknown", "unavailable"}
        capabilities: list[dict[str, Any]] = []
        capability_state: list[dict[str, Any]] = []
        properties: list[dict[str, Any]] = []
        property_state: list[dict[str, Any]] = []

        if domain == "light":
            device_type = "devices.types.light"
            capabilities.append(dict(ON_OFF))
            capability_state.append(
                {"type": ON_OFF["type"], "state": {"instance": "on", "value": state.state == "on"}}
            )
            if "brightness" in attributes:
                capabilities.append(
                    {
                        "type": "devices.capabilities.range",
                        "retrievable": True,
                        "reportable": True,
                        "parameters": {
                            "instance": "brightness",
                            "unit": "unit.percent",
                            "range": {"min": 0, "max": 100, "precision": 1},
                        },
                    }
                )
                capability_state.append(
                    {
                        "type": "devices.capabilities.range",
                        "state": {
                            "instance": "brightness",
                            "value": round(float(attributes.get("brightness") or 0) * 100 / 255),
                        },
                    }
                )
        elif domain in {"switch", "input_boolean", "fan"}:
            device_type = "devices.types.switch"
            capabilities.append(dict(ON_OFF))
            capability_state.append(
                {"type": ON_OFF["type"], "state": {"instance": "on", "value": state.state == "on"}}
            )
        elif domain == "sensor":
            instance = {"temperature": "temperature", "humidity": "humidity"}.get(
                str(attributes.get("device_class", ""))
            )
            if not instance:
                return None
            try:
                value = float(state.state)
            except ValueError:
                return None
            device_type = "devices.types.sensor"
            prop = {
                "type": "devices.properties.float",
                "retrievable": True,
                "reportable": True,
                "parameters": {
                    "instance": instance,
                    "unit": str(attributes.get("unit_of_measurement", "")),
                },
            }
            properties.append(prop)
            property_state.append(
                {
                    "type": prop["type"],
                    "state": {"instance": instance, "value": value},
                }
            )
        else:
            return None

        physical = dr.async_get(self.hass).async_get(registered.device_id) if registered and registered.device_id else None
        return {
            "physical_device_id": physical.id if physical else None,
            "physical_device_name": (physical.name_by_user or physical.name) if physical else None,
            "id": self._device_id("home_assistant", entity_id),
            "home_id": self.home_id,
            "source_id": "home_assistant",
            "native_id": entity_id,
            "name": name,
            "device_type": device_type,
            "room": attributes.get("room"),
            "description": None,
            "capabilities": capabilities,
            "properties": properties,
            "state": {"capabilities": capability_state, "properties": property_state},
            "online": available,
            "exposed": False,
        }

    async def _discover(self) -> list[dict[str, Any]]:
        result = [
            device
            for state in self.hass.states.async_all()
            if (device := self._state_device(state)) is not None
        ]
        if self.go2rtc_http_url:
            try:
                async with self.session.get(
                    f"{self.go2rtc_http_url}/api/streams"
                ) as response:
                    response.raise_for_status()
                    streams = await response.json()
                for name in streams:
                    result.append(
                        {
                            "id": self._device_id("go2rtc", str(name)),
                            "home_id": self.home_id,
                            "source_id": "go2rtc",
                            "native_id": str(name),
                            "name": str(name).replace("_", " "),
                            "device_type": "devices.types.camera",
                            "room": None,
                            "description": None,
                            "capabilities": [
                                {
                                    "type": "devices.capabilities.video_stream",
                                    "retrievable": False,
                                    "reportable": False,
                                    "parameters": {"protocols": ["hls"]},
                                }
                            ],
                            "properties": [],
                            "state": {},
                            "online": True,
                            "exposed": False,
                        }
                    )
            except (ClientError, TypeError, ValueError):
                pass
        self.devices = {str(item["id"]): item for item in result}
        return result

    async def _run_forever(self) -> None:
        delay = 1.0
        while True:
            try:
                await self._connected()
                delay = 1.0
            except (ClientError, asyncio.TimeoutError, ConnectionError):
                await asyncio.sleep(delay)
                delay = min(delay * 2, 30)

    async def _connected(self) -> None:
        async with self.session.ws_connect(self.ws_url, heartbeat=20) as socket:
            await socket.send_json(
                {"type": "hello", "home_id": self.home_id, "secret": self.agent_secret}
            )
            hello = await socket.receive_json()
            if hello.get("type") != "hello_ok":
                raise ConnectionError("gateway rejected integration agent")
            await self._sync(socket)
            sync_task = asyncio.create_task(self._sync_loop(socket))
            try:
                async for message in socket:
                    if message.type == WSMsgType.TEXT:
                        await self._command(socket, message.json())
                    elif message.type in {WSMsgType.ERROR, WSMsgType.CLOSED}:
                        break
            finally:
                sync_task.cancel()
                await asyncio.gather(sync_task, return_exceptions=True)

    async def _sync_loop(self, socket: Any) -> None:
        while True:
            await asyncio.sleep(30)
            await self._sync(socket)

    async def _sync(self, socket: Any) -> None:
        await socket.send_json({"type": "device_sync", "devices": await self._discover()})

    async def _command(self, socket: Any, message: dict[str, Any]) -> None:
        if message.get("type") != "command":
            return
        request_id = str(message.get("request_id"))
        command = str(message.get("command"))
        payload = message.get("payload") or {}
        try:
            if command == "query":
                await self._discover()
                requested = set(payload.get("device_ids") or [])
                result = {
                    "devices": [
                        {
                            "id": item["id"],
                            "capabilities": item["state"].get("capabilities", []),
                            "properties": item["state"].get("properties", []),
                        }
                        for item in self.devices.values()
                        if item["id"] in requested
                    ]
                }
            elif command == "action":
                result = {"devices": await self._action(payload.get("devices") or [])}
            else:
                result = {"devices": []}
        except (ValueError, RuntimeError) as error:
            result = {"error": str(error)}
        await socket.send_json(
            {"type": "command_result", "request_id": request_id, "payload": result}
        )

    async def _action(self, requested: list[dict[str, Any]]) -> list[dict[str, Any]]:
        result = []
        for item in requested:
            device = self.devices.get(str(item.get("id")))
            if not device or device["source_id"] != "home_assistant":
                continue
            entity_id = str(device["native_id"])
            domain = entity_id.partition(".")[0]
            capability_results = []
            for capability in item.get("capabilities") or []:
                cap_type = capability.get("type")
                state = capability.get("state") or {}
                try:
                    if cap_type == "devices.capabilities.on_off":
                        service = "turn_on" if state.get("value") else "turn_off"
                        data = {"entity_id": entity_id}
                    elif cap_type == "devices.capabilities.range" and state.get("instance") == "brightness":
                        service = "turn_on"
                        data = {
                            "entity_id": entity_id,
                            "brightness_pct": max(0, min(100, float(state.get("value", 0)))),
                        }
                    else:
                        raise ValueError("unsupported capability")
                    await self.hass.services.async_call(domain, service, data, blocking=True)
                    action_result = {"status": "DONE"}
                except (ValueError, RuntimeError):
                    action_result = {"status": "ERROR", "error_code": "INVALID_ACTION"}
                capability_results.append(
                    {
                        "type": cap_type,
                        "state": {"instance": state.get("instance"), "action_result": action_result},
                    }
                )
            result.append({"id": device["id"], "capabilities": capability_results})
        return result
