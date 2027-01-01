from pathlib import Path

import pytest
import yaml

from crashtest.scenario import KEYS, STEPS, ScenarioError, load, plain, same, seconds


@pytest.mark.parametrize(("text", "expected"), [("30s", 30), ("10min", 600), ("1h30min", 5400), ("2 h", 7200), ("1.5h", 5400)])
def test_durations(text, expected):
    assert seconds(text) == expected


@pytest.mark.parametrize("text", ["", "10", "ten minutes", "5 parsecs", "1h oops"])
def test_unreadable_durations(text):
    with pytest.raises(ScenarioError):
        seconds(text)


def test_values():
    assert plain(True) == "on"
    assert same("90.0", 90)
    assert not same("unavailable", 90)


@pytest.mark.parametrize("text", [
    "scenario: x\nstart: 2026-01-01 00:00:00\nsteps: [{explode: all}]",
    "scenario: x\nstart: 2026-01-01 00:00:00\nstep: []\nsteps: []",
    "scenario: x"])
def test_bad_files_are_refused(tmp_path, text):
    path = tmp_path / "s.yaml"
    path.write_text(text)
    with pytest.raises(ScenarioError):
        load(path)


def test_schema_knows_every_step_and_the_examples_follow_it():
    jsonschema = pytest.importorskip("jsonschema")
    from crashtest import schema
    assert set(schema.STEPS) == STEPS
    assert set(schema.schema()["oneOf"][0]["properties"]) == KEYS
    for path in Path(__file__).parent.parent.glob("examples/**/scenarios/*.yaml"):
        jsonschema.validate(yaml.safe_load(path.read_text()), schema.schema())
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({"scenario": "x", "start": "x", "steps": [{"explode": 1}]}, schema.schema())


@pytest.mark.parametrize("step", [
    "event: {data: {}}", "event: x", "event: {type: x, data: 1}", "mqtt: {payload: 1}", "set: sensor.x", "set:", "lose: 3",
    "lose: [1]", "expect: [a]", "expect_called: {entity_id: light.x}", "expect_called:", "respond: {a.b: 1}", "device: x"])
def test_steps_that_cannot_be_played_are_told_when_reading(tmp_path, step):
    path = tmp_path / "s.yaml"
    path.write_text(f"scenario: x\nstart: 2026-01-01 00:00:00\nsteps: [{{{step}}}]" if step.endswith(":") else
                    f"scenario: x\nstart: 2026-01-01 00:00:00\nsteps:\n- {step}\n")
    with pytest.raises(ScenarioError, match=step.split(":")[0]):
        load(path)


@pytest.mark.parametrize("more", ["given: [a]", "respond: {a.b: 1}", "react: [{when: {a.b: 1}}]", "react: x"])
def test_the_rest_of_a_scenario_too(tmp_path, more):
    path = tmp_path / "s.yaml"
    path.write_text(f"scenario: x\nstart: 2026-01-01 00:00:00\nsteps: []\n{more}\n")
    with pytest.raises(ScenarioError, match=more.split(":")[0]):
        load(path)


def test_one_bad_file_does_not_cost_the_others(home, tmp_path, capsys):
    pytest.importorskip("homeassistant")
    from crashtest.cli import main
    folder, out = home("automation: []\ninput_boolean: {a: {initial: true}}").folder, tmp_path / "out"
    stories = tmp_path / "stories"
    stories.mkdir()
    good = "scenario: good\nstart: 2026-01-01 00:00:00\nsteps: [{expect: {input_boolean.a: 'on'}}]"
    (stories / "a.yaml").write_text("scenario: [")
    (stories / "b.yaml").write_text("scenario: bad\nstart: 2026-01-01 00:00:00\nsteps: [{event: {data: {}}}]")
    (stories / "c.yaml").write_text(good)
    (stories / "d.yaml").write_text(good.replace("2026-01-01 00:00:00", "someday"))
    assert main(["run", str(folder), str(stories), "--report", str(out)]) == 1
    assert "1/4 scenarios passed" in capsys.readouterr().out
    assert 'errors="3"' in (out / "junit.xml").read_text() and "`event` needs" in (out / "summary.md").read_text()
    with pytest.raises(SystemExit, match="b.yaml"):
        main(["chaos", str(folder), str(stories / "b.yaml")])
