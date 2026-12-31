"""Play YAML scenarios on a home."""
import asyncio
import re
from datetime import datetime

import yaml

from .clock import VirtualLoop
from .home import Home

UNITS = {"s": 1, "min": 60, "m": 60, "h": 3600, "d": 86400}


def seconds(text):
    parts = re.findall(r"(\d+(?:\.\d+)?)\s*(min|[smhd])", str(text))
    if not parts or re.sub(r"(\d+(?:\.\d+)?)\s*(min|[smhd])|\s", "", str(text)):
        raise ValueError(f"unreadable duration: {text!r} (try 30s, 10min, 4h, 1h30min)")
    return sum(float(n) * UNITS[u] for n, u in parts)


def onoff(value):
    # YAML reads a bare `on` as true.
    return {True: "on", False: "off"}.get(value, value) if isinstance(value, bool) else value


def same(got, want):
    want = str(onoff(want))
    try:
        return float(got) == float(want)
    except (TypeError, ValueError):
        return got == want


def matches(call, want):
    _, action, data = call
    if isinstance(want, str):
        want = {"action": want}
    if action != want["action"]:
        return False
    for key, value in want.items():
        if key == "action":
            continue
        got = data.get(key)
        if key == "entity_id":
            if value not in (got if isinstance(got, list) else [got]):
                return False
        elif str(value).lower() not in str(got).lower():
            return False
    return True


async def play(snapshot, scenario, loop):
    result = {"name": scenario["scenario"], "checks": [], "timeline": []}
    start = scenario["start"]
    start = start if isinstance(start, datetime) else datetime.fromisoformat(str(start))
    home = Home(snapshot, start, loop, scenario.get("time_zone"))

    def note(text):
        result["timeline"].append((home.clock.now, text))

    def check(text, ok, detail=""):
        result["checks"].append(ok)
        note(f"{'PASS' if ok else 'FAIL'}  {text}{'' if ok else f'  -> {detail}'}")

    try:
        await home.start({k: onoff(v) for k, v in (scenario.get("given") or {}).items()
                          if not k.startswith("input_")})
        for entity_id, value in (scenario.get("given") or {}).items():
            if entity_id.startswith("input_"):
                await home.set(entity_id, onoff(value))
        home.calls.clear()
        result["home"] = home_summary(home)
        seen = 0
        for step in scenario["steps"]:
            (verb, arg), = step.items()
            if verb == "set":
                for entity_id, value in arg.items():
                    note(f"set   {entity_id} = {onoff(value)}")
                    await home.set(entity_id, onoff(value))
            elif verb in ("lose", "restore"):
                for entity_id in arg if isinstance(arg, list) else [arg]:
                    note(f"{verb:5} {entity_id}")
                    await getattr(home, verb)(entity_id)
            elif verb == "wait":
                await home.clock.advance(seconds(arg))
            elif verb == "until":
                now = home.clock.now
                hour, minute = map(int, re.fullmatch(r"(\d\d?):(\d\d)", str(arg)).groups())
                target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
                delta = (target.timestamp() - now.timestamp()) % 86400
                await home.clock.advance(delta + 1)
            elif verb == "event":
                note(f"event {arg['type']}")
                home.hass.bus.async_fire(arg["type"], arg.get("data") or {})
                await home.clock.settle()
            elif verb == "forget_calls":
                home.calls.clear()
                seen = 0
            elif verb in ("expect", "expect_called", "expect_not_called"):
                pass
            else:
                raise ValueError(f"unknown step: {verb}")
            for when, action, data in home.calls[seen:]:
                target = data.get("entity_id") or data.get("title") or data.get("message") or ""
                watch = scenario.get("watch")
                if watch and not any(w in f"{action} {data}" for w in watch):
                    continue
                result["timeline"].append((when, f"  ->  {action} {str(target)[:90]}"))
            seen = len(home.calls)
            if verb == "expect":
                for entity_id, want in arg.items():
                    state = home.hass.states.get(entity_id)
                    got = state.state if state else "missing"
                    check(f"{entity_id} is {onoff(want)}", same(got, want), f"it is {got}")
            elif verb in ("expect_called", "expect_not_called"):
                called = any(matches(c, arg) for c in home.calls)
                wanted = verb == "expect_called"
                check(f"{'called' if wanted else 'not called'}: {arg}", called == wanted,
                      "never called" if wanted else "it was called")
        result["log"] = home.log.records
    finally:
        await home.stop()
    return result


def home_summary(home):
    states = home.hass.states
    automations = states.async_all("automation")
    return {"automations": sum(s.state != "unavailable" for s in automations),
            "invalid": [s.entity_id for s in automations if s.state == "unavailable"],
            "scripts": len(states.async_all("script")),
            "dummies": len(home.dummies) + len(home.plain), "failed": home.failed}


def run(snapshot, path):
    content = yaml.safe_load(path.read_text(encoding="utf-8"))
    for scenario in content if isinstance(content, list) else [content]:
        loop = VirtualLoop()
        asyncio.set_event_loop(loop)
        try:
            yield loop.run_until_complete(play(snapshot, scenario, loop))
        finally:
            for task in asyncio.all_tasks(loop):
                task.cancel()
            loop.run_until_complete(asyncio.sleep(0))
            loop.close()
