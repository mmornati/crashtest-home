"""devices.json: what .storage knows about the devices, minus what is nobody's business.

.storage is not in Git (it holds tokens and keys). This keeps an allow-list of
fields: no unique ids, addresses, config entries, coordinates or credentials.
Integrations also put addresses in names and entity ids: `Cleaner` takes them out.
"""
import json
import re
from pathlib import Path

HELPERS = ("counter", "input_boolean", "input_button", "input_datetime", "input_number",
           "input_select", "input_text", "schedule", "timer")
CAPABILITIES = ("options", "preset_modes", "hvac_modes", "fan_modes", "swing_modes", "supported_color_modes",
                "effect_list", "event_types", "min", "max", "step", "min_temp", "max_temp", "state_class")
HELPER_FIELDS = ("name", "icon", "min", "max", "step", "initial", "mode", "unit_of_measurement", "options",
                 "has_date", "has_time", "duration", "restore", "minimum", "maximum", "pattern",
                 "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


HEX = "[0-9a-fA-F]"
EDGE, END = r"(?<![0-9a-zA-Z])", r"(?![0-9a-zA-Z])"
BYTE = r"(?:25[0-5]|2[0-4]\d|1?\d?\d)"
ADDRESS = re.compile("|".join((
    r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+",  # email
    # The same in an entity id, where me@example.com is me_example_com. Only the usual providers can be told.
    r"[a-z0-9]\w*_(?:gmail|googlemail|hotmail|outlook|live|yahoo|icloud|aol|gmx|proton|protonmail|free|orange"
    r"|laposte|sfr|libero|web)_(?:com|fr|de|it|net|org|me|ch|be|co_uk)(?![a-z0-9])",
    rf"{EDGE}0x{HEX}{{16}}{END}",  # Zigbee
    rf"{EDGE}{HEX}{{2}}(?:([:_ -]){HEX}{{2}})(?:\1{HEX}{{2}}){{4}}(?:(?:\1{HEX}{{2}}){{2}})?{END}",  # MAC, 6 or 8 bytes
    rf"{EDGE}(?=[0-9]*[a-fA-F])(?=[a-fA-F]*[0-9])(?:{HEX}{{16}}|{HEX}{{12}}){END}",  # the same, in one piece
    rf"(?<![0-9a-zA-Z.]){BYTE}(?:\.{BYTE}){{3}}(?![0-9a-zA-Z]|\.\d)",  # IPv4
    rf"{EDGE}(?:10[_-]{BYTE}|192[_-]168|172[_-](?:1[6-9]|2\d|3[01]))(?:[_-]{BYTE}){{2}}{END}",  # IPv4 in an entity id
    rf"(?<![\w:])(?:{HEX}{{1,4}}:){{1,7}}(?::{HEX}{{1,4}})+(?![\w:])|(?<![\w:])(?:{HEX}{{1,4}}:){{7}}{HEX}{{1,4}}(?![\w:])",
)))
WORD = re.compile(r"[0-9a-zA-Z]+")


class Cleaner:
    """Each address becomes `address_1`, `address_2`... the same one wherever it is seen.

    An entity id that the config itself names is kept: the config sits next to
    this file, and the two would no longer match.
    """

    def __init__(self, registered, named=lambda entity_id: False):
        self.named, self.numbers, self.kept, self.ids = named, {}, set(), {}
        # Names often end with half of an address ("shelly-12ab34"): only the registry tells them from a word.
        self.known, serials = {}, set()
        for device in registered:
            for _, value, *_ in [*device.get("connections", []), *device.get("identifiers", [])]:
                for found in ADDRESS.finditer(str(value)):
                    digits = self.digits(found[0])
                    self.known |= {digits: digits, digits[-6:]: digits}
            parts = re.findall(r"[0-9a-z]+", str(device.get("serial_number") or "").lower())
            if len("".join(parts)) >= 6:  # "AB-12 34" is ab_12_34 in an entity id
                serials.add(r"[\W_]*".join(parts))
        self.serials = re.compile(rf"{EDGE}(?:{'|'.join(sorted(serials, key=len, reverse=True))}){END}",
                                  re.IGNORECASE) if serials else None

    @staticmethod
    def digits(text):
        found = re.sub(r"[:_ -]", "", text.lower())
        return found.removeprefix("0x")

    def number(self, digits):
        digits = self.known.get(digits, digits)
        return self.numbers.setdefault(digits, len(self.numbers) + 1)

    def text(self, text):
        glue = " " if " " in text else "_"
        if self.serials:
            text = self.serials.sub(lambda m: f"address{glue}{self.number(re.sub(r'[\W_]', '', m[0].lower()))}", text)
        text = ADDRESS.sub(lambda m: f"address{glue}{self.number(self.digits(m[0]))}", text)
        return WORD.sub(lambda m: f"address{glue}{self.number(m[0].lower())}" if m[0].lower() in self.known else m[0],
                        text)

    def entity(self, entity_id):
        if entity_id not in self.ids:
            clean = self.text(entity_id)
            if clean != entity_id and self.named(entity_id):
                self.kept.add(entity_id)
                clean = entity_id
            self.ids[entity_id] = clean
        return self.ids[entity_id]

    def walk(self, node):
        if isinstance(node, dict):
            return {self.text(k): self.walk(v) for k, v in node.items()}
        if isinstance(node, list):
            return [self.walk(v) for v in node]
        if isinstance(node, str):  # members of a group are entity ids too
            return self.ids.get(node) or self.text(node)
        return node


def off_limits(root, path):
    """Why this file of the config must not be read, links followed. None: it may."""
    real = path.resolve()
    if not real.is_relative_to(root):
        return "outside the config directory"
    # As written and as found, whatever the case: on a Mac or Windows, `.STORAGE` is the same directory.
    parts = {p.casefold() for p in (*path.parts[len(root.parts):], *real.relative_to(root).parts)}
    if parts & {"secrets.yaml", ".storage"}:
        return "that holds secrets"
    return None


def named_in(root):
    """Is this entity id somewhere in the config? Read once, and only if there is an address to look for."""
    root, ids = Path(root).resolve(), None

    def named(entity_id):
        nonlocal ids
        if ids is None:
            ids = set()
            for path in root.rglob("*"):
                if (path.suffix in (".yaml", ".yml", ".jinja") and not off_limits(root, path)
                        and not any(part.startswith(".") for part in path.relative_to(root).parts)):
                    ids.update(re.findall(r"\w+\.\w+", path.read_text(encoding="utf-8", errors="replace")))
        return entity_id in ids
    return named


def storage(root: Path, name: str):
    path = root / ".storage" / name
    return json.loads(path.read_text(encoding="utf-8"))["data"] if path.is_file() else {}


def kept(source, fields):
    return {k: source[k] for k in fields if source.get(k) is not None}


def full_name(entity, device):
    """What Home Assistant shows: "Cellar plug Power", when the entity itself is only called "Power"."""
    if entity.get("name"):  # chosen by a person
        return entity["name"]
    own = entity.get("original_name")
    if entity.get("has_entity_name") and device and not str(own or "").startswith(device):
        return f"{device} {own}" if own else device
    return own


def build(registry, areas, registered, helpers, time_zone, named=lambda entity_id: False, kept_ids=None):
    """`kept_ids`: a set that receives the entity ids kept in spite of an address in them."""
    areas = {a["id"]: a["name"] for a in areas}
    device_name = {d["id"]: d.get("name_by_user") or d.get("name") for d in registered}
    device_area = {d["id"]: d.get("area_id") for d in registered}
    entities = {}
    for e in registry:
        if e.get("disabled_by"):
            continue
        entities[e["entity_id"]] = {k: v for k, v in {
            "name": full_name(e, device_name.get(e.get("device_id"))), "platform": e.get("platform"),
            "area": e.get("area_id") or device_area.get(e.get("device_id")),
            "device": e.get("device_id"),
            "device_class": e.get("device_class") or e.get("original_device_class"),
            "unit": e.get("unit_of_measurement"),
            # Only there to be looked at or set up: diagnostics, signal strength, identify buttons.
            "category": e.get("entity_category"),
            "capabilities": kept(e.get("capabilities") or {}, CAPABILITIES)}.items() if v}
    found = {}
    for domain, items in helpers.items():
        if items:
            # `initial` text could be anything typed in a box: left out.
            fields = [f for f in HELPER_FIELDS if not (domain == "input_text" and f == "initial")]
            found[domain] = {i["id"]: kept(i, fields) for i in sorted(items, key=lambda i: i["id"])}
    # Random ids made up by HA: device triggers point at them.
    ids = {e["id"]: e["entity_id"] for e in registry if e.get("id") and e["entity_id"] in entities}
    cleaner = Cleaner(registered, named)
    renamed = {e: cleaner.entity(e) for e in sorted(entities)}
    if kept_ids is not None:
        kept_ids |= cleaner.kept
    return {"format": 1, "time_zone": time_zone, "areas": cleaner.walk(areas), "helpers": cleaner.walk(found),
            "entities": dict(sorted((renamed[e], cleaner.walk(spec)) for e, spec in entities.items())),
            "ids": {i: renamed[e] for i, e in ids.items()},
            "devices": cleaner.walk(device_name)}, cleaner


def read(config_dir, kept_ids=None) -> dict | None:
    root = Path(config_dir)
    registry = storage(root, "core.entity_registry")
    if not registry:
        return None
    return build(registry["entities"], storage(root, "core.area_registry").get("areas", []),
                 storage(root, "core.device_registry").get("devices", []),
                 {domain: storage(root, domain).get("items", []) for domain in HELPERS},
                 storage(root, "core.config").get("time_zone"), named_in(root), kept_ids)[0]
