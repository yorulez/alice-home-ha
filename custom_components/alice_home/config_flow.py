from __future__ import annotations

from typing import Any

from homeassistant import config_entries
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import voluptuous as vol

from .api import AliceHomeApiError, AliceHomeAuthError, AliceHomeClient
from .const import (
    CONF_GATEWAY_URL,
    CONF_GO2RTC_HTTP_URL,
    CONF_GO2RTC_RTSP_URL,
    CONF_TOKEN,
    CONF_USERNAME,
    DEFAULT_GATEWAY_URL,
    DEFAULT_GO2RTC_HTTP_URL,
    DEFAULT_GO2RTC_RTSP_URL,
    DOMAIN,
)


class AliceHomeConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            client = AliceHomeClient(
                async_get_clientsession(self.hass), user_input[CONF_GATEWAY_URL]
            )
            try:
                token = await client.login(user_input[CONF_USERNAME], user_input["password"])
                await client.devices()
            except AliceHomeAuthError:
                errors["base"] = "invalid_auth"
            except AliceHomeApiError:
                errors["base"] = "cannot_connect"
            else:
                unique = f"{user_input[CONF_USERNAME]}@{user_input[CONF_GATEWAY_URL].rstrip('/')}"
                await self.async_set_unique_id(unique)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=f"Alice Home — {user_input[CONF_USERNAME]}",
                    data={
                        CONF_GATEWAY_URL: user_input[CONF_GATEWAY_URL].rstrip("/"),
                        CONF_USERNAME: user_input[CONF_USERNAME],
                        CONF_TOKEN: token,
                        CONF_GO2RTC_HTTP_URL: user_input.get(CONF_GO2RTC_HTTP_URL, "").rstrip("/"),
                        CONF_GO2RTC_RTSP_URL: user_input.get(CONF_GO2RTC_RTSP_URL, "").rstrip("/"),
                    },
                )

        schema = vol.Schema(
            {
                vol.Required(CONF_GATEWAY_URL, default=DEFAULT_GATEWAY_URL): str,
                vol.Required(CONF_USERNAME, default="family"): str,
                vol.Required("password"): str,
                vol.Optional(CONF_GO2RTC_HTTP_URL, default=DEFAULT_GO2RTC_HTTP_URL): str,
                vol.Optional(CONF_GO2RTC_RTSP_URL, default=DEFAULT_GO2RTC_RTSP_URL): str,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)
