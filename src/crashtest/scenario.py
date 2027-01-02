"""Play YAML scenarios. The result is a plain dict: the content of run.json."""
import json
import re
from contextlib import contextmanager
from datetime import date, datetime

import yaml

from .rewrite import EVENT
from .simulation import Simulation, SimulationError

UNITS = {"s": 1, "min": 60, "m": 60, "h": 3600, "d": 86400}
DURATION = r"(\d+(?:\.\d+)?)\s*(min|[smhd])"
KEYS = {"scenario", "start", "time_zone", "given", "respond", "react", "watch", "steps"}


NOTE = """# Written by `crashtest suggest`: what this home does today, which may be wrong.
# Read it, correct what you expect, then keep it with your scenarios.
"""


class ScenarioError(ValueError):
    pass


def seconds(text):
    parts = re.findall(DURATION, str(text))
    if not parts or re.sub(DURATION + r"|\s", "", str(text)):
        raise ScenarioError(f"unreadable duration: {text!r} (try 30s, 10min, 4h, 1h30min)")
    return sum(float(n) * UNITS[u] for n, u in parts)


def plain(value):
    """YAML reads a bare `on` as true, and dates as objects."""
    if isinstance(value, bool):
        return "on" if value else "off"
    if isinstance(value, dict):  # attributes keep their type, only the state is text
        return {k: plain(v) if k == "state" or isinstance(v, (date, datetime)) else v for k, v in value.items()}
    if isinstance(value, list):
        return [{k: str(v) for k, v in e.items()} for e in value]  # calendar events
    return str(value) if isinstance(value, (date, datetime)) else value


def moments(values):
    """`input_datetime.x: -2h` means two hours ago."""
    found = {}
    for entity_id, value in values.items():
        value = plain(value)
        if entity_id.startswith("input_datetime.") and re.match(r"[+-]", str(value)):
            value = {"from_now": seconds(str(value)[1:]) * (-1 if str(value)[0] == "-" else 1)}
        found[entity_id] = value
    return found


def answers(respond):
    return {action: {k: seconds(v) if k == "after" else v for k, v in (answer or {}).items()}
            for action, answer in (respond or {}).items()}


def same(got, want):
    """`want` is a value, or a text such as "> 3", "2..4" or "not on"."""
    if isinstance(want, str) and got is not None:
        if want.startswith("not "):
            return not same(got, want[4:])
        if found := re.fullmatch(r"(>=|<=|>|<)\s*(-?[\d.]+)", want):
            number = as_number(got)
            limit = float(found[2])
            return number is not None and {">": number > limit, "<": number < limit,
                                           ">=": number >= limit, "<=": number <= limit}[found[1]]
        if found := re.fullmatch(r"(-?\d+(?:\.\d+)?)\.\.(-?\d+(?:\.\d+)?)", want):
            number = as_number(got)
            return number is not None and float(found[1]) <= number <= float(found[2])
    if (number := as_number(got)) is not None and as_number(want) is not None:
        return number == as_number(want)
    return got == str(want)


def as_number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def listed(value):
    return value if isinstance(value, list) else [value]


def matches(call, want):
    if call["action"] != want["action"]:
        return False
    for key, value in want.items():
        got = call["data"].get(key)
        if key == "entity_id":
            if value not in listed(got):
                return False
        elif key not in ("action", "times") and str(value).lower() not in str(got).lower():
            return False
    return True


def load(path):
    try:
        content = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (yaml.YAMLError, UnicodeDecodeError) as err:
        raise ScenarioError(f"{path}: {err}") from None
    return check(content, path)


def is_text(value):
    return isinstance(value, str)


def is_dict(value):
    return isinstance(value, dict)


def is_targets(value):
    return is_dict(value) or is_text(value) or isinstance(value, list) and all(map(is_text, value))


def is_call(value):
    return is_text(value) or is_dict(value) and is_text(value.get("action"))


def is_respond(value):
    return is_dict(value) and all(v is None or is_dict(v) for v in value.values())


# What each step needs to be played at all, and how to say it. Durations and times tell it themselves.
SHAPES = {
    **dict.fromkeys(("set", "expect", "expect_template"), (is_dict, "`name: value` pairs")),
    **dict.fromkeys(("lose", "restore", "freeze", "unfreeze"), (is_targets, "an entity, a list, or `network: mqtt`")),
    **dict.fromkeys(("expect_called", "expect_not_called"), (is_call, "an action, or `action:` with its data")),
    "event": (lambda v: is_dict(v) and is_text(v.get("type")) and (v.get("data") is None or is_dict(v["data"])),
              "`type:`, and `data:` with pairs if any"),
    "mqtt": (lambda v: is_dict(v) and is_text(v.get("topic")), "`topic:` and `payload:`"),
    "device": (is_dict, "`name: value` pairs"),
    "respond": (is_respond, "`action: {answer}` pairs"),
}


def unreadable(scenario):
    """The first thing that cannot be played, or None."""
    if not isinstance(scenario["steps"], list):
        return "`steps` must be a list"
    for step in scenario["steps"]:
        if not is_dict(step) or len(step) != 1 or next(iter(step)) not in STEPS:
            return f"unreadable step {step!r}"
        (verb, arg), = step.items()
        fits, needs = SHAPES.get(verb, (None, None))
        if fits and not fits(arg):
            return f"unreadable step {step!r}: `{verb}` needs {needs}"
    if not is_dict(scenario.get("given") or {}):
        return "`given` needs `name: value` pairs"
    if not is_respond(scenario.get("respond") or {}):
        return "`respond` needs `action: {answer}` pairs"
    react = scenario.get("react") or []
    if not isinstance(react, list) or not all(is_dict(r) and is_dict(r.get("when")) and is_dict(r.get("set"))
                                              for r in react):
        return "`react` needs a list of `when:` and `set:`"
    return None


def check(content, path):
    scenarios = listed(content)
    for scenario in scenarios:
        if not isinstance(scenario, dict) or not {"scenario", "start", "steps"} <= set(scenario):
            raise ScenarioError(f"{path}: a scenario needs `scenario`, `start` and `steps`")
        if unknown := set(scenario) - KEYS:
            raise ScenarioError(f"{path}: unknown key {sorted(unknown)} in {scenario['scenario']!r}")
        if why := unreadable(scenario):
            raise ScenarioError(f"{path}: {why} in {scenario['scenario']!r}")
    return scenarios


class Dumper(yaml.SafeDumper):
    def increase_indent(self, flow=False, indentless=False):
        return super().increase_indent(flow, False)


def write_new(folder, scenario, note=""):
    """One new file per scenario; never over an existing one."""
    stem = re.sub(r"\W+", "-", scenario["scenario"].lower()).strip("-")[:60] or "scenario"
    folder.mkdir(parents=True, exist_ok=True)
    text = note + yaml.dump(scenario, Dumper=Dumper, allow_unicode=True, sort_keys=False, width=110)
    for number in range(1, 1000):
        path = folder / f"{stem}{'' if number == 1 else f'-{number}'}.yaml"
        try:
            with path.open("x", encoding="utf-8") as f:
                f.write(text)
        except FileExistsError:
            continue
        return path, text
    raise FileExistsError("too many scenarios with this name")


class Player:
    def __init__(self, simulation, given):
        self.sim, self.steps, self.since = simulation, [], simulation.boot
        if helpers := {k: v for k, v in given.items() if k.startswith("input_")}:
            self.set(helpers)

    def do(self, verb, arg):
        at, began = len(self.sim.events), self.sim.time
        checks = getattr(self, verb)(arg) or []
        self.steps.append({"step": verb, "arg": arg, "began": began, "time": self.sim.time,
                           "events": [at, len(self.sim.events)], "checks": checks})

    def set(self, values):
        self.sim.ask(do="set", values=moments(values))

    def targets(self, what):
        """An entity, a list of them, or `{network: mqtt}`."""
        if isinstance(what, dict):
            if set(what) != {"network"}:
                raise ScenarioError(f"unreadable: {what!r} (try an entity, a list, or network: mqtt)")
            return self.sim.ask(do="network", name=what["network"])
        return listed(what)

    def lose(self, what):
        self.sim.ask(do="lose", entities=self.targets(what))

    def restore(self, what):
        self.sim.ask(do="restore", entities=self.targets(what))

    def freeze(self, what):
        self.sim.ask(do="freeze", entities=self.targets(what))

    def unfreeze(self, what):
        self.sim.ask(do="unfreeze", entities=self.targets(what))

    def wait(self, duration):
        self.sim.ask(do="wait", seconds=seconds(duration))

    def until(self, clock):
        if not (found := re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", str(clock))):
            raise ScenarioError(f'unreadable time: {clock!r} (try "05:30", with the quotes)')
        self.sim.ask(do="until", hour=int(found[1]), minute=int(found[2]))

    def event(self, event):
        self.sim.ask(do="event", type=event["type"], data=event.get("data"))

    def mqtt(self, message):
        payload = message.get("payload", "")
        self.sim.ask(do="mqtt", topic=message["topic"],
                     payload=payload if isinstance(payload, str) else json.dumps(payload))

    def device(self, trigger):
        """A device trigger with no entity behind: a button pressed twice."""
        self.sim.ask(do="event", type=EVENT, data=trigger)

    def respond(self, respond):
        self.sim.ask(do="respond", answers=answers(respond))

    def forget_calls(self, _):
        self.since = len(self.sim.events)

    def expect(self, values):
        got = self.sim.ask(do="get", entities=list(values))
        return [{"text": f"{e} is {plain(want)}", "ok": same(state, plain(want)),
                 "got": "missing" if state is None else state}
                for (e, want), state in zip(values.items(), got, strict=True)]

    def expect_template(self, values):
        got = self.sim.ask(do="render", templates=list(values))
        return [{"text": f"{t} is {plain(want)}", "ok": same(result, plain(want)), "got": result}
                for (t, want), result in zip(values.items(), got, strict=True)]

    def _called(self, want, expected):
        want = {"action": want} if isinstance(want, str) else want
        calls = [e for e in self.sim.events[self.since:] if e["kind"] == "call" and matches(e, want)]
        details = " ".join(f"{k}={v}" for k, v in want.items() if k not in ("action", "times"))
        if expected and "times" in want:
            return [{"text": f"called {want['times']} time(s): {want['action']} {details}".rstrip(),
                     "ok": len(calls) == want["times"], "got": f"{len(calls)} call(s)"}]
        return [{"text": f"{'called' if expected else 'not called'}: {want['action']} {details}".rstrip(),
                 "ok": bool(calls) == expected, "got": f"{len(calls)} call(s)"}]

    def expect_called(self, want):
        return self._called(want, True)

    def expect_not_called(self, want):
        return self._called(want, False)


STEPS = {"set", "lose", "restore", "freeze", "unfreeze", "wait", "until", "event", "mqtt", "device", "respond",
         "forget_calls", "expect", "expect_template", "expect_called", "expect_not_called"}


def prepare(scenario):
    """What the engine needs to start: (all given values, the options of the simulation)."""
    given = {k: plain(v) for k, v in (scenario.get("given") or {}).items()}
    react = [{part: {k: plain(v) for k, v in rule[part].items()} for part in ("when", "set")}
             for rule in scenario.get("react") or []]
    return given, {"start": str(scenario["start"]), "time_zone": scenario.get("time_zone"), "react": react,
                   "given": {k: v for k, v in given.items() if not k.startswith("input_")},
                   "respond": answers(scenario.get("respond"))}


@contextmanager
def play_steps(snapshot, scenario, timeout=120):
    """A home left as the scenario leaves it."""
    given, options = prepare(scenario)
    with Simulation(snapshot, timeout=timeout, **options) as sim:
        player = Player(sim, given)
        for step in scenario["steps"]:
            (verb, arg), = step.items()
            player.do(verb, arg)
        yield player


def unplayed(name, error=None, watch=None):
    """A run before anything happened: all there is of a file that cannot be read."""
    return {"format": 1, "scenario": name, "watch": watch, "error": error, "home": None, "boot": 0, "steps": [],
            "events": [], "entities": [], "ok": False}


def play(snapshot, scenario, timeout=120):
    result = unplayed(scenario["scenario"], watch=scenario.get("watch"))
    sim = player = None
    try:
        given, options = prepare(scenario)
        sim = Simulation(snapshot, timeout=timeout, **options)
        result.update(home=sim.summary, boot=sim.boot, entities=[
            {k: e[k] for k in ("entity_id", "name", "kind", "area", "platform")} for e in sim.ask(do="everything")])
        player = Player(sim, given)
        for step in scenario["steps"]:
            (verb, arg), = step.items()
            player.do(verb, arg)
    except (SimulationError, ScenarioError) as err:
        result["error"] = str(err)
    except (KeyError, TypeError, ValueError, AttributeError) as err:  # one bad scenario must not cost us the others
        result["error"] = f"unreadable scenario: {type(err).__name__}: {err}"
    finally:
        if sim:
            sim.close()
            result["events"] = sim.events
        if player:
            result["steps"] = player.steps
    checks = [c["ok"] for s in result["steps"] for c in s["checks"]]
    result["ok"] = not result["error"] and bool(checks) and all(checks)
    return result
