"""Lose the devices one by one, and see what the home makes of it.

For each device: lose it, wait, give it back, wait again. Three things count.
- errors:    automations, scripts or templates that broke while it was away
- reactions: what the home did because of the loss
- stuck:     what was running before, and is not once the device is back
"""
import os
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
    return sim.ask(do="states", domains=ACTUATORS)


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


PART = 20  # devices per simulated home. Fixed: the result must not depend on the computer.


def control(snapshot, start, time_zone=None, hours=24, timeout=300):
    """What goes wrong anyway, with everything in its place."""
    with Simulation(snapshot, start, time_zone=time_zone, timeout=timeout) as sim:
        sim.ask(do="wait", seconds=hours * 3600)
        return sim.events, sim.boot


def sweep(snapshot, start, time_zone=None, away="2min", after="1min", only=None, progress=None, jobs=None,
          devices=None, usual=None, timeout=300):
    """Lose every device of the home (or `devices`), a few per simulated home, all starting at the same time."""
    with Simulation(snapshot, start, time_zone=time_zone, timeout=timeout) as sim:
        there = {e["entity_id"]: e["state"] for e in sim.ask(do="everything") if e["kind"] == "device"}
    devices = [d for d in (there if devices is None else devices)
               if d in there and (not only or any(word in d for word in only))]
    unknown = sum(there[d] == "unknown" for d in devices)
    parts = [devices[i:i + PART] for i in range(0, len(devices), PART)]
    with ThreadPoolExecutor(jobs or max(1, (os.cpu_count() or 2) - 2)) as pool:
        if usual is None:
            hours = 1 + PART * (seconds(away) + seconds(after)) / 3600
            usual = pool.submit(lambda: set(errors(control(snapshot, start, time_zone, hours, timeout)[0])))
        else:
            usual = pool.submit(lambda known=usual: known)

        def one(part):
            found = []
            with Simulation(snapshot, start, time_zone=time_zone, timeout=timeout) as sim:
                sim.ask(do="wait", seconds=3600)
                for entity_id in part:
                    found.append(crash(sim, entity_id, seconds(away), seconds(after), usual.result()))
            return found
        found = []
        for part in pool.map(one, parts):
            found += part
            for result in part if progress else ():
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


