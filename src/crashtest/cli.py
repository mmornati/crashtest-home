import argparse
import json
import os
import re
import shutil
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from . import __version__

ALLOW = "a name you open the interface under, other than localhost or an address (can be repeated)"


def main(argv=None):
    parser = argparse.ArgumentParser(prog="crashtest")
    parser.add_argument("--version", action="version", version=f"CrashTest Home {__version__}")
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
    g = sub.add_parser("suggest", help="write first scenarios for the automations that no scenario makes run")
    g.add_argument("home", type=Path, help="a HA config directory, or an exported .json")
    g.add_argument("scenarios", type=Path, nargs="*", help="yours (default: crashtest/scenarios in the config)")
    g.add_argument("-o", "--output", type=Path, default=Path("suggested"), help="a directory (default: suggested)")
    g.add_argument("--only", action="append", help="only automations whose name contains this")
    g.add_argument("--day", default=None, help='such as "2026-12-15" (default: today)')
    g.add_argument("--time-zone", default=None)
    g.add_argument("-j", "--jobs", type=int, default=0)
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
    u.add_argument("--allow-host", action="append", default=[], metavar="NAME", help=ALLOW)
    m = sub.add_parser("demo", help="try it on an invented home, without any file of yours")
    m.add_argument("--copy", type=Path, metavar="DIR", help="write the home there, and stop")
    m.add_argument("--host", default="127.0.0.1", help="0.0.0.0 in a container")
    m.add_argument("--port", type=int, default=8321)
    m.add_argument("--allow-host", action="append", default=[], metavar="NAME", help=ALLOW)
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
    from .scenario import ScenarioError
    from .states import HomeError
    try:
        return globals()[f"do_{args.command}"](args)
    except (ScenarioError, HomeError) as err:
        sys.exit(str(err))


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
    from .live_home import read
    if not (token := os.environ.get("HA_TOKEN")):
        sys.exit("put a long-lived access token in HA_TOKEN (Home Assistant: your profile, Security)")
    kept = set()
    devices, states = read(args.url, token, named_in(args.config), kept)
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


def usual_scenarios(args):
    usual = args.home / "crashtest" / "scenarios"
    return scenarios_in(args.scenarios or ([usual] if usual.is_dir() else []))


def do_suggest(args):
    from .scenario import NOTE, play, write_new
    from .simulation import Simulation
    from .suggest import suggest
    if args.home.is_dir():
        outside(args.output, args.home)
    home, scenarios = open_home(args.home), usual_scenarios(args)
    jobs = args.jobs or max(1, (os.cpu_count() or 2) - 2)
    day = args.day or f"{datetime.now():%Y-%m-%d}"
    with Simulation(home, f"{day} 12:00:00", time_zone=args.time_zone) as sim:
        everything = sim.ask(do="everything")
    found = [e for e in everything if e["kind"] == "automation"]
    with ThreadPoolExecutor(jobs) as pool:
        ran = {e["entity_id"] for run in pool.map(lambda s: play(home, s), scenarios)
               for e in run["events"][run["boot"]:] if e["kind"] == "automation"}
    wanted = {e["entity_id"]: str(e["attributes"].get("id")) for e in found if e["entity_id"] not in ran
              and (not args.only or any(w.lower() in e["name"].lower() for w in args.only))}
    print(f"{len(wanted)} automations to try: {len(ran)} of {len(found)} already run in your scenarios", flush=True)
    can_set = {e["entity_id"] for e in everything if e["kind"] in ("device", "helper")}
    done, skipped = suggest(home, wanted, can_set, day, args.time_zone, jobs, lambda text: print(text, flush=True))
    for name, why in sorted(skipped.items()):
        print(f"  - {name}: {why}")
    for scenario in done:
        write_new(args.output, scenario, NOTE)
    print(f"\n{len(done)} scenarios written in {args.output}/, {len(skipped)} automations left to you")
    return 0


def do_check(args):
    from importlib.metadata import version

    from .check import check
    from .report import analysis, html
    began, running = time.monotonic(), version("homeassistant")
    result = check(open_home(args.home), args.start, args.time_zone, usual_scenarios(args), args.jobs or None,
                   deep=args.deep,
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
    serve(open_home(args.home), args.scenarios, args.start, args.time_zone, args.host, args.port, args.allow_host)
    return 0


def demo_home():
    """In the package, or in the sources when this is a checkout."""
    packed = Path(__file__).parent / "demo"
    return packed if packed.is_dir() else Path(__file__).parents[2] / "examples" / "maple-house"


def do_demo(args):
    from .server import serve
    if args.copy:
        if args.copy.exists():
            sys.exit(f"{args.copy} is already there")
        shutil.copytree(demo_home(), args.copy)
        print(f"{args.copy}: an invented home, with three bugs to find. Start with: crashtest check {args.copy}")
        return 0
    with tempfile.TemporaryDirectory(prefix="crashtest-demo-") as folder:  # what you save goes with the demo
        home = Path(folder) / "maple-house"
        shutil.copytree(demo_home(), home)
        serve(open_home(home), home / "crashtest" / "scenarios", "2026-06-15 12:00:00", None, args.host, args.port,
              args.allow_host)
    return 0


def do_run(args):
    from importlib.metadata import version

    from .report import html, junit, markdown
    from .report.terminal import render
    from .scenario import ScenarioError, load, play, unplayed
    home = open_home(args.home)
    running = version("homeassistant")
    if home["ha_version"] and home["ha_version"] != running:
        print(f"warning: the home runs HA {home['ha_version']}, this is {running}")
    files = [f for s in args.scenarios for f in (sorted(s.glob("*.y*ml")) if s.is_dir() else [s])]
    plan = []
    for file in files:
        try:
            plan += [(file, scenario) for scenario in load(file)]
        except ScenarioError as err:  # red, and the others are played all the same
            plan.append((file, str(err)))

    def one(item):
        file, scenario = item
        began = time.perf_counter()
        played = unplayed(file.name, scenario) if isinstance(scenario, str) else play(home, scenario, args.timeout)
        run = {**played, "ha_version": running, "file": file.name}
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
