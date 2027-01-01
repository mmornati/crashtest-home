"""The result of `crashtest check`, as text and for a pull request."""
from .markdown import cell

TITLES = {
    "scenario": "Scenarios that fail",
    "refused": "Refused by Home Assistant", "action": "Actions that do not exist",
    "missing": "Entities that do not exist, or are disabled", "error": "Errors on an ordinary day",
    "breaks": "Breaks when a device is lost", "stuck": "Never recovers after a loss",
}


def groups(result):
    for kind, title in TITLES.items():
        if found := [f for f in result["findings"] if f["kind"] == kind]:
            yield title, found


def count(result):
    broken = sum(f["level"] == "broken" for f in result["findings"])
    return broken, len(result["findings"]) - broken


def facts(result):
    home, played, cover = result["home"], result["scenarios"], result["coverage"]
    lines = [f"{home['automations']} automations running, {home['scripts']} scripts, "
             f"{home['devices']} devices used by your config."]
    if not result["knows_devices"]:
        lines.append("Your devices were guessed from the config, so missing entities cannot be found. "
                     "Add crashtest/devices.json: see `crashtest import`.")
    if home["assumed"]:
        lines.append(f"{home['assumed']} of {home['all_devices']} entities had no value: they start from a "
                     "plausible one (20 °C, 0 W, closed)." + (" Read the real ones with `crashtest import`."
                                                if home["assumed"] > home["all_devices"] / 4 else ""))
    if home["unknown"] > home["devices"] / 10:
        lines.append(f"{home['unknown']} of these devices still start as `unknown`: losing them says little.")
    if played["total"]:
        lines.append(f"{played['passed']} of {played['total']} scenarios passed. They make {cover['played']} of "
                     f"{cover['automations']} automations run.")
    else:
        lines.append("No scenario yet: nothing says what your home should do.")
    return lines


def terminal(result, ha_version):
    lines = []
    for title, found in groups(result):
        lines += ["", f"{title} ({len(found)})"]
        for f in found:
            lines.append(f"  {f['subject']}: {' '.join(f['text'].split())[:240]}")
            if f["where"]:
                more = f" and {len(f['where']) - 3} more" if len(f["where"]) > 3 else ""
                lines.append(f"      in {', '.join(f['where'][:3])}{more}")
    broken, risks = count(result)
    return "\n".join([*lines, "", *facts(result), "",
                      f"{broken} broken, {risks} at risk (HA {ha_version})"])


def markdown(result, ha_version):
    broken, risks = count(result)
    lines = [f"### {'❌' if broken else '⚠️' if risks else '✅'} CrashTest Home: {broken} broken, {risks} at risk", "",
             f"Home Assistant {ha_version}. " + " ".join(facts(result))]
    for title, found in groups(result):
        lines += ["", f"#### {title}", "", "| | What | Where |", "| --- | --- | --- |"]
        lines += [f"| `{cell(f['subject'])}` | {cell(f['text'][:300])} | {cell(', '.join(f['where'][:3]))} |"
                  for f in found[:50]]
        if len(found) > 50:
            lines.append(f"| | and {len(found) - 50} more, in report.html | |")
    return "\n".join(lines) + "\n"
