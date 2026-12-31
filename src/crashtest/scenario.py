"""Play YAML scenarios. The result is a plain dict: the content of run.json."""
import re
from datetime import date, datetime

import yaml

from .simulation import Simulation, SimulationError

UNITS = {"s": 1, "min": 60, "m": 60, "h": 3600, "d": 86400}
DURATION = r"(\d+(?:\.\d+)?)\s*(min|[smhd])"
KEYS = {"scenario", "start", "time_zone", "given", "watch", "steps"}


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
    return str(value) if isinstance(value, (date, datetime)) else value


def same(got, want):
    try:
        return float(got) == float(want)
    except (TypeError, ValueError):
        return got == str(want)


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
        elif key != "action" and str(value).lower() not in str(got).lower():
            return False
    return True


def load(path):
    content = yaml.safe_load(path.read_text(encoding="utf-8"))
    scenarios = listed(content)
    for scenario in scenarios:
        if not isinstance(scenario, dict) or not {"scenario", "start", "steps"} <= set(scenario):
            raise ScenarioError(f"{path}: a scenario needs `scenario`, `start` and `steps`")
        if unknown := set(scenario) - KEYS:
            raise ScenarioError(f"{path}: unknown key {sorted(unknown)} in {scenario['scenario']!r}")
        for step in scenario["steps"]:
            if not isinstance(step, dict) or len(step) != 1 or next(iter(step)) not in STEPS:
                raise ScenarioError(f"{path}: unreadable step {step!r} in {scenario['scenario']!r}")
    return scenarios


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
        self.sim.ask(do="set", values={k: plain(v) for k, v in values.items()})

    def lose(self, entities):
        self.sim.ask(do="lose", entities=listed(entities))

    def restore(self, entities):
        self.sim.ask(do="restore", entities=listed(entities))

    def wait(self, duration):
        self.sim.ask(do="wait", seconds=seconds(duration))

    def until(self, clock):
        if not (found := re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", str(clock))):
            raise ScenarioError(f'unreadable time: {clock!r} (try "05:30", with the quotes)')
        self.sim.ask(do="until", hour=int(found[1]), minute=int(found[2]))

    def event(self, event):
        self.sim.ask(do="event", type=event["type"], data=event.get("data"))

    def forget_calls(self, _):
        self.since = len(self.sim.events)

    def expect(self, values):
        got = self.sim.ask(do="get", entities=list(values))
        return [{"text": f"{e} is {plain(want)}", "ok": same(state, plain(want)),
                 "got": "missing" if state is None else state}
                for (e, want), state in zip(values.items(), got, strict=True)]

    def _called(self, want, expected):
        want = {"action": want} if isinstance(want, str) else want
        calls = [e for e in self.sim.events[self.since:] if e["kind"] == "call" and matches(e, want)]
        details = " ".join(f"{k}={v}" for k, v in want.items() if k != "action")
        return [{"text": f"{'called' if expected else 'not called'}: {want['action']} {details}".rstrip(),
                 "ok": bool(calls) == expected, "got": f"{len(calls)} call(s)"}]

    def expect_called(self, want):
        return self._called(want, True)

    def expect_not_called(self, want):
        return self._called(want, False)


STEPS = {"set", "lose", "restore", "wait", "until", "event", "forget_calls",
         "expect", "expect_called", "expect_not_called"}


def play(snapshot, scenario, timeout=120):
    result = {"format": 1, "scenario": scenario["scenario"], "watch": scenario.get("watch"),
              "error": None, "home": None, "boot": 0, "steps": [], "events": []}
    given = {k: plain(v) for k, v in (scenario.get("given") or {}).items()}
    sim = player = None
    try:
        devices = {k: v for k, v in given.items() if not k.startswith("input_")}
        sim = Simulation(snapshot, str(scenario["start"]), devices, scenario.get("time_zone"), timeout)
        result.update(home=sim.summary, boot=sim.boot)
        player = Player(sim, given)
        for step in scenario["steps"]:
            (verb, arg), = step.items()
            player.do(verb, arg)
    except (SimulationError, ScenarioError) as err:
        result["error"] = str(err)
    finally:
        if sim:
            sim.close()
            result["events"] = sim.events
        if player:
            result["steps"] = player.steps
    checks = [c["ok"] for s in result["steps"] for c in s["checks"]]
    result["ok"] = not result["error"] and bool(checks) and all(checks)
    return result
