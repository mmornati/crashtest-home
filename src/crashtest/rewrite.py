"""Device triggers, conditions and actions, turned into what a dummy can do.

They name devices by registry id and are run by the device's own integration,
which is not there. The ones about an entity become ordinary state triggers,
conditions and actions; the others (a button pressed twice) become an event that
a scenario fires with the `device` step.
"""
EVENT = "crashtest_device"
STATE = {"turned_on": "on", "turned_off": "off", "opened": "open", "closed": "closed", "is_on": "on", "is_off": "off",
         "is_open": "open", "is_closed": "closed", "locked": "locked", "unlocked": "unlocked",
         "is_locked": "locked", "is_unlocked": "unlocked", "no_motion": "off", "motion": "on", "not_occupied": "off",
         "occupied": "on", "is_motion": "on", "is_no_motion": "off", "is_occupied": "on", "is_not_occupied": "off"}
ACTIONS = {"turn_on", "turn_off", "toggle", "press", "open", "close", "stop", "lock", "unlock"}
COVER = {"open": "open_cover", "close": "close_cover", "stop": "stop_cover"}
RESERVED = ("platform", "trigger", "condition", "domain", "device_id", "entity_id", "id", "alias", "enabled",
            "variables", "metadata", "for")


class Rewriter:
    def __init__(self, known, warn):
        self.ids, self.warn = known.get("ids", {}), warn

    def entity(self, item):
        found = item.get("entity_id")
        return self.ids.get(found, found) if found and ("." in found or found in self.ids) else None

    def limits(self, item):
        return {k: item[k] for k in ("above", "below") if k in item}

    def common(self, item):
        return {k: item[k] for k in ("id", "alias", "enabled", "variables", "for") if k in item}

    def trigger(self, item):
        entity, kind = self.entity(item), item.get("type")
        if entity and self.limits(item):
            return {**self.common(item), "trigger": "numeric_state", "entity_id": entity, **self.limits(item)}
        if entity and kind in STATE:
            return {**self.common(item), "trigger": "state", "entity_id": entity, "to": STATE[kind]}
        if entity and kind in ("changed_states", "state_changed"):
            return {**self.common(item), "trigger": "state", "entity_id": entity, "to": None}
        details = {k: v for k, v in item.items() if k not in RESERVED}
        common = {k: v for k, v in self.common(item).items() if k != "for"}
        return {**common, "trigger": "event", "event_type": EVENT,
                "event_data": {"device_id": item.get("device_id"), **details}}

    def condition(self, item):
        entity, kind = self.entity(item), item.get("type")
        if entity and self.limits(item):
            return {**self.common(item), "condition": "numeric_state", "entity_id": entity, **self.limits(item)}
        if entity and kind in STATE:
            return {**self.common(item), "condition": "state", "entity_id": entity, "state": STATE[kind]}
        self.warn(f"device condition not simulated, always false: {item.get('domain')} {kind}")
        return {"condition": "template", "value_template": "{{ false }}"}

    def action(self, item):
        entity, kind = self.entity(item), item.get("type")
        if entity and kind in ACTIONS:
            domain = entity.split(".")[0]
            service = COVER.get(kind, kind) if domain == "cover" else kind
            return {"action": f"{domain}.{service}", "target": {"entity_id": entity}}
        self.warn(f"device action not simulated, only recorded: {item.get('domain')} {kind}")
        return {"action": f"{item.get('domain', 'device')}.device_{kind}", "data": {"device_id": item.get("device_id")}}

    def walk(self, node):
        if isinstance(node, list):
            return [self.walk(n) for n in node]
        if not isinstance(node, dict):
            return node
        if node.get("trigger") == "device" or node.get("platform") == "device":
            return self.trigger(node)
        if node.get("condition") == "device":
            return self.condition(node)
        if "device_id" in node and "domain" in node and "type" in node:
            return self.action(node)
        return {k: self.walk(v) for k, v in node.items()}
