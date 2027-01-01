"""The analysis that needs no scenario."""
import json

import pytest

from crashtest.check import check, once
from crashtest.cli import main
from crashtest.export import export
from crashtest.report import analysis

pytest.importorskip("homeassistant")
CONFIG = """
automation:
- {id: a, alias: Heat, triggers: [{trigger: state, entity_id: sensor.t}], actions: [{action: number.set_value, target: {entity_id: number.n}, data: {value: "{{ states('sensor.t') | float }}"}}]}
- {id: b, alias: Gone, triggers: [{trigger: state, entity_id: sensor.renamed}], actions: [{action: switch.trun_on, target: {entity_id: switch.s}}]}
- {id: c, alias: Refused, triggers: [{trigger: state}], actions: []}
- {id: d, alias: Hourly, triggers: [{trigger: time_pattern, hours: "*"}], actions: [{action: notify.me, data: {message: "{{ 1 / 0 }}"}}]}
script: {hue: {alias: Hue, fields: {light: {example: light.example}}, sequence: []}}
template: [{sensor: [{name: Twice, state: "{{ states('sensor.room_' ~ 1) }}{{ states('sensor.t') }}"}]}]
mqtt: {sensor: [{name: By hand, state_topic: x}]}
"""
MORE = "- {id: e, alias: By hand, triggers: [{trigger: state, entity_id: [sensor.by_hand, sensor.twice]}], actions: []}\nscript:"
DEVICES = {"format": 1, "time_zone": "Europe/Paris", "areas": {}, "helpers": {}, "ids": {}, "devices": {}, "entities": {
    "sensor.t": {"platform": "mqtt"}, "number.n": {"platform": "mqtt"}, "switch.s": {"platform": "mqtt"}}}


@pytest.fixture
def folder(home):
    return home(CONFIG.replace("script:", MORE, 1), {"crashtest/devices.json": json.dumps(DEVICES)}).folder


def test_what_is_wrong_is_found_and_nothing_else(folder):
    result = check(export(folder), "2026-01-10 12:00:00")
    found = {(f["kind"], f["subject"]): f for f in result["findings"]}
    assert set(found) == {("refused", "Refused"), ("action", "switch.trun_on"), ("missing", "sensor.renamed"),
                          ("error", "hourly"), ("breaks", "sensor.t")}
    assert found["missing", "sensor.renamed"]["where"] == ["automation: Gone"]
    assert "automation: Heat" in found["breaks", "sensor.t"]["where"]
    assert analysis.count(result) == (3, 2)
    text = analysis.terminal(result, "1") + analysis.markdown(result, "1")
    assert "3 broken, 2 at risk" in text and "automation: Gone" in text


def test_a_scenario_tells_more(folder, tmp_path, capsys):
    story = {"scenario": "Cold", "start": "2026-01-10 12:00:00", "steps": [{"set": {"sensor.t": 3}}, {"expect": {"number.n": 4}}]}
    (folder / "crashtest/scenarios").mkdir()
    (folder / "crashtest/scenarios/a.yaml").write_text(json.dumps(story))
    assert main(["check", str(folder), "--report", str(tmp_path / "out"), "--deep", "--strict"]) == 1
    result = json.loads((tmp_path / "out/check.json").read_text())
    assert result["scenarios"] == {"total": 1, "passed": 0}
    assert result["coverage"]["played"] == 2 and "Hourly" in result["coverage"]["never"]
    assert [f["text"] for f in result["findings"] if f["kind"] == "scenario"] == ["number.n is 4, got 3.0"]
    assert {x.get("situation") for x in result["losses"]} == {None, "Cold"}
    assert "Cold" in capsys.readouterr().out


def test_the_same_error_is_told_once():
    assert once(["A: Error rendering x", "While B: Error rendering x", "C"]) == ["A: Error rendering x", "C"]
