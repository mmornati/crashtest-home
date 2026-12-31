"""A summary for a pull request."""
from .terminal import describe, when


def cell(text):
    return str(text).replace("|", "\\|").replace("\n", " ").replace("<", "&lt;")


def render(runs, ha_version, changes=None):
    failed = [r for r in runs if not r["ok"]]
    lines = [f"### {'❌' if failed else '✅'} CrashTest Home: {len(runs) - len(failed)}/{len(runs)} scenarios passed",
             "", f"Home Assistant {ha_version}, {len(runs)} scenarios."]
    if runs and (home := next((r["home"] for r in runs if r["home"]), None)) and home["invalid"]:
        lines += ["", f"⚠️ {len(home['invalid'])} automation(s) refused by Home Assistant: "
                  + ", ".join(f"`{i}`" for i in home["invalid"])]
    if failed:
        lines += ["", "| Scenario | Expected | Got |", "| --- | --- | --- |"]
        for run in failed:
            wrong = [(c["text"], c["got"]) for s in run["steps"] for c in s["checks"] if not c["ok"]]
            for text, got in ([("", run["error"])] if run["error"] else wrong or [("a check", "none")]):
                lines.append(f"| {cell(run['scenario'])} | {cell(text)} | {cell(got)} |")
        for run in failed:
            shown = [e for e in run["events"][run["boot"]:] if e["kind"] in ("call", "automation")
                     and (not run["watch"] or any(w in str(e) for w in run["watch"]))][-25:]
            if shown:
                lines += ["", f"<details><summary>{cell(run['scenario'])}: what happened</summary>", "", "```text",
                          *(f"{when(e['time'])}  {describe(e)}".replace("```", "'''") for e in shown),
                          "```", "", "</details>"]
    if changes is not None:
        lines += ["", *changes]
    return "\n".join(lines) + "\n"
