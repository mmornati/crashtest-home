"""Read a Home Assistant config directory (read-only) into one JSON snapshot.

Needs no Home Assistant. Never opens secrets.yaml: every `!secret x` becomes
the placeholder "SECRET:x".
"""
import json
import re
from datetime import date, datetime
from pathlib import Path

import yaml

from . import devices
from .rewrite import Rewriter

# Kept real: they only hold logic. Everything else becomes a dummy.
LOGIC = ("automation", "script", "scene", "template", "group", "utility_meter",
         "timer", "counter", "schedule", "input_boolean", "input_number",
         "input_select", "input_text", "input_datetime", "input_button")
# Platforms of `sensor:` / `binary_sensor:` that only compute from other entities.
LOGIC_PLATFORMS = {"min_max", "trend", "threshold", "derivative", "integration", "group", "statistics"}
ENTITY_DOMAINS = (
    "alarm_control_panel binary_sensor button calendar camera climate cover device_tracker event fan "
    "humidifier image lawn_mower light lock media_player notify number person plant remote select sensor "
    "siren switch text todo update vacuum valve water_heater weather").split()
ENTITY = re.compile(rf"(?<![\w.])(?:states\.)?((?:{'|'.join(ENTITY_DOMAINS)})\.[a-z0-9_]*[a-z0-9])(?![\w(*]|['\"]\s*~)")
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
        if why := devices.off_limits(self.root, path):
            self.warnings.append(f"include {why} ignored: {path}")
            return None
        path = path.resolve()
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


LABELS = ("alias", "name", "friendly_name", "id", "unique_id", "default_entity_id")


def places(logic):
    """Each piece of the config with the name a person knows it by."""
    for domain, content in logic.items():
        for block in as_list(content) if isinstance(content, list) else [content]:
            if domain == "template" and isinstance(block, dict):
                # One block can hold many sensors, and a trigger they share.
                items = [(kind, i) for kind, v in block.items() for i in as_list(v)]
            elif isinstance(content, dict):
                if domain == "script":  # `fields` only documents it, with made-up examples
                    content = {k: {**v, "fields": None} if isinstance(v, dict) else v for k, v in content.items()}
                items = [(domain, {"alias": (v or {}).get("alias") or k, "body": v}) if isinstance(v, dict)
                         else (domain, {"alias": k, "body": v}) for k, v in content.items()]
            else:
                items = [(domain, block)]
            for kind, item in items:
                label = next((item[k] for k in LABELS if isinstance(item, dict) and item.get(k)), None)
                kind = f"template {kind}" if domain == "template" else kind
                yield f"{kind}: {label}" if label else kind, item


def made_in_yaml(config):
    """Names that integrations we do not run may give to their entities: those are not in the registry."""
    found = set()
    for key, text in walk(config):
        if key in (*LABELS, "object_id", None) or len(text) < 60:
            found.add(re.sub(r"[^a-z0-9]+", "_", text.lower().split(".")[-1]).strip("_"))
    return found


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
    # The live registry if it is there, else the file committed with the config.
    saved = root / "crashtest" / "devices.json"
    known = devices.read(root) or (json.loads(saved.read_text(encoding="utf-8")) if saved.is_file() else
                                   {"time_zone": None, "helpers": {}, "entities": {}})
    states = root / "crashtest" / "states.json"
    states = json.loads(states.read_text(encoding="utf-8"))["states"] if states.is_file() else {}
    for domain, helpers in known["helpers"].items():
        logic[domain] = {**helpers, **logic.get(domain, {})}

    rewriter = Rewriter(known, reader.warnings.append)
    for domain in ("automation", "script"):
        if domain in logic:
            logic[domain] = rewriter.walk(logic[domain])

    texts = {}
    for folder, pattern in (("custom_templates", "*.jinja"), ("blueprints", "*.yaml")):
        for path in sorted((root / folder).rglob(pattern)):
            if why := devices.off_limits(root, path):
                reader.warnings.append(f"file {why} ignored: {path.relative_to(root)}")
                continue
            texts[str(path.relative_to(root))] = path.read_text(encoding="utf-8")

    used, actions = {}, {}
    for place, item in places(logic):
        for key, text in walk(item):
            if key in ("action", "service") and ACTION.fullmatch(text):
                actions.setdefault(text, {})[place] = None
            else:
                for entity_id in entities(text):
                    used.setdefault(entity_id, {})[place] = None
    for path, text in texts.items():
        if path.endswith(".jinja"):
            for entity_id in entities(re.sub(r"{#.*?#}", "", text, flags=re.S)):
                used.setdefault(entity_id, {})[path] = None
    dummies = {entity_id: {} for entity_id in used}
    if any("zone.home" in text for _, item in places(logic) for _, text in walk(item)):
        dummies["zone.home"] = {"name": "People at home", "state": "1"}  # always there in Home Assistant
    dummies.update({e: spec for e, spec in known["entities"].items() if e.split(".")[0] in ENTITY_DOMAINS})

    for entity_id, saved in states.items():
        if entity_id in dummies:
            dummies[entity_id] = {**dummies[entity_id], **saved}

    # Named by the config, but nowhere to be seen. Without a list of devices, nobody can tell.
    there = {**known["entities"], **states}
    elsewhere = made_in_yaml({d: v for d, v in merged.items() if d not in logic or d in ("sensor", "binary_sensor")})
    missing = [e for e in used if e not in there and e.split(".")[1] not in elsewhere] if known["entities"] else []

    version = root / ".HA_VERSION"
    return {
        "format": 1,
        "ha_version": version.read_text().strip() if version.is_file() else None,
        # No coordinates on purpose: a snapshot may be shared.
        "time_zone": core.get("time_zone") or known["time_zone"],
        "logic": logic, "files": texts, "actions": {a: list(w) for a, w in sorted(actions.items())},
        "used": {e: list(w) for e, w in sorted(used.items())}, "missing": sorted(missing),
        "dummies": dict(sorted(dummies.items())), "areas": known.get("areas", {}), "warnings": reader.warnings,
    }


def dump(home: dict, out: Path):
    def plain(o):
        if isinstance(o, (date, datetime)):
            return o.isoformat()
        raise TypeError(type(o))
    out.write_text(json.dumps(home, ensure_ascii=False, indent=1, default=plain), encoding="utf-8")
