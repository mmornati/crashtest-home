"""Read a Home Assistant config directory (read-only) into one JSON snapshot.

Needs no Home Assistant. Never opens secrets.yaml: every `!secret x` becomes
the placeholder "SECRET:x".
"""
import json
import re
from datetime import date, datetime
from pathlib import Path

import yaml

# Kept real: they only hold logic. Everything else becomes a dummy.
LOGIC = ("automation", "script", "scene", "template", "group", "utility_meter",
         "timer", "counter", "schedule", "input_boolean", "input_number",
         "input_select", "input_text", "input_datetime", "input_button")
# Platforms of `sensor:` / `binary_sensor:` that only compute from other entities.
LOGIC_PLATFORMS = {"min_max", "trend", "threshold", "derivative", "integration", "group", "statistics"}
HELPERS = [d for d in LOGIC if d.startswith("input_") or d in ("timer", "counter", "schedule")]
ENTITY_DOMAINS = (
    "alarm_control_panel binary_sensor button calendar camera climate cover device_tracker event fan "
    "humidifier image lawn_mower light lock media_player notify number person plant remote select sensor "
    "siren switch text todo update vacuum valve water_heater weather").split()
ENTITY = re.compile(rf"(?<![\w.])(?:states\.)?((?:{'|'.join(ENTITY_DOMAINS)})\.[a-z0-9_]*[a-z0-9])(?![\w(*])")
VERBS = re.compile(r"\.(turn_o(n|ff)|toggle|(open|close|stop)_cover|set_\w+|select_option|press)$")
ACTION = re.compile(r"[a-z0-9_]+\.[a-z0-9_]+")


class Reader:
    def __init__(self, root: Path):
        self.root, self.warnings = root, []
        reader = self

        class Loader(yaml.SafeLoader):
            pass

        def tag(loader, suffix, node):
            return reader.tag(Path(loader.name), suffix, node, loader)

        Loader.add_multi_constructor("!", tag)
        self.loader = Loader

    def load(self, path: Path):
        path = path.resolve()
        if not path.is_relative_to(self.root):
            self.warnings.append(f"include outside the config directory ignored: {path}")
            return None
        if not path.is_file():
            self.warnings.append(f"missing include: {path.relative_to(self.root)}")
            return None
        with path.open(encoding="utf-8") as f:
            loader = self.loader(f)
            try:
                return loader.get_single_data()
            finally:
                loader.dispose()

    def tag(self, source, name, node, loader):
        value = loader.construct_scalar(node) if isinstance(node, yaml.ScalarNode) else None
        if name == "secret":
            return f"SECRET:{value}"
        if name == "env_var":
            return f"ENV:{value}"
        if name == "include":
            return self.load(source.parent / value)
        if name.startswith("include_dir_"):
            files = sorted(p for p in (source.parent / value).rglob("*.yaml")
                           if not any(part.startswith(".") for part in p.relative_to(source.parent / value).parts)
                           and p.name != "secrets.yaml")
            loaded = [(p.stem, self.load(p)) for p in files]
            if name == "include_dir_named":
                return dict(loaded)
            if name == "include_dir_list":
                return [v for _, v in loaded if v is not None]
            if name == "include_dir_merge_list":
                return [i for _, v in loaded if isinstance(v, list) for i in v]
            if name == "include_dir_merge_named":
                return {k: i for _, v in loaded if isinstance(v, dict) for k, i in v.items()}
        self.warnings.append(f"unsupported tag !{name} in {source.name}")
        return value


def as_list(value):
    return value if isinstance(value, list) else [] if value in (None, {}) else [value]


def merge(into: dict, config: dict):
    """Merge a package (or configuration.yaml itself), as HA does."""
    for key, value in (config or {}).items():
        domain = str(key).split(" ")[0]
        if value is None:
            continue
        if domain in into and isinstance(into[domain], dict) and isinstance(value, dict):
            into[domain].update(value)
        elif domain in into:
            into[domain] = as_list(into[domain]) + as_list(value)
        else:
            into[domain] = value


def walk(node, key=None):
    """Every string of the config, with the key it sits under."""
    if isinstance(node, dict):
        for k, v in node.items():
            yield from walk(k)
            yield from walk(v, k)
    elif isinstance(node, list):
        for v in node:
            yield from walk(v, key)
    elif isinstance(node, str):
        yield key, node


def entities(text):
    """Entity ids in a string; action names and built-up prefixes left out."""
    return [e for e in ENTITY.findall(text) if not VERBS.search(e)]


def storage(root: Path, name: str):
    path = root / ".storage" / name
    return json.loads(path.read_text(encoding="utf-8"))["data"] if path.is_file() else None


def export(config_dir) -> dict:
    root = Path(config_dir).resolve()
    reader = Reader(root)
    raw = reader.load(root / "configuration.yaml")
    if not isinstance(raw, dict):
        raise SystemExit(f"no configuration.yaml in {root}")
    core = raw.pop("homeassistant", None) or {}
    merged = {}
    merge(merged, raw)
    for package in (core.get("packages") or {}).values():
        merge(merged, package)

    logic = {d: merged[d] for d in LOGIC if d in merged}
    for domain in ("sensor", "binary_sensor"):
        kept = [c for c in as_list(merged.get(domain))
                if isinstance(c, dict) and c.get("platform") in LOGIC_PLATFORMS]
        if kept:
            logic[domain] = kept
    # Helpers created in the UI live in .storage, not in YAML.
    for domain in HELPERS:
        for item in (storage(root, domain) or {}).get("items", []):
            item = dict(item)
            logic.setdefault(domain, {})[item.pop("id")] = item

    texts = {}
    for folder, pattern in (("custom_templates", "*.jinja"), ("blueprints", "*.yaml")):
        for path in sorted((root / folder).rglob(pattern)):
            texts[str(path.relative_to(root))] = path.read_text(encoding="utf-8")

    dummies, actions = {}, set()
    for key, text in walk(logic):
        if key in ("action", "service") and ACTION.fullmatch(text):
            actions.add(text)
        else:
            for entity_id in entities(text):
                dummies.setdefault(entity_id, {})
    for path, text in texts.items():
        if path.endswith(".jinja"):
            for entity_id in entities(re.sub(r"{#.*?#}", "", text, flags=re.S)):
                dummies.setdefault(entity_id, {})
    for e in (storage(root, "core.entity_registry") or {}).get("entities", []):
        if not e.get("disabled_by") and e["entity_id"].split(".")[0] in ENTITY_DOMAINS:
            dummies[e["entity_id"]] = {k: v for k, v in {
                "name": e.get("name") or e.get("original_name"), "platform": e.get("platform"),
                "device_class": e.get("device_class") or e.get("original_device_class"),
                "unit": e.get("unit_of_measurement"), "capabilities": e.get("capabilities")}.items() if v}

    version = root / ".HA_VERSION"
    return {
        "format": 1,
        "ha_version": version.read_text().strip() if version.is_file() else None,
        # No coordinates on purpose: a snapshot may be shared.
        "time_zone": core.get("time_zone") or (storage(root, "core.config") or {}).get("time_zone"),
        "logic": logic, "files": texts, "actions": sorted(actions),
        "dummies": dict(sorted(dummies.items())), "warnings": reader.warnings,
    }


def dump(home: dict, out: Path):
    def plain(o):
        if isinstance(o, (date, datetime)):
            return o.isoformat()
        raise TypeError(type(o))
    out.write_text(json.dumps(home, ensure_ascii=False, indent=1, default=plain), encoding="utf-8")
