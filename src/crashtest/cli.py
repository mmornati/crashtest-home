import argparse
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path


def main(argv=None):
    parser = argparse.ArgumentParser(prog="crashtest")
    sub = parser.add_subparsers(dest="command", required=True)
    e = sub.add_parser("export", help="read a HA config directory (never written to) into one JSON file")
    e.add_argument("config_dir", type=Path)
    e.add_argument("-o", "--output", type=Path, default=Path("my.home.json"))
    d = sub.add_parser("devices", help="list the devices in .storage, cleaned up, to commit with your config")
    d.add_argument("config_dir", type=Path)
    d.add_argument("-o", "--output", type=Path, default=Path("devices.json"))
    i = sub.add_parser("import", help="read the devices and their states from a running Home Assistant")
    i.add_argument("url", help="such as http://homeassistant.local:8123. An administrator's token comes from HA_TOKEN")
    i.add_argument("-o", "--output", type=Path, default=Path("crashtest"), help="a directory (default: crashtest)")
    i.add_argument("--config", type=Path, default=Path("."), help="your config directory, only read (default: here)")
    t = sub.add_parser("states", help="read the current states of a running Home Assistant, to start from them")
    t.add_argument("url", help="such as http://homeassistant.local:8123. The token comes from HA_TOKEN")
    t.add_argument("-o", "--output", type=Path, default=Path("states.json"))
    k = sub.add_parser("check", help="analyse a whole home: what is broken, and what a lost device would break")
    k.add_argument("home", type=Path, help="a HA config directory, or an exported .json")
    k.add_argument("scenarios", type=Path, nargs="*", help="default: crashtest/scenarios in the config directory")
    k.add_argument("--start", default=f"{datetime.now():%Y-%m-%d} 12:00:00")
    k.add_argument("--time-zone", default=None)
    k.add_argument("-j", "--jobs", type=int, default=0, help="homes simulated at once (default: CPUs minus two)")
    k.add_argument("--report", type=Path, metavar="DIR", help="write report.html, summary.md and check.json there")
    k.add_argument("--deep", action="store_true", help="also lose each device in the middle of each scenario (slow)")
    k.add_argument("--strict", action="store_true", help="exit with 1 if something is broken")
    r = sub.add_parser("run", help="play scenarios")
    r.add_argument("home", type=Path, help="a HA config directory, or an exported .json")
    r.add_argument("scenarios", type=Path, nargs="+")
    r.add_argument("-v", "--verbose", action="store_true", help="also show state changes and HA warnings")
    r.add_argument("-j", "--jobs", type=int, default=0, help="scenarios played at once (default: one per CPU)")
    r.add_argument("--record", type=Path, metavar="DIR", help="write a run.json per scenario there")
    r.add_argument("--report", type=Path, metavar="DIR", 
                   help="write report.html, summary.md, junit.xml and the runs there")
    r.add_argument("--timeout", type=float, default=120, help="seconds before a stuck simulation is killed")
    u = sub.add_parser("ui", help="open your home in the browser, and break it")
    u.add_argument("home", type=Path, help="a HA config directory, or an exported .json")
    u.add_argument("--scenarios", type=Path, metavar="DIR", help="where to find and save scenarios")
    u.add_argument("--start", default=None, help='simulated time, "2026-06-15 13:00:00" (default: now)')
    u.add_argument("--time-zone", default=None)
    u.add_argument("--host", default="127.0.0.1", help="change it only on a network you trust: there is no password")
    u.add_argument("--port", type=int, default=8321)
    c = sub.add_parser("chaos", help="lose the devices one by one")
    c.add_argument("home", type=Path)
    c.add_argument("scenarios", type=Path, nargs="*", help="situations to start from (default: the home as it is)")
    c.add_argument("--only", action="append", help="only devices whose id contains this")
    c.add_argument("--start", default=f"{datetime.now():%Y-%m-%d} 12:00:00")
    c.add_argument("--away", default="2min", help="how long each one is lost")
    c.add_argument("-o", "--output", type=Path, help="write the results as JSON")
    y = sub.add_parser("day", help="read a real day in the history of a running Home Assistant")
    y.add_argument("url", help="the token comes from HA_TOKEN")
    y.add_argument("--start", required=True, help='such as "2026-12-15T00:00:00+01:00"')
    y.add_argument("--hours", type=float, default=24)
    y.add_argument("-o", "--output", type=Path, default=Path("day.json"))
    f = sub.add_parser("diff", help="what changes between two versions of a config")
    f.add_argument("before", type=Path)
    f.add_argument("after", type=Path)
    f.add_argument("scenarios", type=Path, nargs="*")
    f.add_argument("--day", type=Path, help="also play this day.json on both")
    f.add_argument("--summary", type=Path, help="write the result as Markdown, for a pull request")
    sub.add_parser("schema", help="print the JSON Schema of scenarios, for your editor")
    args = parser.parse_args(argv)
    return globals()[f"do_{args.command}"](args)


def outside(output, config_dir):
    if output.resolve().is_relative_to(config_dir.resolve()):
        sys.exit("refusing to write inside the config directory")


def do_export(args):
    from .export import dump, export
    outside(args.output, args.config_dir)
    home = export(args.config_dir)
    dump(home, args.output)
    logic = home["logic"]
    print(f"{args.output}: {len(logic.get('automation', []))} automations, {len(logic.get('script', {}))} scripts, "
          f"{len(home['dummies'])} devices and services seen")
    for w in home["warnings"]:
        print("  warning:", w)
    return 0


def do_devices(args):
    from .devices import read
    from .export import dump
    outside(args.output, args.config_dir)
    kept = set()
    devices = read(args.config_dir, kept)
    if devices is None:
        sys.exit(f"no .storage in {args.config_dir}: run this where Home Assistant runs")
    dump(devices, args.output)
    print(f"{args.output}: {len(devices['entities'])} entities, "
          f"{sum(map(len, devices['helpers'].values()))} helpers made in the UI. Have a look before you commit it.")
    say_kept(kept)
    return 0


def do_import(args):
    from .devices import named_in
    from .export import dump
    from .live_home import LiveHomeError, read
    if not (token := os.environ.get("HA_TOKEN")):
        sys.exit("put a long-lived access token in HA_TOKEN (Home Assistant: your profile, Security)")
    kept = set()
    try:
        devices, states = read(args.url, token, named_in(args.config.resolve()), kept)
    except LiveHomeError as err:
        sys.exit(str(err))
    args.output.mkdir(parents=True, exist_ok=True)
    dump(devices, args.output / "devices.json")
    dump(states, args.output / "states.json")
    print(f"{args.output / 'devices.json'}: {len(devices['entities'])} entities, without addresses or keys. "
          "Read it, then commit it with your config.")
    print(f"{args.output / 'states.json'}: {len(states['states'])} states. It tells who is at home: "
          "keep it out of public repositories.")
    say_kept(kept)
    return 0


def say_kept(kept):
    if kept:
        print(f"  {len(kept)} ids hold an address, and stay because your config names them: "
              + ", ".join(sorted(kept)[:5]) + ("..." if len(kept) > 5 else ""))


def do_states(args):
    from .export import dump
    from .states import read
    if not (token := os.environ.get("HA_TOKEN")):
        sys.exit("put a long-lived access token in HA_TOKEN")
    states = read(args.url, token)
    dump(states, args.output)
    print(f"{args.output}: {len(states['states'])} states. It tells a lot about your home: do not publish it.")
    return 0


def save_runs(runs, folder):
    folder.mkdir(parents=True, exist_ok=True)
    for run in runs:
        name = re.sub(r"\W+", "-", f"{Path(run['file']).stem}-{run['scenario']}".lower()).strip("-")[:100]
        # Not how long it took: the same run must give the same file.
        (folder / f"{name}.run.json").write_text(
            json.dumps({k: v for k, v in run.items() if k != "seconds"}, ensure_ascii=False, indent=1, default=str),
            encoding="utf-8")


def open_home(path):
    from .export import export
    return export(path) if path.is_dir() else json.loads(path.read_text(encoding="utf-8"))


def scenarios_in(paths):
    from .scenario import load
    return [s for p in paths for f in (sorted(p.glob("*.y*ml")) if p.is_dir() else [p]) for s in load(f)]


def do_check(args):
    from importlib.metadata import version

    from .check import check
    from .report import analysis, html
    usual = args.home / "crashtest" / "scenarios"
    began, running = time.monotonic(), version("homeassistant")
    scenarios = scenarios_in(args.scenarios or ([usual] if usual.is_dir() else []))
    result = check(open_home(args.home), args.start, args.time_zone, scenarios, args.jobs or None, deep=args.deep,
                   tell=lambda text: print(f"{time.monotonic() - began:4.0f} s  {text}", file=sys.stderr, flush=True))
    print(analysis.terminal(result, running))
    if args.report:
        args.report.mkdir(parents=True, exist_ok=True)
        (args.report / "summary.md").write_text(analysis.markdown(result, running), encoding="utf-8")
        (args.report / "check.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
        if (page := html.render([], running, result)) is not None:
            (args.report / "report.html").write_text(page, encoding="utf-8")
    return int(args.strict and analysis.count(result)[0] > 0)


def do_chaos(args):
    from .chaos import situation, sweep
    from .scenario import load
    home = open_home(args.home)

    def show(result):
        bad = result["errors"] or result["stuck"]
        if bad or result["reactions"]:
            print(f"{'!!' if bad else '  '} {result['entity_id']}", flush=True)
            for text in result["errors"]:
                print(f"     breaks: {text[:220]}")
            for s in result["stuck"]:
                print(f"     never recovers: {s['entity_id']} was {s['before']}, stays {s['after']}")
            for text in result["reactions"][:6]:
                print(f"     {text}")
    results = []
    for path in args.scenarios:
        for scenario in load(path):
            print(f"\n{scenario['scenario']}")
            found = situation(home, scenario, args.away, jobs=os.cpu_count())
            for result in found:
                show(result)
            results.append({"situation": scenario["scenario"], "devices": found})
    if not args.scenarios:
        found, unknown = sweep(home, args.start, away=args.away, only=args.only, progress=show)
        if unknown > len(found) / 4:
            print(f"\nnote: {unknown} of these devices start as `unknown`, so losing them says little. "
                  "Read real states with `crashtest states`, or give a scenario to start from.")
        results.append({"situation": None, "devices": found})
    devices = [d for r in results for d in r["devices"]]
    print(f"\n{len(devices)} losses, {sum(bool(d['errors']) for d in devices)} break something, "
          f"{sum(bool(d['stuck']) for d in devices)} leave something stuck")
    if args.output:
        args.output.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


def do_day(args):
    from . import day
    from .export import dump
    if not (token := os.environ.get("HA_TOKEN")):
        sys.exit("put a long-lived access token in HA_TOKEN")
    start = datetime.fromisoformat(args.start)
    found = day.read(args.url, token, start if start.tzinfo else start.astimezone(), args.hours)
    dump(found, args.output)
    print(f"{args.output}: {len(found['given'])} entities, {len(found['changes'])} changes. "
          "It tells how you live: do not publish it.")
    return 0


def do_diff(args):
    from . import day, diff
    from .scenario import load, play
    before, after = open_home(args.before), open_home(args.after)
    files = [f for s in args.scenarios for f in (sorted(s.glob("*.y*ml")) if s.is_dir() else [s])]
    jobs = [(s["scenario"], play, s) for f in files for s in load(f)]
    if args.day:
        jobs.append((f"A real day ({args.day.stem})", day.play, json.loads(args.day.read_text(encoding="utf-8"))))
    if not jobs:
        sys.exit("give scenarios, or --day")
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        olds = [pool.submit(run, before, story) for _, run, story in jobs]
        news = [pool.submit(run, after, story) for _, run, story in jobs]
        stories = []
        for (name, _, _), old, new in zip(jobs, olds, news, strict=True):
            one, two = old.result(), new.result()
            broken = [("!", " " * 16, "error", side["error"]) for side in (one, two) if side["error"]]
            stories.append((name, broken or diff.compare(one, two)))
    for name, lines in stories:
        if lines:
            print(f"\n{name}")
            for sign, moment, action, target in lines:
                print(f"  {sign} {moment[11:]} {action} {target}")
    print(f"\n{sum(bool(x) for _, x in stories)} of {len(stories)} stories change")
    if args.summary:
        args.summary.write_text("\n".join(diff.markdown(stories)) + "\n", encoding="utf-8")
    return 0


def do_schema(args):
    from .schema import schema
    print(json.dumps(schema(), indent=1))
    return 0


def do_ui(args):
    from .server import serve
    serve(open_home(args.home), args.scenarios, args.start, args.time_zone, args.host, args.port)
    return 0


def do_run(args):
    from importlib.metadata import version

    from .report import html, junit, markdown
    from .report.terminal import render
    from .scenario import load, play
    home = open_home(args.home)
    running = version("homeassistant")
    if home["ha_version"] and home["ha_version"] != running:
        print(f"warning: the home runs HA {home['ha_version']}, this is {running}")
    files = [f for s in args.scenarios for f in (sorted(s.glob("*.y*ml")) if s.is_dir() else [s])]
    plan = [(file, scenario) for file in files for scenario in load(file)]

    def one(item):
        file, scenario = item
        began = time.perf_counter()
        run = {**play(home, scenario, args.timeout), "ha_version": running, "file": file.name}
        run["seconds"] = round(time.perf_counter() - began, 1)
        return run

    runs = []
    with ThreadPoolExecutor(args.jobs or os.cpu_count()) as pool:  # each home is its own process
        for run in pool.map(one, plan):  # in the order of the files
            runs.append(run)
            print(render(run, run["seconds"], args.verbose), flush=True)
    if args.record or args.report:
        save_runs(runs, args.record or args.report / "runs")
    if args.report:
        (args.report / "summary.md").write_text(markdown.render(runs, running), encoding="utf-8")
        if (page := html.render(runs, running)) is not None:
            (args.report / "report.html").write_text(page, encoding="utf-8")
        (args.report / "junit.xml").write_text(junit.render(runs), encoding="utf-8")
    total, failed = len(runs), sum(not r["ok"] for r in runs)
    print(f"\n{total - failed}/{total} scenarios passed (HA {running})")
    return int(bool(failed) or not total)


if __name__ == "__main__":
    sys.exit(main())
