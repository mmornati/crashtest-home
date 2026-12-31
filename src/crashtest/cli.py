import argparse
import json
import re
import sys
import time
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
    r = sub.add_parser("run", help="play scenarios")
    r.add_argument("home", type=Path, help="a HA config directory, or an exported .json")
    r.add_argument("scenarios", type=Path, nargs="+")
    r.add_argument("-v", "--verbose", action="store_true", help="also show state changes and HA warnings")
    r.add_argument("--record", type=Path, metavar="DIR", help="write a run.json per scenario there")
    r.add_argument("--timeout", type=float, default=120, help="seconds before a stuck simulation is killed")
    args = parser.parse_args(argv)
    return {"export": do_export, "devices": do_devices, "run": do_run}[args.command](args)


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


def do_run(args):
    from importlib.metadata import version

    from .export import export
    from .report.terminal import render
    from .scenario import load, play
    home = export(args.home) if args.home.is_dir() else json.loads(args.home.read_text(encoding="utf-8"))
    running = version("homeassistant")
    if home["ha_version"] and home["ha_version"] != running:
        print(f"warning: the home runs HA {home['ha_version']}, this is {running}")
    files = [f for s in args.scenarios for f in (sorted(s.glob("*.y*ml")) if s.is_dir() else [s])]
    failed = total = 0
    for file in files:
        for scenario in load(file):
            began = time.perf_counter()
            run = {**play(home, scenario, args.timeout), "ha_version": running}
            total += 1
            failed += not run["ok"]
            print(render(run, time.perf_counter() - began, args.verbose), flush=True)
            if args.record:
                args.record.mkdir(parents=True, exist_ok=True)
                name = re.sub(r"\W+", "-", f"{file.stem}-{scenario['scenario']}".lower()).strip("-")[:100]
                (args.record / f"{name}.run.json").write_text(
                    json.dumps(run, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"\n{total - failed}/{total} scenarios passed (HA {running})")
    return int(bool(failed) or not total)


if __name__ == "__main__":
    sys.exit(main())
