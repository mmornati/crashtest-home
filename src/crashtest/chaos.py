"""Lose the devices one by one, and see what the home makes of it.

For each device: lose it, wait, give it back, wait again. Three things count.
- errors:    automations, scripts or templates that broke while it was away
- reactions: what the home did because of the loss
- stuck:     what was running before, and is not once the device is back
"""
from concurrent.futures import ThreadPoolExecutor

from .report.terminal import describe
from .scenario import listed, play_steps, prepare, seconds
from .simulation import Simulation, SimulationError

LOGGERS = ("homeassistant.components.automation", "homeassistant.components.script",
           "homeassistant.components.template", "homeassistant.helpers.template", "homeassistant.helpers.service",
           "homeassistant.helpers.script", "homeassistant.components.homeassistant.triggers")
ACTUATORS = ("switch", "light", "cover", "climate", "fan", "valve", "lock", "vacuum", "humidifier", "water_heater",
             "media_player", "lawn_mower", "siren", "input_boolean", "input_select")


def signature(event):
    return event["logger"], event["text"]


def errors(events):
    return {signature(e): e for e in events if e["kind"] == "log" and e["logger"].startswith(LOGGERS)}


def root(events, event):
    while "cause" in event:
        event = events[event["cause"]]
    return event


def actuators(sim):
    return {e["entity_id"]: e["state"] for e in sim.ask(do="everything")
            if e["entity_id"].split(".")[0] in ACTUATORS}


def crash(sim, entity_id, away, after, usual):
    """One device, on a home that is already in the situation we want."""
    before = actuators(sim)
    at = len(sim.events)
    sim.ask(do="lose", entities=[entity_id])
    sim.ask(do="wait", seconds=away)
    lost = len(sim.events)
    sim.ask(do="restore", entities=[entity_id])
    sim.ask(do="wait", seconds=after)
    now = actuators(sim)
    during = sim.events[at:]
    broken = [e["text"] for s, e in errors(during).items() if s not in usual]
    reactions = [describe(e) for e in sim.events[at:lost]
                 if e["kind"] == "call" and root(sim.events, e).get("entity_id") == entity_id
                 and e["action"].split(".")[0] not in ("script", "logbook")]
    # Only what the loss itself touched: the rest of the home lives its life.
    touched = {i for e in during if e["kind"] in ("call", "state") and root(sim.events, e).get("entity_id") == entity_id
               for i in ([e["entity_id"]] if e["kind"] == "state" else listed(e["data"].get("entity_id")))}
    stuck = [{"entity_id": i, "before": s, "after": now.get(i)} for i, s in before.items()
             if i != entity_id and i in touched and now.get(i) != s]
    return {"entity_id": entity_id, "errors": broken, "reactions": list(dict.fromkeys(reactions)), "stuck": stuck}


def sweep(snapshot, start, time_zone=None, away="2min", after="1min", only=None, progress=None):
    """Every device of the home, in one long simulated day."""
    found = []
    with Simulation(snapshot, start, time_zone=time_zone) as sim:
        devices = [e["entity_id"] for e in sim.ask(do="everything") if e["kind"] == "device"]
        devices = [d for d in devices if not only or any(word in d for word in only)]
        unknown = sum(e["state"] == "unknown" for e in sim.ask(do="everything") if e["entity_id"] in devices)
        # What goes wrong anyway: the same hours, with everything in its place.
        with Simulation(snapshot, start, time_zone=time_zone) as control:
            control.ask(do="wait", seconds=3600 + len(devices) * (seconds(away) + seconds(after)))
            usual = set(errors(control.events))
        sim.ask(do="wait", seconds=3600)
        for entity_id in devices:
            result = crash(sim, entity_id, seconds(away), seconds(after), usual)
            found.append(result)
            if progress:
                progress(result)
    return found, unknown


def situation(snapshot, scenario, away="5min", after="30min", jobs=4):
    """Each device of a scenario, lost once the scenario has been played."""
    given, _ = prepare(scenario)
    named = [k for k in given if not k.startswith("input_")]
    for step in scenario["steps"]:
        named += [k for k in step.get("set", {}) if not k.startswith("input_")]

    def one(entity_id):
        try:
            with play_steps(snapshot, {**scenario, "steps": [
                    s for s in scenario["steps"] if not next(iter(s)).startswith("expect")]}) as player:
                usual = set(errors(player.sim.events))
                return crash(player.sim, entity_id, seconds(away), seconds(after), usual)
        except SimulationError as err:
            return {"entity_id": entity_id, "errors": [str(err)], "reactions": [], "stuck": []}
    with ThreadPoolExecutor(jobs) as pool:
        return list(pool.map(one, dict.fromkeys(named)))


