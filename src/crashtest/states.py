"""states.json: the current state of every entity, read from a running Home Assistant.

One GET on /api/states, nothing else. Without what tells where people are.
"""
import json
import urllib.request

PRIVATE = ("latitude", "longitude", "gps_accuracy", "entity_picture", "access_token", "user_id", "ip", "mac",
           "ssid", "bssid", "ip_address", "mac_address", "host_name", "hostname", "email",
           "serial_number", "video_url", "stream_source", "address", "location")
# HA works these out by itself, or they only matter to the interface.
USELESS = ("friendly_name", "icon", "supported_features", "attribution", "editable", "restored", "assumed_state",
           "device_class", "state_class", "unit_of_measurement", "options", "hvac_modes", "preset_modes", "min_temp",
           "max_temp", "supported_color_modes", "min_color_temp_kelvin", "max_color_temp_kelvin")


def read(url, token, timeout=30):
    request = urllib.request.Request(url.rstrip("/") + "/api/states", headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(request, timeout=timeout) as answer:
        return clean(json.load(answer))


def clean(states):
    found = {}
    for s in states:
        attributes = {k: v for k, v in s["attributes"].items() if k not in PRIVATE and k not in USELESS}
        found[s["entity_id"]] = {"state": s["state"], **({"attributes": attributes} if attributes else {})}
    return {"format": 1, "states": dict(sorted(found.items()))}
