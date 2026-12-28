"""Group gateway entities by their physical Home Assistant device."""
from __future__ import annotations

from collections import Counter
from typing import Any


def group_devices(
    devices: dict[str, dict[str, Any]],
    sources: dict[str, dict[str, Any]],
    connection_id: str,
) -> tuple[dict[str, dict[str, Any]], dict[str, str]]:
    groups: dict[str, dict[str, Any]] = {}
    membership: dict[str, str] = {}
    for device_id, device in sorted(devices.items()):
        source = sources.get(str(device.get("native_id")), {}) if device["source_id"] == "home_assistant" else {}
        physical_id = source.get("device_id")
        group_id = f"{connection_id}:ha:{physical_id}" if physical_id else device_id
        group = groups.setdefault(group_id, {
            "id": group_id,
            "name": source.get("device_name") or device["name"],
            "source_id": device["source_id"],
            "members": [],
            "controls": {},
        })
        group["members"].append(device_id)
        membership[device_id] = group_id
        kind = source.get("device_class")
        if kind not in {"temperature", "humidity"}:
            kind = next((p.get("parameters", {}).get("instance") for p in device.get("properties", [])
                         if p.get("parameters", {}).get("instance") in {"temperature", "humidity"}), None)
        label = source.get("entity_name") or str(device["name"])
        prefix = str(group["name"]) + " "
        if label.casefold().startswith(prefix.casefold()):
            label = label[len(prefix):]
        if label.casefold() == str(group["name"]).casefold():
            label = ""
        group["controls"][device_id] = {"kind": kind, "name": label, "native_id": device["native_id"]}

    for group in groups.values():
        kinds = Counter(c["kind"] for c in group["controls"].values())
        names = Counter(c["name"].casefold() for c in group["controls"].values())
        for control in group["controls"].values():
            if len(group["members"]) == 1:
                control["translation_key"] = "exposure"
            elif control["kind"] in {"temperature", "humidity"} and kinds[control["kind"]] == 1:
                control["translation_key"] = control["kind"]
            elif not control["name"] and names[""] == 1:
                control["translation_key"] = "state"
            else:
                control["translation_key"] = None
                if not control["name"] or names[control["name"].casefold()] > 1:
                    control["name"] = f'{control["name"] or "State"} ({control["native_id"]})'
    return groups, membership


def all_exposed(member_ids: list[str], devices: dict[str, dict[str, Any]]) -> bool:
    return bool(member_ids) and all(bool(devices[device_id]["exposed"]) for device_id in member_ids)
