from __future__ import annotations

from typing import Any

from aiohttp import ClientError, ClientResponseError, ClientSession


class AliceHomeApiError(Exception):
    """Base API error."""


class AliceHomeAuthError(AliceHomeApiError):
    """Authentication failed."""


class AliceHomeBootstrapError(AliceHomeApiError):
    """Initial family registration failed."""


class AliceHomeClient:
    def __init__(self, session: ClientSession, base_url: str, token: str | None = None):
        self._session = session
        self._base_url = base_url.rstrip("/")
        self._token = token

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._token}"} if self._token else {}

    @property
    def session(self) -> ClientSession:
        return self._session

    async def login(self, username: str, password: str) -> dict[str, str]:
        try:
            async with self._session.post(
                f"{self._base_url}/integration/v1/login",
                json={"username": username, "password": password},
            ) as response:
                if response.status == 401:
                    raise AliceHomeAuthError
                response.raise_for_status()
                result = await response.json()
                token = str(result["token"])
        except AliceHomeAuthError:
            raise
        except (ClientError, KeyError, TypeError, ValueError) as error:
            raise AliceHomeApiError from error
        self._token = token
        return {
            "token": token,
            "home_id": str(result["home_id"]),
            "agent_secret": str(result["agent_secret"]),
        }

    async def register(
        self, username: str, connection_name: str, password: str
    ) -> dict[str, str]:
        try:
            async with self._session.post(
                f"{self._base_url}/integration/v1/register",
                json={
                    "username": username,
                    "connection_name": connection_name,
                    "password": password,
                },
            ) as response:
                if response.status in (400, 404, 409):
                    raise AliceHomeBootstrapError
                response.raise_for_status()
                result = await response.json()
                self._token = str(result["token"])
                return {
                    "token": self._token,
                    "home_id": str(result["home_id"]),
                    "agent_secret": str(result["agent_secret"]),
                }
        except AliceHomeBootstrapError:
            raise
        except (ClientError, KeyError, TypeError, ValueError) as error:
            raise AliceHomeApiError from error

    async def bootstrap(
        self,
        bootstrap_token: str,
        username: str,
        home_name: str,
        password: str,
    ) -> dict[str, str]:
        try:
            async with self._session.post(
                f"{self._base_url}/integration/v1/bootstrap",
                json={
                    "bootstrap_token": bootstrap_token,
                    "username": username,
                    "home_name": home_name,
                    "password": password,
                },
            ) as response:
                if response.status in (400, 404, 409):
                    raise AliceHomeBootstrapError
                response.raise_for_status()
                result = await response.json()
                self._token = str(result["token"])
                return {
                    "token": self._token,
                    "home_id": str(result["home_id"]),
                    "agent_secret": str(result["agent_secret"]),
                }
        except AliceHomeBootstrapError:
            raise
        except (ClientError, KeyError, TypeError, ValueError) as error:
            raise AliceHomeApiError from error

    async def devices(self) -> list[dict[str, Any]]:
        try:
            async with self._session.get(
                f"{self._base_url}/integration/v1/devices", headers=self.headers
            ) as response:
                if response.status == 401:
                    raise AliceHomeAuthError
                response.raise_for_status()
                return list((await response.json())["devices"])
        except (AliceHomeAuthError, ClientResponseError):
            raise
        except (ClientError, KeyError, TypeError, ValueError) as error:
            raise AliceHomeApiError from error

    async def set_exposed(self, device_id: str, exposed: bool) -> None:
        try:
            async with self._session.put(
                f"{self._base_url}/integration/v1/devices/{device_id}/exposure",
                headers=self.headers,
                json={"exposed": exposed},
            ) as response:
                if response.status == 401:
                    raise AliceHomeAuthError
                response.raise_for_status()
        except (AliceHomeAuthError, ClientResponseError):
            raise
        except ClientError as error:
            raise AliceHomeApiError from error

    async def set_stream_source(self, device_id: str, stream_source: str) -> None:
        try:
            async with self._session.put(
                f"{self._base_url}/integration/v1/devices/{device_id}/stream-source",
                headers=self.headers,
                json={"stream_source": stream_source},
            ) as response:
                if response.status == 401:
                    raise AliceHomeAuthError
                response.raise_for_status()
        except (AliceHomeAuthError, ClientResponseError):
            raise
        except ClientError as error:
            raise AliceHomeApiError from error
