"""An MQTT broker made of a list. What the config publishes reaches its own triggers."""
from homeassistant.core import callback

DOMAIN = "mqtt"


def topic_matches(pattern, topic):
    wanted, given = pattern.split("/"), topic.split("/")
    for i, part in enumerate(wanted):
        if part == "#":
            return True
        if i >= len(given) or part not in ("+", given[i]):
            return False
    return len(wanted) == len(given)


@callback
def deliver(hass, topic, payload):
    for pattern, listener in list(hass.data[DOMAIN]):
        if topic_matches(pattern, topic):
            listener(topic, payload)


async def async_setup(hass, config):
    hass.data[DOMAIN] = []

    @callback
    def publish(call):
        deliver(hass, call.data["topic"], str(call.data.get("payload", "")))

    hass.services.async_register(DOMAIN, "publish", publish)
    return True
