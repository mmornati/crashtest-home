"""The interface, in a real browser: break a home, record it, and see CI's verdict."""
import json
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
import yaml

pytest.importorskip("homeassistant")
sync = pytest.importorskip("playwright.sync_api")

from crashtest.cli import main  # noqa: E402
from crashtest.report import html  # noqa: E402

DEMO = Path(__file__).parent.parent / "examples" / "demo-home"
if not html.PAGE.is_file():
    pytest.skip("the interface is not built", allow_module_level=True)


@pytest.fixture(scope="module")
def browser():
    with sync.sync_playwright() as p:
        chrome = shutil.which("google-chrome") or shutil.which("chromium")
        b = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"])
        yield b
        b.close()


@pytest.fixture
def page(browser):
    page = browser.new_page(locale="en-US", viewport={"width": 1400, "height": 900})
    wrong = []
    page.on("pageerror", lambda e: wrong.append(str(e)))
    page.on("console", lambda m: wrong.append(m.text) if m.type == "error" else None)
    yield page
    assert wrong == []


@pytest.fixture
def address(tmp_path):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = subprocess.Popen([sys.executable, "-m", "crashtest.cli", "ui", str(DEMO), "--port", str(port),
                               "--scenarios", str(tmp_path), "--start", "2026-06-15 12:00:00"], stdout=subprocess.DEVNULL)
    for _ in range(100):
        try:
            socket.create_connection(("127.0.0.1", port), 0.2).close()
            break
        except OSError:
            time.sleep(0.1)
    yield f"http://127.0.0.1:{port}"
    server.terminate()
    server.wait()


def test_break_record_and_play_again(page, address, tmp_path):
    button = lambda name: page.get_by_role("button", name=name, exact=True)  # noqa: E731
    page.goto(address)
    page.get_by_role("button", name="Grid power").click()
    page.get_by_label("New value of Grid power").fill("-1500")
    button("Set").click()
    button("Next action").click()
    page.get_by_text("turn on: Dehumidifier").wait_for()
    button("Lose it").click()
    page.get_by_text("turn off: Dehumidifier").click()
    assert "Grid power (Outside) is lost" in page.locator(".why").inner_text()
    frame, why = (page.locator(x).first.bounding_box() for x in (".timeline", ".why ol"))
    assert why["y"] + why["height"] <= frame["y"] + frame["height"] + 1  # seen without scrolling
    button("Bring it back").click()
    button("+1 h").click()
    page.get_by_role("button", name="Dehumidifier").first.click()
    page.locator(".expect select").select_option("on")
    button("Check").click()
    page.get_by_text("Not as expected: switch.dehumidifier is on, got off").wait_for()
    page.get_by_label("Name of the scenario").fill("Meter glitch")
    button("Save scenario").click()
    page.get_by_text("Saved in meter-glitch.yaml").wait_for()
    saved = yaml.safe_load((tmp_path / "meter-glitch.yaml").read_text())
    assert [next(iter(s)) for s in saved["steps"]] == ["set", "wait", "lose", "restore", "wait", "expect"]
    # The very file the interface wrote, as CI plays it.
    assert main(["run", str(DEMO), str(tmp_path / "meter-glitch.yaml")]) == 1
    button("Scenarios").click()
    button("Play them all").click()
    page.locator(".runs li button.fail").wait_for(timeout=30000)


def test_change_a_scenario_without_yaml(page, address, tmp_path):
    button = lambda name: page.get_by_role("button", name=name, exact=True)  # noqa: E731
    story = {"scenario": "Cellar", "start": "2026-06-15 12:00:00", "steps": [
        {"set": {"sensor.grid_power": -1500}}, {"wait": "6min"}, {"lose": "sensor.grid_power"}, {"wait": "1min"},
        {"expect": {"switch.dehumidifier": "on"}}]}
    (tmp_path / "cellar.yaml").write_text(yaml.safe_dump(story))
    page.goto(address)
    button("Scenarios").click()
    button("Open it in Live").click()
    page.get_by_role("heading", name="Changing cellar.yaml, 5 steps").wait_for()
    page.get_by_text("Not as expected: switch.dehumidifier is on").wait_for()
    button("Remove: Lose Grid power (Outside)").click()
    page.get_by_role("heading", name="Changing cellar.yaml, 4 steps").wait_for()
    page.get_by_text("As expected: switch.dehumidifier is on").wait_for()
    button("Save scenario").click()
    page.get_by_text("Saved in cellar.yaml").wait_for()
    assert len(yaml.safe_load((tmp_path / "cellar.yaml").read_text())["steps"]) == 4
    page.get_by_role("button", name="Grid power").first.click()
    button("Freeze it").click()
    page.get_by_text("Frozen: it keeps saying -1500").wait_for()
    page.get_by_text("Freeze Grid power (Outside)").wait_for()


def test_analyse_from_the_page(page, address):
    page.goto(address)
    page.get_by_role("button", name="Analysis", exact=True).click()
    page.get_by_role("button", name="Analyse my home").click()
    page.get_by_role("heading", name="What your scenarios cover").wait_for(timeout=60000)


def test_in_french(browser, address, tmp_path):
    (tmp_path / "cellar.yaml").write_text(yaml.safe_dump({"scenario": "Cellar", "start": "2026-06-15 12:00:00", "steps": [
        {"lose": "sensor.grid_power"}, {"expect": {"switch.dehumidifier": "on"}}]}))
    context = browser.new_context(locale="fr-FR", viewport={"width": 1400, "height": 900})
    page = context.new_page()
    page.goto(address)
    page.get_by_role("button", name="Scénarios", exact=True).click()
    page.get_by_role("button", name="Ouvrir en direct", exact=True).click()
    page.get_by_text("Pas comme attendu : switch.dehumidifier vaut on, obtenu : off").wait_for()
    page.get_by_text("Perdre Grid power (Outside)").wait_for()
    assert page.locator("html").get_attribute("lang") == "fr"
    # Another language changes the words, not the home that is running. It is kept for the next visit.
    page.get_by_label("Langue").select_option("en")
    page.get_by_role("heading", name="Changing cellar.yaml, 2 steps").wait_for()
    page.get_by_text("Not as expected: switch.dehumidifier is on, got off").wait_for()
    page.reload()
    page.get_by_label("Language", exact=True).wait_for()
    context.close()


def test_report_opens_without_a_server(page, tmp_path):
    main(["run", str(DEMO), str(DEMO / "crashtest/scenarios"), "--report", str(tmp_path)])
    page.goto((tmp_path / "report.html").as_uri())
    page.get_by_role("heading", name="1 of 5 scenarios failed").wait_for()
    page.get_by_text("Not as expected: switch.dehumidifier is on, got off").wait_for()
    page.get_by_role("slider", name="Moment").fill("0")
    assert page.locator(".check").count() == 0


def test_a_name_cannot_break_out_of_the_report(page, tmp_path):
    run = {"scenario": "</script><script>window.hacked = 1</script>", "file": "x", "ok": False, "error": "e", "boot": 0,
           "home": None, "steps": [], "events": [], "entities": [], "watch": None}
    (tmp_path / "r.html").write_text(html.render([run], "1"))
    page.goto((tmp_path / "r.html").as_uri())
    page.get_by_role("heading", name="window.hacked").wait_for()
    assert page.evaluate("window.hacked") is None


def test_slim_keeps_causes(tmp_path):
    main(["run", str(DEMO), str(DEMO / "crashtest/scenarios/cellar.yaml"), "--record", str(tmp_path)])
    for path in tmp_path.glob("*.json"):
        run = html.slim(json.loads(path.read_text()))
        assert [e["n"] for e in run["events"]] == list(range(len(run["events"])))
        call = next(e for e in run["events"] if e["kind"] == "call")
        assert run["events"][call["cause"]]["kind"] == "automation"
