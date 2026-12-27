from __future__ import annotations

from typing import Any

from homeassistant import config_entries
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import voluptuous as vol

from .api import (
    AliceHomeApiError,
    AliceHomeAuthError,
    AliceHomeBootstrapError,
    AliceHomeClient,
)
from .const import (
    CONF_AGENT_SECRET,
    CONF_GATEWAY_URL,
    CONF_GO2RTC_HTTP_URL,
    CONF_GO2RTC_RTSP_URL,
    CONF_HOME_ID,
    CONF_TOKEN,
    CONF_USERNAME,
    DEFAULT_GATEWAY_URL,
    DEFAULT_GO2RTC_HTTP_URL,
    DEFAULT_GO2RTC_RTSP_URL,
    DOMAIN,
)


def connection_fields() -> dict[vol.Marker, type]:
    return {
        vol.Required(CONF_GATEWAY_URL, default=DEFAULT_GATEWAY_URL): str,
        vol.Required(CONF_USERNAME, default="family"): str,
        vol.Required("password"): str,
        vol.Optional(CONF_GO2RTC_HTTP_URL, default=DEFAULT_GO2RTC_HTTP_URL): str,
        vol.Optional(CONF_GO2RTC_RTSP_URL, default=DEFAULT_GO2RTC_RTSP_URL): str,
    }


class AliceHomeConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        return self.async_show_menu(
            step_id="user", menu_options=["login", "register"]
        )

    async def async_step_login(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            client = AliceHomeClient(
                async_get_clientsession(self.hass), user_input[CONF_GATEWAY_URL]
            )
            try:
                result = await client.login(user_input[CONF_USERNAME], user_input["password"])
                await client.devices()
            except AliceHomeAuthError:
                errors["base"] = "invalid_auth"
            except AliceHomeApiError:
                errors["base"] = "cannot_connect"
            else:
                return await self._create_entry(user_input, result)

        return self.async_show_form(
            step_id="login", data_schema=vol.Schema(connection_fields()), errors=errors
        )

    async def async_step_register(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            if user_input["password"] != user_input["password_confirm"]:
                errors["base"] = "password_mismatch"
            else:
                client = AliceHomeClient(
                    async_get_clientsession(self.hass), user_input[CONF_GATEWAY_URL]
                )
                try:
                    result = await client.register(
                        user_input[CONF_USERNAME],
                        user_input["connection_name"],
                        user_input["password"],
                    )
                except AliceHomeBootstrapError:
                    errors["base"] = "registration_unavailable"
                except AliceHomeApiError:
                    errors["base"] = "cannot_connect"
                else:
                    return await self._create_entry(user_input, result)

        schema = vol.Schema(
            {
                vol.Required(CONF_GATEWAY_URL, default=DEFAULT_GATEWAY_URL): str,
                vol.Required(CONF_USERNAME): str,
                vol.Required("connection_name", default="Дом"): str,
                vol.Required("password"): str,
                vol.Required("password_confirm"): str,
                vol.Optional(CONF_GO2RTC_HTTP_URL, default=""): str,
                vol.Optional(CONF_GO2RTC_RTSP_URL, default=""): str,
            }
        )
        return self.async_show_form(step_id="register", data_schema=schema, errors=errors)

    async def _create_entry(
        self, user_input: dict[str, Any], credentials: dict[str, str]
    ) -> config_entries.ConfigFlowResult:
        gateway_url = user_input[CONF_GATEWAY_URL].rstrip("/")
        username = user_input[CONF_USERNAME]
        await self.async_set_unique_id(f"{username}@{gateway_url}")
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title=f"Alice Home — {username}",
            data={
                CONF_GATEWAY_URL: gateway_url,
                CONF_USERNAME: username,
                CONF_TOKEN: credentials["token"],
                CONF_HOME_ID: credentials["home_id"],
                CONF_AGENT_SECRET: credentials["agent_secret"],
                CONF_GO2RTC_HTTP_URL: user_input.get(CONF_GO2RTC_HTTP_URL, "").rstrip("/"),
                CONF_GO2RTC_RTSP_URL: user_input.get(CONF_GO2RTC_RTSP_URL, "").rstrip("/"),
            },
        )
