from __future__ import annotations

from typing import Final

DOMAIN: Final = "alice_home"
PLATFORMS: Final = ["camera", "switch"]

CONF_GATEWAY_URL: Final = "gateway_url"
CONF_TOKEN: Final = "token"
CONF_HOME_ID: Final = "home_id"
CONF_AGENT_SECRET: Final = "agent_secret"
CONF_USERNAME: Final = "username"
CONF_GO2RTC_HTTP_URL: Final = "go2rtc_http_url"
CONF_GO2RTC_RTSP_URL: Final = "go2rtc_rtsp_url"

DEFAULT_GATEWAY_URL: Final = "https://alice-home.yorulez.ru"
DEFAULT_GO2RTC_HTTP_URL: Final = ""
DEFAULT_GO2RTC_RTSP_URL: Final = ""
