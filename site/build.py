"""Everything on the site that comes from the engine: nothing there is made up.

    .venv/bin/python site/build.py

Plays site/runs/tests.yaml on Maple House, and writes what happened in assets/runs.js.
Also writes the two reports that the page links to.
"""
import json
import sys
from datetime import datetime
from pathlib import Path

from crashtest.cli import main
from crashtest.export import export
from crashtest.scenario import load, play

SITE = Path(__file__).parent
HOUSE = SITE.parent / "examples" / "maple-house"
SHOWN = ("state", "automation", "call")


def words(event, names):
    if event["kind"] == "automation":
        return event["name"]
    if event["kind"] == "call":
        data = event["data"]
        if event["action"].startswith("notify."):
            return f"Message: {data['title']}. {data['message']}"
        verb = event["action"].split(".")[1].replace("_", " ").capitalize()
        ids = data.get("entity_id", [])
        return f"{verb}: {', '.join(names.get(i, i) for i in ([ids] if isinstance(ids, str) else ids))}"
    name = names.get(event["entity_id"], event["entity_id"])
    if event["new"] == "unavailable":
        return f"{name} is lost"
    return f"{name} is back" if event["old"] == "unavailable" else f"{name}: {event['new']}"


def said(check):
    """What was expected, for people."""
    if check.startswith("called: notify"):
        return f"a message about the {check.split('title=')[1].lower()}"
    return check


def condensed(home, scenario):
    run = play(home, scenario)
    if run["error"]:
        sys.exit(f"{scenario['scenario']}: {run['error']}")
    names = {e: s.get("name", e) for e, s in home["dummies"].items()}
    names |= {"binary_sensor.solar_surplus": "Solar surplus", "sensor.house_consumption": "House consumption"}
    start = datetime.fromisoformat(run["steps"][0]["began"])

    def at(time):
        return round((datetime.fromisoformat(time) - start).total_seconds())
    before, events = {}, []
    for e in run["events"]:
        if e["n"] < run["boot"]:
            if e["kind"] == "state" and e["entity_id"] in home["dummies"]:
                before[e["entity_id"]] = e["new"]
        elif e["kind"] in SHOWN and not e.get("entity_id", "").startswith("sun.") and (
                e["kind"] != "state" or e["entity_id"] in names):
            new = {k: e[k] for k in ("n", "kind", "cause", "new", "trigger") if k in e}
            ids = e["data"].get("entity_id", []) if e["kind"] == "call" else e.get("entity_id")
            ids = [ids] if isinstance(ids, str) else ids
            events.append({**new, "at": at(e["time"]), "text": words(e, names), "ids": ids})
    checks = [{"at": at(s["time"]), "ok": c["ok"], "got": c["got"], "text": said(c["text"])}
              for s in run["steps"] for c in s["checks"]]
    return {"title": scenario["scenario"], "start": run["steps"][0]["began"][:19], "end": at(run["steps"][-1]["time"]),
            "before": before, "events": events, "checks": checks}


if __name__ == "__main__":
    house = export(HOUSE)
    tests = [condensed(house, s) for s in load(SITE / "runs" / "tests.yaml")]
    (SITE / "assets" / "runs.js").write_text(
        "/* Written by site/build.py: what the engine recorded. */\nwindow.RUNS = "
        + json.dumps(tests, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")
    scenarios = str(HOUSE / "crashtest" / "scenarios")
    main(["run", str(HOUSE), scenarios, "--report", str(SITE / "demo")])
    main(["check", str(HOUSE), "--start", "2026-06-15 12:00:00", "--report", str(SITE / "check")])
    for folder in ("demo", "check"):
        (SITE / folder / "report.html").replace(SITE / folder / "index.html")
