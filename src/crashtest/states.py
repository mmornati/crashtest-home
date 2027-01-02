"""states.json: the current state of every entity, read from a running Home Assistant.

One GET on /api/states, nothing else. Without what tells where people are.
"""
import json
import urllib.error
import urllib.request

PRIVATE = ("latitude", "longitude", "gps_accuracy", "entity_picture", "access_token", "user_id", "ip", "mac",
           "ssid", "bssid", "ip_address", "mac_address", "host_name", "hostname", "email",
           "serial_number", "video_url", "stream_source", "address", "location")
# HA works these out by itself, or they only matter to the interface.
USELESS = ("friendly_name", "icon", "supported_features", "attribution", "editable", "restored", "assumed_state",
           "device_class", "state_class", "unit_of_measurement", "options", "hvac_modes", "preset_modes", "min_temp",
           "max_temp", "supported_color_modes", "min_color_temp_kelvin", "max_color_temp_kelvin")


class HomeError(Exception):
    """The running Home Assistant cannot be read."""


def moved(url, to):
    return HomeError(f"{url} sends us to {to}. The token was not sent there: if this is your home, give that address")


class Stay(urllib.request.HTTPRedirectHandler):
    """Never follow: the token would go along, to anyone."""

    def redirect_request(self, *_):
        return None


def get(url, token, path, timeout=30):
    request = urllib.request.Request(url.rstrip("/") + path, headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.build_opener(Stay).open(request, timeout=timeout) as answer:
            return json.load(answer)
    except urllib.error.HTTPError as err:
        if to := err.headers.get("Location"):
            raise moved(url, to) from None
        raise HomeError("Home Assistant refuses this token" if err.code == 401 else f"{url}: {err}") from None
    except (OSError, ValueError) as err:
        raise HomeError(f"cannot talk to {url}: {err}") from None


def read(url, token, timeout=30):
    return clean(get(url, token, "/api/states", timeout))


def clean(states):
    found = {}
    for s in states:
        attributes = {k: v for k, v in s["attributes"].items() if k not in PRIVATE and k not in USELESS}
        found[s["entity_id"]] = {"state": s["state"], **({"attributes": attributes} if attributes else {})}
    return {"format": 1, "states": dict(sorted(found.items()))}
