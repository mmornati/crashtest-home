"""day.json: what really happened in a home, to play it again on another version of the config.

Two GETs on the history API of a running Home Assistant.
"""
import json
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

from .scenario import SimulationError
from .simulation import Simulation
from .states import clean


def read(url, token, start: datetime, hours=24, timeout=300):
    base, headers = url.rstrip("/"), {"Authorization": f"Bearer {token}"}

    def get(path):
        with urllib.request.urlopen(urllib.request.Request(base + path, headers=headers), timeout=timeout) as answer:
            return json.load(answer)
    ids = sorted(s["entity_id"] for s in get("/api/states"))
    end = start + timedelta(hours=hours)
    given, changes = {}, []
    for at in range(0, len(ids), 100):  # an address can only be so long
        query = urllib.parse.urlencode({"end_time": end.isoformat(), "filter_entity_id": ",".join(ids[at:at + 100])})
        for series in get(f"/api/history/period/{urllib.parse.quote(start.isoformat())}?{query}"):
            entity_id = series[0]["entity_id"]
            for i, change in enumerate(series):
                value = clean([{**change, "entity_id": entity_id}])["states"][entity_id]
                if i == 0:
                    given[entity_id] = value
                else:
                    changes.append([change["last_updated"], entity_id, value])
    changes.sort(key=lambda c: datetime.fromisoformat(c[0]))
    return {"format": 1, "start": start.isoformat(), "end": end.isoformat(), "given": given, "changes": changes}


def play(snapshot, day, time_zone=None, timeout=900):
    """The events of that day on this config. Only devices are replayed: the config must work out the rest."""
    zone = time_zone or snapshot.get("time_zone") or "UTC"
    snapshot = {**snapshot, "dummies": {e: {**spec, **day["given"].get(e, {})}
                                        for e, spec in snapshot["dummies"].items()}}
    from zoneinfo import ZoneInfo
    start = datetime.fromisoformat(day["start"]).astimezone(ZoneInfo(zone)).replace(tzinfo=None)
    try:
        with Simulation(snapshot, str(start), time_zone=zone, timeout=timeout) as sim:
            helpers = {e: v["state"] for e, v in day["given"].items() if e.startswith("input_")}
            sim.ask(do="replay", helpers=helpers, changes=day["changes"], end=day["end"])
            return {"error": None, "boot": sim.boot, "events": sim.events}
    except SimulationError as err:
        return {"error": str(err), "boot": 0, "events": []}
