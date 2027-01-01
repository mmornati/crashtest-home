"""A plausible state for a device nobody knows the state of.

Only for the analysis of a whole home: `unknown` everywhere hides what a loss changes.
A scenario never gets one: it says itself what it starts from.
"""
CLASSES = {"temperature": 20, "humidity": 50, "moisture": 50, "battery": 80, "voltage": 230, "illuminance": 100,
           "atmospheric_pressure": 1013, "carbon_dioxide": 600, "frequency": 50}
UNITS = {"°C": 20, "°F": 68, "%": 50, "V": 230, "lx": 100, "hPa": 1013, "ppm": 600, "Hz": 50}
DOMAINS = {"person": "home", "device_tracker": "home", "lock": "locked", "vacuum": "docked", "lawn_mower": "docked",
           "alarm_control_panel": "disarmed", "weather": "sunny", "media_player": "off", "fan": "off",
           "humidifier": "off", "remote": "off", "siren": "off", "update": "off", "camera": "idle", "valve": "closed",
           "water_heater": "off", "plant": "ok"}


def state(entity_id, spec, now):
    domain, can = entity_id.split(".")[0], spec.get("capabilities") or {}
    if domain in ("sensor", "select") and can.get("options"):
        return can["options"][0]
    if domain == "number":
        return can.get("min", 0)
    if domain == "sensor":
        kind, unit = spec.get("device_class"), spec.get("unit")
        if kind in ("timestamp", "date"):
            return now if kind == "timestamp" else now[:10]
        if kind in CLASSES and unit != "°F":
            return CLASSES[kind]
        if unit or can.get("state_class"):
            return UNITS.get(unit, 0)
    return DOMAINS.get(domain)


def fill(snapshot, start):
    """The same home with a state for each device that has none, and how many were made up."""
    now = str(start).replace(" ", "T") + "+00:00"
    dummies, count = {}, 0
    for entity_id, spec in snapshot["dummies"].items():
        if spec.get("state") in (None, "unknown") and (value := state(entity_id, spec, now)) is not None:
            spec, count = {**spec, "state": value}, count + 1
        dummies[entity_id] = spec
    return {**snapshot, "dummies": dummies}, count
