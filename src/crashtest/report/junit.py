"""JUnit XML, which every CI can show."""
from xml.etree import ElementTree as ET


def render(runs):
    suite = ET.Element("testsuite", name="CrashTest Home", tests=str(len(runs)),
                       failures=str(sum(not r["ok"] and not r["error"] for r in runs)),
                       errors=str(sum(bool(r["error"]) for r in runs)),
                       time=str(round(sum(r["seconds"] for r in runs), 1)))
    for run in runs:
        case = ET.SubElement(suite, "testcase", classname=run["file"], name=run["scenario"], time=str(run["seconds"]))
        if run["error"]:
            ET.SubElement(case, "error", message=run["error"])
        elif not run["ok"]:
            wrong = [f"{c['text']} (got {c['got']})" for s in run["steps"] for c in s["checks"] if not c["ok"]]
            ET.SubElement(case, "failure", message=wrong[0] if wrong else "nothing is checked").text = "\n".join(wrong)
    # XML 1.0 has no room for control characters, which a template may well output.
    text = ET.tostring(suite, encoding="unicode")
    return "".join(c for c in text if c >= " " or c in "\n\t")
