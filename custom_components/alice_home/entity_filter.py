"""Keep Alice Home's own entities out of the source device catalog."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any


def is_internal_entity(
    entity_id: str,
    attributes: Mapping[str, Any],
    platform: str | None = None,
) -> bool:
    # Registry ownership survives restarts, unavailable states and renaming.
    if platform == "alice_home":
        return True
    if (
        attributes.get("alice_home_control") is True
        or attributes.get("alice_home_device_id")
        or attributes.get("integration") == "alice_home"
    ):
        return True
    # Older, orphaned controls may have lost their registry entry and attributes.
    # Do not classify another integration's registered entities by their names.
    name = str(attributes.get("friendly_name") or "").casefold()
    return platform is None and entity_id.startswith("switch.") and (
        name.endswith("публиковать в алисе")
        or name.endswith("publish to alice")
        or "_publikovat_v_alise" in entity_id
    )
