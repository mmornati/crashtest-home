import pytest

from crashtest.scenario import ScenarioError, load, plain, same, seconds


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
