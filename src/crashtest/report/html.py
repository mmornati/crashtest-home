"""The interface, with the runs inside: one file that needs no server."""
import base64
import gzip
import json
from bisect import bisect_left
from pathlib import Path

PAGE = Path(__file__).parent.parent / "ui" / "index.html"
SLOT = '<script id="crashtest-data" type="text/plain"></script>'


def slim(run):
    """What moved, and nothing else: a whole home would make a report of many megabytes."""
    boot, events = run["events"][:run["boot"]], run["events"][run["boot"]:]
    moved = {e["entity_id"] for e in events if e["kind"] == "state"}
    checked = {word for s in run["steps"] for c in s["checks"] for word in c["text"].split()}
    before = {}
    for e in boot:
        if e["kind"] == "state" and (e["entity_id"] in moved or e["entity_id"] in checked):
            before[e["entity_id"]] = {"time": e["time"], "kind": "state", "entity_id": e["entity_id"],
                                      "old": None, "new": e["new"]}
    # Home Assistant's own warnings are in the run.json files.
    kept = [e for e in events if e["kind"] != "log" or e["level"] != "warning"]
    numbers = {e["n"]: i + len(before) for i, e in enumerate(kept)}
    new = [{**e, "n": i} for i, e in enumerate(before.values())]
    for e in kept:
        e = {**e, "n": numbers[e["n"]]}
        if "cause" in e:
            e["cause"] = numbers.get(e["cause"])
            if e["cause"] is None:
                del e["cause"]
        new.append(e)
    ordered = sorted(numbers)

    def moved_to(at):
        return len(before) + bisect_left(ordered, at)
    return {**run, "boot": len(before), "events": new,
            "entities": [e for e in run["entities"] if e["entity_id"] in before or e["entity_id"] in moved],
            "steps": [{**s, "events": [moved_to(i) for i in s["events"]]} for s in run["steps"]]}


def render(runs, ha_version, check=None):
    if not PAGE.is_file():
        return None
    page = PAGE.read_text(encoding="utf-8")
    if page.count(SLOT) != 1:
        raise RuntimeError("the interface was built without a place for the report's data")
    data = {"ha_version": ha_version, "runs": [slim(r) for r in runs], "check": check}
    data = json.dumps(data, ensure_ascii=False, default=str)
    # Ten times smaller, and nothing in a name or a message can end the block.
    packed = base64.b64encode(gzip.compress(data.encode(), mtime=0)).decode()
    return page.replace(SLOT, SLOT.replace("></", f">{packed}</"))
