"""`trigger: mqtt`, with the variables of the real one."""
import json

from homeassistant.core import HassJob, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.template import Template

from . import DOMAIN

try:
    import probatio as vol
except ImportError:
    import voluptuous as vol

TRIGGER_SCHEMA = cv.TRIGGER_BASE_SCHEMA.extend({
    vol.Required("platform"): DOMAIN,
    vol.Required("topic"): vol.Any(cv.template, cv.string),
    vol.Optional("payload"): cv.template,
    vol.Optional("value_template"): cv.template,
    vol.Optional("encoding"): vol.Any(cv.string, None),
    vol.Optional("qos", default=0): vol.Coerce(int),
})


async def async_attach_trigger(hass, config, action, trigger_info):
    variables = trigger_info.get("variables")
    topic = config["topic"]
    if isinstance(topic, Template):
        topic = topic.async_render(variables, limited=True, parse_result=False)
    wanted = config.get("payload")
    if wanted is not None:
        wanted = wanted.async_render(variables, limited=True, parse_result=False)
    value_template = config.get("value_template")
    job = HassJob(action)

    @callback
    def message(topic, payload):
        seen = payload
        if value_template is not None:
            seen = value_template.async_render_with_possible_json_value(payload, "")
        if wanted is not None and seen != wanted:
            return
        data = {**trigger_info["trigger_data"], "platform": "mqtt", "topic": topic, "payload": payload,
                "qos": config["qos"], "description": f"mqtt topic {topic}"}
        try:
            data["payload_json"] = json.loads(payload)
        except ValueError:
            pass
        hass.async_run_hass_job(job, {"trigger": data})

    entry = (topic, message)
    hass.data[DOMAIN].append(entry)
    return lambda: hass.data[DOMAIN].remove(entry)
