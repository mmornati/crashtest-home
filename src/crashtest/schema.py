"""A JSON Schema of the scenario format, for editors: `crashtest schema > crashtest.schema.json`."""

ENTITY = r"^[a-z_]+\.[a-z0-9_]+$"
DURATION = {"type": "string", "pattern": r"^\s*(\d+(\.\d+)?\s*(min|[smhd])\s*)+$", "examples": ["30s", "10min", "1h30min"]}
VALUES = {"type": "object", "propertyNames": {"pattern": ENTITY}, "minProperties": 1}
ENTITIES = {"oneOf": [{"type": "string", "pattern": ENTITY}, {"type": "array", "items": {"type": "string", "pattern": ENTITY}},
                      {"type": "object", "required": ["network"], "additionalProperties": False,
                       "properties": {"network": {"type": "string", "examples": ["mqtt", "hue"]}}}]}
CALL = {"oneOf": [{"type": "string", "pattern": ENTITY}, {
    "type": "object", "required": ["action"], "properties": {
        "action": {"type": "string", "pattern": ENTITY}, "entity_id": {"type": "string"},
        "times": {"type": "integer", "minimum": 0}}}]}
RESPOND = {"type": "object", "propertyNames": {"pattern": ENTITY}, "additionalProperties": {
    "type": ["object", "null"], "properties": {"fail": {"type": "string"}, "after": DURATION}}}
STEPS = {
    "set": (VALUES, "Change devices or helpers. A value, or attributes with an optional `state`."),
    "lose": (ENTITIES, "Make devices unavailable."),
    "restore": (ENTITIES, "Bring them back with the value they had."),
    "freeze": (ENTITIES, "They keep saying the same thing, whatever really happens."),
    "unfreeze": (ENTITIES, "They catch up with what they really are."),
    "wait": (DURATION, "Let time pass. Every timer on the way runs."),
    "until": ({"type": "string", "pattern": r"^([01]?\d|2[0-3]):[0-5]\d$"}, 'Go to the next 05:30. With quotes: "05:30".'),
    "event": ({"type": "object", "required": ["type"], "properties": {"type": {"type": "string"}, "data": {"type": "object"}}},
              "Fire an event on the bus."),
    "mqtt": ({"type": "object", "required": ["topic"], "properties": {"topic": {"type": "string"}, "payload": {}}},
             "Receive an MQTT message."),
    "device": ({"type": "object", "properties": {"device_id": {"type": "string"}, "type": {"type": "string"},
                                                 "subtype": {"type": "string"}}},
               "Fire a device trigger that has no entity, such as a button pressed twice."),
    "respond": (RESPOND, "Change what a service answers from now on."),
    "forget_calls": ({}, "Count calls from here."),
    "expect": (VALUES, 'Check states. A value, "> 3", "2..4" or "not on".'),
    "expect_template": ({"type": "object"}, "Check what a template gives."),
    "expect_called": (CALL, "Check that an action was called, with part of its data."),
    "expect_not_called": (CALL, "Check that an action was not called."),
}


def schema():
    step = {"type": "object", "minProperties": 1, "maxProperties": 1, "additionalProperties": False,
            "properties": {name: {**what, "description": text} for name, (what, text) in STEPS.items()}}
    scenario = {
        "type": "object", "required": ["scenario", "start", "steps"], "additionalProperties": False,
        "properties": {
            "scenario": {"type": "string", "description": "What should happen, in one sentence."},
            "start": {"description": "Local date and time, such as 2026-12-15 12:00:00."},
            "time_zone": {"type": "string", "examples": ["Europe/Paris"]},
            "given": {**VALUES, "description": "The home at the start."},
            "respond": {**RESPOND, "description": "What services answer."},
            "react": {"type": "array", "description": "Ties between devices: a plug that is off draws nothing.", "items": {
                "type": "object", "required": ["when", "set"], "additionalProperties": False,
                "properties": {"when": VALUES, "set": VALUES}}},
            "watch": {"type": "array", "items": {"type": "string"}, "description": "Only print events with one of these words."},
            "steps": {"type": "array", "items": step, "minItems": 1}}}
    return {"$schema": "https://json-schema.org/draft/2020-12/schema", "title": "CrashTest Home scenarios",
            "oneOf": [scenario, {"type": "array", "items": scenario}]}
