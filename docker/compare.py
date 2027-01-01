"""Do two directories of run.json tell the same story? HA's own log lines are ignored."""
import json
import sys
from collections import Counter
from pathlib import Path


def story(path):
    run = json.loads(path.read_text(encoding="utf-8"))
    events = [{k: v for k, v in e.items() if k not in ("n", "cause")} for e in run["events"] if e["kind"] != "log"]
    checks = [(c["text"], c["ok"], c["got"]) for s in run["steps"] for c in s["checks"]]
    return {"error": run["error"], "home": run["home"], "checks": checks, "events": events}


def bag(events):
    return Counter(json.dumps(e, sort_keys=True) for e in events)


a, b = map(Path, sys.argv[1:3])
names = sorted({p.name for p in [*a.glob("*.run.json"), *b.glob("*.run.json")]})
bad = 0
for name in names:
    if not ((a / name).is_file() and (b / name).is_file()):
        print(f"DIFFERENT  {name}: only on one side")
        bad += 1
        continue
    one, two = story(a / name), story(b / name)
    if one == two:
        print(f"SAME       {name}")
        continue
    bad += 1
    left, right = bag(one["events"]), bag(two["events"])
    # Events carry their time: the same ones in another order can only have
    # swapped places within one instant.
    swapped = left == right and all(one[k] == two[k] for k in ("error", "home", "checks"))
    print(f"{'ORDER' if swapped else 'DIFFERENT':<9}  {name}")
    for key in ("error", "home", "checks"):
        if one[key] != two[key]:
            print(f"  {key}: {one[key]}\n  {' ' * len(key)}  {two[key]}")
    for side, events in (("first", left - right), ("second", right - left)):
        if events:
            print(f"  {events.total()} events only in the {side}, such as:\n    {next(iter(events))}")
    if swapped:
        moved = [(x, y) for x, y in zip(one["events"], two["events"], strict=True) if x != y]
        print(f"  same events, {len(moved)} in another place within the same instant, first:")
        print(f"    {moved[0][0]}\n    {moved[0][1]}")
print(f"{len(names) - bad}/{len(names)} identical")
sys.exit(bool(bad) or not names)
