"""Maple House, the invented home that people try first: its bugs are the ones its README tells."""
import pytest

from crashtest.cli import demo_home, main
from crashtest.export import export

pytest.importorskip("homeassistant")
from crashtest.check import check  # noqa: E402
from crashtest.scenario import load  # noqa: E402


def test_its_three_bugs_are_found_and_nothing_else():
    scenarios = [s for f in sorted((demo_home() / "crashtest/scenarios").glob("*.yaml")) for s in load(f)]
    result = check(export(demo_home()), "2026-06-15 12:00:00", None, scenarios, jobs=4)
    found = {(f["kind"], f["subject"]) for f in result["findings"]}
    assert {k for k, _ in found} == {"missing", "scenario", "breaks"}, found
    assert ("missing", "binary_sensor.garage_door") in found
    assert ("scenario", "The meter drops out for a minute, the dehumidifier comes back") in found
    assert result["scenarios"] == {"total": 8, "passed": 7}


def test_a_copy_to_change(tmp_path, capsys):
    assert main(["demo", "--copy", str(tmp_path / "mine")]) == 0
    assert (tmp_path / "mine/crashtest/devices.json").is_file() and (tmp_path / "mine/.github/workflows").is_dir()
    with pytest.raises(SystemExit, match="already there"):
        main(["demo", "--copy", str(tmp_path / "mine")])
