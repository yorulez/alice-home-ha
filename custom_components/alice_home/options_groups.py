"""Stable form sections for publication settings."""
def publication_sections(groups, devices, language="ru"):
    sections = []
    seen = set()
    ru = language == "ru"
    names = {"exposure": "Публиковать в Алисе" if ru else "Publish to Alice",
             "temperature": "Температура" if ru else "Temperature",
             "humidity": "Влажность" if ru else "Humidity",
             "state": "Состояние" if ru else "State"}
    for group_id, group in sorted(groups.items(), key=lambda item: str(item[1]["name"]).casefold()):
        members = [key for key in group["members"] if key in devices]
        selected = [key for key in members if devices[key]["exposed"]]
        label = f'{group["name"]} — ' + (f'передаётся {len(selected)} из {len(members)}' if ru else f'{len(selected)} of {len(members)} published')
        if label in seen:
            label += f' ({group_id[-8:]})'
        seen.add(label)
        options = {}
        for key in members:
            control = group["controls"][key]
            name = names.get(control.get("translation_key"), control.get("name", devices[key]["name"]))
            options[key] = name
        sections.append({"key": label, "field": "Передавать в Алису" if ru else "Publish to Alice", "options": options, "selected": selected})
    return sections


def publication_changes(sections, submitted, devices):
    """Only apply submitted groups and members shown when opening the form."""
    changes = {}
    for section in sections:
        value = submitted.get(section["key"])
        if value is None or section["field"] not in value:
            continue
        selected = set(value[section["field"]])
        for key in section["options"]:
            if key in devices and bool(devices[key]["exposed"]) != (key in selected):
                changes[key] = key in selected
    return changes
