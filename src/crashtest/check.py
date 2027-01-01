"""Everything that can be said of a home without writing a single scenario.

    broken  refused by Home Assistant, or pointing at something that does not exist
    risk    works today, and breaks or stays stuck the day a device is lost
"""
import os
import re
from concurrent.futures import ThreadPoolExecutor

from .assume import fill
from .chaos import control, errors, situation, sweep
from .scenario import play
from .simulation import Simulation

LEVELS = ("broken", "risk")


def finding(level, kind, subject, text, where=()):
    return {"level": level, "kind": kind, "subject": subject, "text": text, "where": list(where)}


def once(items):
    """Home Assistant often tells the same error twice: from the action, then from the automation
    around it. And once more when a device comes back with no value."""
    told = {}
    for item in items:
        text = item if isinstance(item, str) else item["text"]
        text = text[text.find("Error rendering"):] if "Error rendering" in text else text
        told.setdefault(re.sub("'(unknown|unavailable)'", "'?'", text), item)
    return list(told.values())


def refused(sim, entities):
    """Automations and scripts that Home Assistant did not accept, with its own words."""
    said = [e["text"] for e in sim.events[:sim.boot] if e["kind"] == "log" and e["level"] in ("error", "critical")
            and e["logger"].startswith("homeassistant")]
    names = {e["entity_id"]: e["name"] for e in entities}
    found = []
    for entity_id in sim.summary["invalid"]:
        why = [t for t in said if names[entity_id] in t or entity_id in t]
        said = [t for t in said if t not in why]
        found.append(finding("broken", "refused", names[entity_id], why[0] if why else "refused, without a reason",
                             [entity_id]))
    return found + [finding("broken", "refused", "configuration", text) for text in dict.fromkeys(said)]


def check(snapshot, start, time_zone=None, scenarios=(), jobs=None, tell=lambda text: None, timeout=300,
          deep=False):
    """A plain dict: the content of check.json. `deep`: also lose the devices in the middle of each scenario."""
    jobs = jobs or max(1, (os.cpu_count() or 2) - 2)
    used = snapshot.get("used") or {e: [] for e in snapshot["dummies"]}  # an export made by an older version
    wanted = snapshot["actions"] if isinstance(snapshot["actions"], dict) else dict.fromkeys(snapshot["actions"], ())
    as_written, (snapshot, assumed) = snapshot, fill(snapshot, start)
    tell("starting the home")
    with Simulation(snapshot, start, time_zone=time_zone, timeout=timeout) as sim:
        entities = sim.ask(do="everything")
        actions = sim.ask(do="unknown_actions", actions=list(wanted))
        findings = refused(sim, entities)
        home = sim.summary
    kinds = {e["entity_id"]: e for e in entities}
    findings += [finding("broken", "action", a, "this action does not exist", wanted[a]) for a in actions]
    # What the config computes only exists once it runs: the export could not know.
    findings += [finding("broken", "missing", e, "no such entity, or it is disabled", used[e])
                 for e in snapshot.get("missing", ()) if kinds.get(e, {"kind": "device"})["kind"] == "device"]

    gone = {f["subject"] for f in findings if f["kind"] == "missing"}
    devices = [e for e in used if kinds.get(e, {}).get("kind") == "device" and e not in gone]
    with ThreadPoolExecutor(jobs) as pool:
        # A day cannot be split, so it starts first, and everything else goes on beside it.
        quiet = pool.submit(control, snapshot, start, time_zone, 24, timeout)
        plays = [pool.submit(play, as_written, s, timeout) for s in scenarios]
        if plays:
            tell(f"playing {len(plays)} scenarios")
        runs = [p.result() for p in plays]
        tell(f"losing {len(devices)} devices, one at a time")
        losses, unknown = sweep(snapshot, start, time_zone, devices=devices, usual=set(), jobs=max(1, jobs - 1),
                                timeout=timeout)
        tell("finishing a whole day with every device in its place")
        events, boot = quiet.result()
    usual = {e["text"] for e in errors(events).values()}
    for event in once(errors(events[boot:]).values()):
        findings.append(finding("risk", "error", event["logger"].split(".")[-1], event["text"]))
    for loss in losses:  # what fails anyway is nobody's fault
        loss["errors"] = [t for t in loss["errors"] if t not in usual]
    for run in runs:
        if not run["ok"]:
            wrong = [f"{c['text']}, got {c['got']}" for s in run["steps"] for c in s["checks"] if not c["ok"]]
            findings.append(finding("broken", "scenario", run["scenario"],
                                    run["error"] or "; ".join(wrong) or "nothing is checked"))
    if deep:
        for number, scenario in enumerate(scenarios, 1):
            tell(f"losing each device of scenario {number} of {len(scenarios)}")
            for loss in situation(as_written, scenario, jobs=jobs):
                losses.append({**loss, "situation": scenario["scenario"]})
    together = {}
    for loss in losses:
        for text in once(loss["errors"]):  # one template can break for ten devices: one thing to fix
            together.setdefault(text, []).append(loss["entity_id"])
        for s in loss["stuck"]:
            findings.append(finding(
                "risk", "stuck", s["entity_id"],
                f"was {s['before']}, stays {s['after']} after {loss['entity_id']} was lost and came back",
                [f"scenario: {loss['situation']}"] if "situation" in loss else used.get(loss["entity_id"], ())))
    for text, ids in together.items():
        findings.append(finding("risk", "breaks", ", ".join(ids[:3]) + (f" and {len(ids) - 3} more" if ids[3:] else ""),
                                text, dict.fromkeys(w for i in ids for w in used.get(i, ()))))

    automations = {e["entity_id"]: e["name"] for e in entities if e["kind"] == "automation"}
    ran = {e["entity_id"] for r in runs for e in r["events"][r["boot"]:] if e["kind"] == "automation"}
    never = sorted(n for e, n in automations.items() if e not in ran and e not in home["invalid"])
    findings.sort(key=lambda f: LEVELS.index(f["level"]))
    return {"format": 1, "home": {**home, "devices": len(devices), "unknown": unknown, "assumed": assumed,
                     "all_devices": home["dummies"]},
            "knows_devices": any(d.get("platform") for d in snapshot["dummies"].values()),
            "warnings": snapshot["warnings"], "findings": findings,
            "losses": [x for x in losses if x["reactions"] or x["errors"] or x["stuck"]],
            "scenarios": {"total": len(runs), "passed": sum(r["ok"] for r in runs)},
            "coverage": {"automations": len(automations), "played": len(ran & set(automations)), "never": never}}
