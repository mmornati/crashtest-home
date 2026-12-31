"""devices.json: what .storage knows about the devices, minus what is nobody's business.

.storage is not in Git (it holds tokens and keys). This keeps an allow-list of
fields: no unique ids, addresses, config entries, coordinates or credentials.
"""
import json
from pathlib import Path

HELPERS = ("counter", "input_boolean", "input_button", "input_datetime", "input_number",
           "input_select", "input_text", "schedule", "timer")
CAPABILITIES = ("options", "preset_modes", "hvac_modes", "fan_modes", "swing_modes", "supported_color_modes",
                "effect_list", "event_types", "min", "max", "step", "min_temp", "max_temp", "state_class")
HELPER_FIELDS = ("name", "icon", "min", "max", "step", "initial", "mode", "unit_of_measurement", "options",
                 "has_date", "has_time", "duration", "restore", "minimum", "maximum", "pattern",
                 "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def storage(root: Path, name: str):
    path = root / ".storage" / name
    return json.loads(path.read_text(encoding="utf-8"))["data"] if path.is_file() else {}


def kept(source, fields):
    return {k: source[k] for k in fields if source.get(k) is not None}


def read(config_dir) -> dict | None:
    root = Path(config_dir)
    registry = storage(root, "core.entity_registry")
    if not registry:
        return None
    areas = {a["id"]: a["name"] for a in storage(root, "core.area_registry").get("areas", [])}
    registered = storage(root, "core.device_registry").get("devices", [])
    device_area = {d["id"]: d.get("area_id") for d in registered}
    entities = {}
    for e in registry["entities"]:
        if e.get("disabled_by"):
            continue
        entities[e["entity_id"]] = {k: v for k, v in {
            "name": e.get("name") or e.get("original_name"), "platform": e.get("platform"),
            "area": e.get("area_id") or device_area.get(e.get("device_id")),
            "device_class": e.get("device_class") or e.get("original_device_class"),
            "unit": e.get("unit_of_measurement"),
            "capabilities": kept(e.get("capabilities") or {}, CAPABILITIES)}.items() if v}
    helpers = {}
    for domain in HELPERS:
        items = storage(root, domain).get("items", [])
        if items:
            # `initial` text could be anything typed in a box: left out.
            fields = [f for f in HELPER_FIELDS if not (domain == "input_text" and f == "initial")]
            helpers[domain] = {i["id"]: kept(i, fields) for i in sorted(items, key=lambda i: i["id"])}
    # Random ids made up by HA: device triggers point at them.
    ids = {e["id"]: e["entity_id"] for e in registry["entities"] if e.get("id") and e["entity_id"] in entities}
    return {"format": 1, "time_zone": storage(root, "core.config").get("time_zone"),
            "areas": areas, "helpers": helpers, "entities": dict(sorted(entities.items())),
            "ids": ids,
            "devices": {d["id"]: d.get("name_by_user") or d.get("name") for d in registered}}
