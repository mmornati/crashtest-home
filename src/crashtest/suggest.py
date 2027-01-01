"""Write first scenarios for the automations that no scenario makes run.

For each one: do what its trigger waits for, and note what the home does today. That is
a draft: a person has to say whether it is what the home *should* do.
"""
import copy
import os
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

from .export import as_list
from .rewrite import EVENT
from .scenario import Player, ScenarioError, listed, plain, play
from .simulation import Simulation, SimulationError

# Bookkeeping says little: turning a light on does.
INNER = re.compile(r"(script|logbook|input_\w+|timer|counter|homeassistant|scene|system_log)\.")
OTHER = {"on": "off", "off": "on", "open": "closed", "closed": "open", "home": "not_home", "not_home": "home",
         "locked": "unlocked", "unlocked": "locked", "unavailable": None}
SETTABLE = ("input_boolean", "input_number", "input_select", "input_text", "binary_sensor", "sensor", "switch", "light",
            "person", "device_tracker", "cover", "climate", "lock", "media_player", "number", "select", "vacuum", "fan",
            "alarm_control_panel", "weather", "lawn_mower", "valve", "humidifier", "update")


def first(value):
    found = as_list(value)
    return found[0] if found else None


def length(value):
    """`for:` in seconds, or None when a template decides."""
    if value is None:
        return 0
    if isinstance(value, dict):
        sizes = {"days": 86400, "hours": 3600, "minutes": 60, "seconds": 1}
        try:
            return int(sum(sizes[k] * float(v) for k, v in value.items()))
        except (KeyError, ValueError):
            return None
    if found := re.fullmatch(r"(\d+):(\d+)(?::(\d+))?", str(value)):
        return int(found[1]) * 3600 + int(found[2]) * 60 + int(found[3] or 0)
    return int(value) if str(value).isdigit() else None


def steps_for(trigger):
    """What makes this trigger fire, or None when we cannot tell."""
    kind = trigger.get("trigger") or trigger.get("platform")
    entity = first(trigger.get("entity_id"))
    if kind == "mqtt" and not re.search(r"[#+{]", str(trigger.get("topic", "{"))) and "value_template" not in trigger:
        return [{"mqtt": {"topic": trigger["topic"], "payload": str(trigger.get("payload", "on"))}}, {"wait": "1min"}]
    if kind == "event" and isinstance(event := first(trigger.get("event_type")), str):
        data = trigger.get("event_data") or {}
        if "{" in event or "{{" in str(data):
            return None
        return [{"device": data} if event == EVENT else {"event": {"type": event, "data": data}}, {"wait": "1min"}]
    if kind not in ("state", "numeric_state") or trigger.get("attribute") or not isinstance(entity, str):
        return None
    if entity.split(".")[0] not in SETTABLE:
        return None
    wait = length(trigger.get("for"))
    if wait is None:
        return None
    if kind == "numeric_state":
        if (after := inside(trigger)) is None:
            return None
        above, below = limits(trigger)
        before = short(above - 1 if above is not None else below + 1)
    else:
        after = plain(first(trigger.get("to")))
        before = plain(first(trigger.get("from")))
        if after is None:
            after = OTHER.get(before, "on") if before in OTHER else None
        if after is None or after == "unknown" or before == "unknown":
            return None
        if before is None:
            before = OTHER.get(after)
    steps = [{"set": {entity: before}}, {"wait": "1min"}] if before not in (None, "unavailable") else []
    steps.append({"lose": entity} if after == "unavailable" else {"set": {entity: after}})
    return [*steps, {"wait": f"{wait + 60}s" if wait % 60 else f"{wait // 60 + 1}min"}]


def moment(trigger):
    """A trigger at 07:30 is tried from 07:29."""
    if (trigger.get("trigger") or trigger.get("platform")) != "time":
        return None
    at = re.fullmatch(r"(\d\d):(\d\d)(?::\d\d)?", str(first(trigger.get("at"))))
    return at and f"{(datetime(2000, 1, 2, int(at[1]), int(at[2])) - timedelta(minutes=1)):%H:%M}:00"


def met(conditions, can_set):
    """What to set so that these conditions hold, as far as it is plain to see."""
    found = {}
    for c in as_list(conditions):
        if not isinstance(c, dict):
            continue
        kind, entity = c.get("condition"), first(c.get("entity_id"))
        if kind == "and":
            found |= met(c.get("conditions"), can_set)
        elif kind == "or":
            found |= met(as_list(c.get("conditions"))[:1], can_set)
        elif entity in can_set and not c.get("attribute"):
            for one in as_list(c["entity_id"]) if kind in ("state", "numeric_state") else ():
                if one not in can_set:
                    continue
                if kind == "state":
                    found[one] = plain(first(c.get("state")))
                elif (value := inside(c)) is not None:
                    found[one] = value
    return {e: v for e, v in found.items() if v not in (None, "unknown", "unavailable")}


def limits(item):
    try:
        return tuple(float(item[k]) if k in item else None for k in ("above", "below"))
    except (TypeError, ValueError):
        return None, None  # the limit is another entity


def short(number):
    return int(number) if number == int(number) else round(number, 3)


def inside(item):
    above, below = limits(item)
    if above is None and below is None:
        return None
    return short((above + below) / 2 if None not in (above, below) else above + 1 if above is not None else below - 1)


def expectations(events, boot, entity_id):
    """What this automation did, as steps."""
    found = {}
    for e in events[boot:]:
        if e["kind"] != "call" or INNER.match(e["action"]):
            continue
        at, mine = e, False
        while "cause" in at and not mine:
            at = events[at["cause"]]
            mine = at["kind"] == "automation" and at["entity_id"] == entity_id
        if mine:
            found.setdefault((e["action"], first(listed(e["data"].get("entity_id") or []))), None)
    return [{"expect_called": {"action": action, "entity_id": target} if target else action}
            for action, target in list(found)[:5]]


def plans(automation, can_set):
    """[(time of day or None, steps)...], at most two: a scenario is for the main reason an automation exists."""
    before = met(automation.get("conditions") or automation.get("condition"), can_set)
    found = []
    for trigger in as_list(automation.get("triggers") or automation.get("trigger")):
        if not isinstance(trigger, dict):
            continue
        clock = moment(trigger)
        steps = [{"wait": "2min"}] if clock else steps_for(trigger)
        if steps:
            named = {e for s in steps for e in s.get("set", {})}
            given = {e: v for e, v in before.items() if e not in named}
            found.append((clock, [{"set": given}, *steps] if given else steps))
    return found[:2]


PART = 15  # automations tried one after the other in one home


def suggest(snapshot, automations, can_set, day=None, time_zone=None, jobs=None, tell=lambda text: None, timeout=300):
    """`automations`: {entity_id: id} of the ones to try. Gives ([scenario...], {name: why not})."""
    day = day or f"{datetime.now():%Y-%m-%d}"
    by_id = {str(a.get("id")): a for a in as_list(snapshot["logic"].get("automation")) if isinstance(a, dict)}
    names = {e: by_id[i].get("alias") or i for e, i in automations.items() if i in by_id}
    tries = {e: plans(by_id[automations[e]], can_set) for e in names}
    skipped = {e: "its triggers cannot be guessed" for e, found in tries.items() if not found}
    for entity_id, found in tries.items():  # what the config computes only moves with its own sources
        computed = sorted({e for _, steps in found for s in steps for e in s.get("set", {}) if e not in can_set})
        if computed:
            tries[entity_id] = [p for p in found if not any(e in computed for s in p[1] for e in s.get("set", {}))]
            if not tries[entity_id]:
                skipped[entity_id] = f"it waits for {computed[0]}, which your config works out: change its sources"
    ideas = {}

    def explore(job):
        """Cheap: many automations in one home. What is found here is played again in a home of its own."""
        clock, part = job
        found = {}
        with Simulation(snapshot, f"{day} {clock}", time_zone=time_zone, timeout=timeout) as sim:
            player = Player(sim, {})
            for entity_id, steps in part:
                at = len(sim.events)
                try:
                    for step in steps:
                        (verb, arg), = step.items()
                        player.do(verb, arg)
                except (SimulationError, ScenarioError) as err:
                    if sim.process.poll() is not None:
                        return found
                    skipped.setdefault(entity_id, str(err).splitlines()[0][:160])
                    continue
                if expectations(sim.events, at, entity_id):
                    found[entity_id] = (clock, steps)
        return found

    def verify(entity_id):
        clock, steps = ideas[entity_id]
        scenario = {"scenario": names[entity_id], "start": f"{day} {clock}",
                    **({"time_zone": time_zone} if time_zone else {}), "steps": copy.deepcopy(steps)}
        run = play(snapshot, scenario, timeout)
        expected = [] if run["error"] else expectations(run["events"], run["boot"], entity_id)
        return {**scenario, "steps": [*steps, *expected]} if expected else None

    with ThreadPoolExecutor(jobs or max(1, (os.cpu_count() or 2) - 2)) as pool:
        for evening in (False, True):  # some things only happen once it is dark
            groups = {}
            for entity_id, found in tries.items():
                if entity_id not in ideas:
                    for clock, steps in found:
                        if not (clock and evening):
                            groups.setdefault(clock or ("23:00:00" if evening else "12:00:00"), []).append(
                                (entity_id, steps))
            parts = [(clock, items[i:i + PART]) for clock, items in sorted(groups.items())
                     for i in range(0, len(items), PART)]
            tell(f"trying {len({e for _, p in parts for e, _ in p})} automations "
                 f"{'in the evening' if evening else 'at noon, or at their own time'}")
            for found in pool.map(explore, parts):
                for entity_id, idea in found.items():
                    ideas.setdefault(entity_id, idea)
        tell(f"playing {len(ideas)} scenarios, each in a fresh home")
        wanted = sorted(ideas)
        done = {e: s for e, s in zip(wanted, pool.map(verify, wanted), strict=True) if s}
    for entity_id in names:
        if entity_id not in done:
            skipped.setdefault(entity_id, "its conditions were not met, or it does nothing visible")
    return list(done.values()), {names[e]: why for e, why in skipped.items() if e not in done}
