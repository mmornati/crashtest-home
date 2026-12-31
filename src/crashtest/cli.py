import argparse
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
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
    t = sub.add_parser("states", help="read the current states of a running Home Assistant, to start from them")
    t.add_argument("url", help="such as http://homeassistant.local:8123. The token comes from HA_TOKEN")
    t.add_argument("-o", "--output", type=Path, default=Path("states.json"))
    r = sub.add_parser("run", help="play scenarios")
    r.add_argument("home", type=Path, help="a HA config directory, or an exported .json")
    r.add_argument("scenarios", type=Path, nargs="+")
    r.add_argument("-v", "--verbose", action="store_true", help="also show state changes and HA warnings")
    r.add_argument("-j", "--jobs", type=int, default=0, help="scenarios played at once (default: one per CPU)")
    r.add_argument("--record", type=Path, metavar="DIR", help="write a run.json per scenario there")
    r.add_argument("--report", type=Path, metavar="DIR", help="also write summary.md and junit.xml there")
    r.add_argument("--timeout", type=float, default=120, help="seconds before a stuck simulation is killed")
    args = parser.parse_args(argv)
    return {"export": do_export, "devices": do_devices, "states": do_states, "run": do_run}[args.command](args)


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
    devices = read(args.config_dir)
    if devices is None:
        sys.exit(f"no .storage in {args.config_dir}: run this where Home Assistant runs")
    dump(devices, args.output)
    print(f"{args.output}: {len(devices['entities'])} entities, "
          f"{sum(map(len, devices['helpers'].values()))} helpers made in the UI. Have a look before you commit it.")
    return 0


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


def do_run(args):
    from importlib.metadata import version

    from .export import export
    from .report import junit, markdown
    from .report.terminal import render
    from .scenario import load, play
    home = export(args.home) if args.home.is_dir() else json.loads(args.home.read_text(encoding="utf-8"))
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
        (args.report / "junit.xml").write_text(junit.render(runs), encoding="utf-8")
    total, failed = len(runs), sum(not r["ok"] for r in runs)
    print(f"\n{total - failed}/{total} scenarios passed (HA {running})")
    return int(bool(failed) or not total)


if __name__ == "__main__":
    sys.exit(main())
