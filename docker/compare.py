"""Do two directories of run.json tell the same story? HA's own log lines are ignored."""
import json
import sys
from pathlib import Path


def story(path):
    run = json.loads(path.read_text(encoding="utf-8"))
    events = [{k: v for k, v in e.items() if k not in ("n", "cause")} for e in run["events"] if e["kind"] != "log"]
    checks = [(c["text"], c["ok"], c["got"]) for s in run["steps"] for c in s["checks"]]
    return {"error": run["error"], "home": run["home"], "checks": checks, "events": events}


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
    print(f"DIFFERENT  {name}")
    for key in ("error", "home", "checks"):
        if one[key] != two[key]:
            print(f"  {key}: {one[key]}\n  {' ' * len(key)}  {two[key]}")
    for x, y in zip(one["events"], two["events"], strict=False):
        if x != y:
            print(f"  first different event:\n    {x}\n    {y}")
            break
print(f"{len(names) - bad}/{len(names)} identical")
sys.exit(bool(bad) or not names)
