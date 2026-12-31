"""A run, as text."""
import json

from ..scenario import plain


def when(time):
    day, clock = time[:19].split("T")
    return f"{day[8:]}/{day[5:7]} {clock}"


def describe(event):
    if event["kind"] == "call":
        data = event["data"]
        target = next((data[k] for k in ("entity_id", "area_id", "title", "message", "topic") if data.get(k)), "")
        target = ", ".join(target) if isinstance(target, list) else str(target)
        return f"-> {event['action']} {target[:90]}".rstrip()
    if event["kind"] == "automation":
        return f"## {event['name']} ({event['trigger']})"
    if event["kind"] == "log":
        return f"!! {event['level']} {event['logger']}: {event['text'][:300]}"
    return f"{event['entity_id']}: {event['old']} -> {event['new']}"


def watched(event, watch):
    return not watch or any(word in json.dumps(event, ensure_ascii=False) for word in watch)


def render(run, seconds, verbose=False):
    # An automation that ran without doing anything is noise, unless asked for.
    useful = {e.get("cause") for e in run["events"] if e["kind"] == "call" and watched(e, run["watch"])}

    def shown(event):
        if event["kind"] == "automation" and event["n"] in useful:
            return True
        return (verbose or event["kind"] == "call") and watched(event, run["watch"])

    lines = [f"\n{'PASS' if run['ok'] else 'FAIL'}  {run['scenario']}  ({seconds:.1f}s)"]
    for event in run["events"][:run["boot"]]:
        if event["kind"] == "log" and event["logger"] == "homeassistant.components.automation":
            lines.append(f"   warning: {event['text'][:200]}")
    for step in run["steps"]:
        if not step["checks"]:
            lines.append(f"   {when(step["began"])}  {step['step']} {brief(step['arg'])}")
        for event in run["events"][slice(*step["events"])]:
            if shown(event):
                lines.append(f"   {when(event["time"])}     {describe(event)}")
        for check in step["checks"]:
            lines.append(f"   {when(step["time"])}  {'PASS' if check['ok'] else 'FAIL'}  {check['text']}"
                         + ("" if check["ok"] else f"  <- {check['got']}"))
    if run["error"]:
        lines.append(f"   ERROR  {run['error']}")
    elif not any(s["checks"] for s in run["steps"]):
        lines.append("   FAIL  nothing is checked: add an `expect`")
    return "\n".join(lines)


def brief(arg):
    if isinstance(arg, dict):
        return ", ".join(f"{k} = {plain(v)}" for k, v in arg.items())
    return ", ".join(map(str, arg)) if isinstance(arg, list) else str(arg)
