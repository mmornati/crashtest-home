import argparse
import json
import sys
import time
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(prog="crashtest")
    sub = parser.add_subparsers(dest="command", required=True)
    e = sub.add_parser("export", help="read a HA config directory (never written to) into one JSON file")
    e.add_argument("config_dir", type=Path)
    e.add_argument("-o", "--output", type=Path, default=Path("my.home.json"))
    r = sub.add_parser("run", help="play scenarios")
    r.add_argument("home", type=Path, help="an exported .json, or a HA config directory")
    r.add_argument("scenarios", type=Path, nargs="+")
    r.add_argument("-v", "--verbose", action="store_true", help="also show HA warnings and errors")
    args = parser.parse_args()

    from .export import dump, export
    if args.command == "export":
        if args.output.resolve().is_relative_to(args.config_dir.resolve()):
            sys.exit("refusing to write inside the config directory")
        home = export(args.config_dir)
        dump(home, args.output)
        logic = home["logic"]
        print(f"{args.output}: {len(logic.get('automation', []))} automations, {len(logic.get('script', {}))} scripts, "
              f"{len(home['dummies'])} devices to fake")
        for w in home["warnings"]:
            print("  warning:", w)
        return

    home = export(args.home) if args.home.is_dir() else json.loads(args.home.read_text(encoding="utf-8"))
    from homeassistant.const import __version__
    from .scenario import run
    if home["ha_version"] and home["ha_version"] != __version__:
        print(f"warning: the home runs HA {home['ha_version']}, this is {__version__}")
    files = [f for s in args.scenarios for f in (sorted(s.glob("*.y*ml")) if s.is_dir() else [s])]
    failed = total = 0
    for file in files:
        began = time.perf_counter()
        for result in run(home, file):
            ok = all(result["checks"]) and bool(result["checks"])
            total += 1
            failed += not ok
            took, began = time.perf_counter() - began, time.perf_counter()
            print(f"\n{'PASS' if ok else 'FAIL'}  {result['name']}  ({took:.1f}s)")
            for when, text in result["timeline"]:
                print(f"   {when:%d/%m %H:%M:%S}  {text}")
            if args.verbose:
                print("  ", result["home"])
                for line in result["log"]:
                    print("   log:", line[:300])
    print(f"\n{total - failed}/{total} scenarios passed (HA {__version__})")
    sys.exit(bool(failed) or not total)


if __name__ == "__main__":
    main()
