"""First scenarios for automations that have none."""
import pytest
import yaml

from crashtest.cli import main
from crashtest.suggest import inside, length, met, moment, steps_for

CONFIG = """
input_boolean: {away: {name: Away}}
template: [{binary_sensor: [{name: Hot, state: "{{ states('sensor.t') | float(0) > 30 }}"}]}]
automation:
- {id: a, alias: Fan when hot, triggers: [{trigger: numeric_state, entity_id: sensor.t, above: 25, for: "00:05:00"}], conditions: [{condition: state, entity_id: input_boolean.away, state: "on"}], actions: [{action: switch.turn_on, target: {entity_id: switch.fan}}]}
- {id: b, alias: Morning, triggers: [{trigger: time, at: "07:30:00"}], actions: [{action: cover.open_cover, target: {entity_id: cover.c}}]}
- {id: c, alias: Evening lamp, triggers: [{trigger: state, entity_id: binary_sensor.m, to: "on"}], conditions: [{condition: sun, after: sunset}], actions: [{action: light.turn_on, target: {entity_id: light.l}}]}
- {id: d, alias: Silent, triggers: [{trigger: state, entity_id: binary_sensor.m, to: "on"}], actions: [{action: input_boolean.turn_on, target: {entity_id: input_boolean.away}}]}
- {id: e, alias: Computed, triggers: [{trigger: state, entity_id: binary_sensor.hot, to: "on"}], actions: [{action: notify.me, data: {message: x}}]}
- {id: f, alias: Covered, triggers: [{trigger: event, event_type: bell}], actions: [{action: notify.me, data: {message: x}}]}
"""


def test_each_kind_of_automation(home, tmp_path, capsys):
    pytest.importorskip("homeassistant")
    folder = home(CONFIG, {"crashtest/scenarios/f.yaml": "{scenario: Bell, start: 2026-01-10 12:00:00, steps: [{event: {type: bell}}]}"}).folder
    out = tmp_path / "suggested"
    assert main(["suggest", str(folder), "-o", str(out), "--day", "2026-06-15", "--time-zone", "Europe/Paris"]) == 0
    found = {s["scenario"]: s for p in out.iterdir() for s in [yaml.safe_load(p.read_text())]}
    assert sorted(found) == ["Evening lamp", "Fan when hot", "Morning"]
    assert found["Morning"]["start"] == "2026-06-15 07:29:00"
    assert found["Evening lamp"]["start"] == "2026-06-15 23:00:00"
    assert found["Fan when hot"]["steps"][-1] == {"expect_called": {"action": "switch.turn_on", "entity_id": "switch.fan"}}
    said = capsys.readouterr().out
    assert "Silent: its conditions" in said and "Computed: it waits for binary_sensor.hot" in said and "Covered" not in said
    assert main(["run", str(folder), str(out)]) == 0  # what it writes passes today


def test_reading_triggers():
    assert steps_for({"trigger": "state", "entity_id": "switch.a", "from": "on", "to": "off", "for": {"minutes": 2}}) == [
        {"set": {"switch.a": "on"}}, {"wait": "1min"}, {"set": {"switch.a": "off"}}, {"wait": "3min"}]
    assert steps_for({"trigger": "state", "entity_id": ["sensor.a"], "to": "unavailable"}) == [{"lose": "sensor.a"}, {"wait": "1min"}]
    assert steps_for({"trigger": "mqtt", "topic": "a/b", "payload": "x"})[0] == {"mqtt": {"topic": "a/b", "payload": "x"}}
    for hard in ({"trigger": "mqtt", "topic": "a/#"}, {"trigger": "template", "value_template": "x"},
                 {"trigger": "numeric_state", "entity_id": "sensor.a", "above": "sensor.b"},
                 {"trigger": "state", "entity_id": "sensor.a", "to": "x", "for": "{{ 1 }}"}):
        assert steps_for(hard) is None
    assert moment({"trigger": "time", "at": "00:00"}) == "23:59:00" and moment({"trigger": "time", "at": "input_datetime.x"}) is None
    assert inside({"above": 1, "below": 2}) == 1.5 and length("01:00:05") == 3605
    both = {"condition": "and", "conditions": [{"condition": "numeric_state", "entity_id": "sensor.a", "below": 5}]}
    assert met([both, {"condition": "state", "entity_id": "sensor.zz", "state": "x"}], {"sensor.a"}) == {"sensor.a": 4}
