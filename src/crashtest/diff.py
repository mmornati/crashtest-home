"""What does a change of config change? The same story on both, and only the actions that differ."""
from collections import Counter

from .scenario import listed

QUIET = ("logbook.", "script.", "input_", "timer.", "counter.")  # inner workings, not effects


def actions(run):
    """Every effect: (minute, action, target). Seconds would only tell how fast the config thinks."""
    found = []
    for e in run["events"][run["boot"]:]:
        if e["kind"] != "call" or e["action"].startswith(QUIET):
            continue
        data = e["data"]
        for target in listed(data.get("entity_id") or data.get("title") or data.get("topic") or data.get("message")):
            extra = ", ".join(f"{k}={v}" for k, v in sorted(data.items())
                              if k in ("temperature", "hvac_mode", "preset_mode", "position", "option", "value",
                                       "brightness", "percentage", "payload"))
            shown = str(target or "")[:80] + (f" ({extra[:80]})" if extra else "")
            found.append((e["time"][:16], e["action"], shown))
    return found


def compare(before, after):
    old, new = Counter(actions(before)), Counter(actions(after))
    gone, added = old - new, new - old
    lines = [("-", *a) for a in gone.elements()] + [("+", *a) for a in added.elements()]
    return sorted(lines, key=lambda x: (x[1], x[0], x[2], x[3]))


def markdown(stories, limit=40):
    """stories: [(name, compare(...))]"""
    changed = [(name, lines) for name, lines in stories if lines]
    if not changed:
        return ["**No change in what the home does.**"]
    out = [f"**The home behaves differently in {len(changed)} of {len(stories)} stories.**"]
    for name, lines in changed:
        out += ["", f"<details open><summary>{name.replace('<', '&lt;')}</summary>", "", "```diff"]
        out += [f"{sign} {time[11:]} {action} {target}".replace("```", "'''")
                for sign, time, action, target in lines[:limit]]
        if len(lines) > limit:
            out.append(f"  … and {len(lines) - limit} more")
        out += ["```", "", "</details>"]
    return out
