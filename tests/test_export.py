import json

import pytest

from crashtest import devices
from crashtest.cli import main
from crashtest.export import export

REGISTRY = {"data": {"entities": [
    {"entity_id": "select.mode", "original_name": "Mode", "platform": "zha", "unique_id": "00:11:22:33", "device_id": "d1",
     "config_entry_id": "SECRET-ENTRY", "disabled_by": None, "capabilities": {"options": ["eco", "boost"], "token": "abc"}},
    {"entity_id": "sensor.off", "disabled_by": "user"}]}}
STORAGE = {
    ".storage/core.entity_registry": json.dumps(REGISTRY),
    ".storage/core.device_registry": json.dumps({"data": {"devices": [{"id": "d1", "area_id": "a1"}]}}),
    ".storage/core.area_registry": json.dumps({"data": {"areas": [{"id": "a1", "name": "Cellar"}]}}),
    ".storage/core.config": json.dumps({"data": {"time_zone": "Europe/Paris", "latitude": 12.345678}}),
    ".storage/input_boolean": json.dumps({"data": {"items": [{"id": "guests", "name": "Guests"}]}}),
    ".storage/input_text": json.dumps({"data": {"items": [{"id": "code", "name": "Code", "initial": "hunter2"}]}}),
}


def test_secrets_stay_out_and_packages_merge(home):
    folder = home("""
homeassistant: {packages: !include_dir_named packages}
automation: !include automations.yaml
rest_command: {x: {url: !secret url}}
script: {a: {sequence: [{action: notify.me, data: {message: !secret url}}]}}
""", {"automations.yaml": "- {id: one, triggers: [], actions: []}\n",
      "packages/p.yaml": "automation:\n- {id: two, triggers: [], actions: []}\nscript: {b: {sequence: []}}\n",
      "secrets.yaml": "url: https://real.secret\n"}).folder
    snapshot = export(folder)
    assert [a["id"] for a in snapshot["logic"]["automation"]] == ["one", "two"]
    assert set(snapshot["logic"]["script"]) == {"a", "b"}
    assert "real.secret" not in json.dumps(snapshot)
    assert "SECRET:url" in json.dumps(snapshot)


def test_includes_cannot_leave_the_config_directory(home, tmp_path):
    (tmp_path / "outside.yaml").write_text("a: 1")
    folder = home("script: !include ../outside.yaml\n").folder
    snapshot = export(folder)
    assert snapshot["logic"].get("script") is None
    assert "outside the config directory" in snapshot["warnings"][0]


def test_devices_keeps_only_what_is_needed(home):
    folder = home("{}", STORAGE).folder
    found = devices.read(folder)
    assert found["entities"] == {"select.mode": {
        "name": "Mode", "platform": "zha", "area": "a1", "capabilities": {"options": ["eco", "boost"]}}}
    assert found["areas"] == {"a1": "Cellar"}
    assert found["helpers"]["input_boolean"] == {"guests": {"name": "Guests"}}
    for private in ("00:11:22", "SECRET-ENTRY", "abc", "12.345", "hunter2"):
        assert private not in json.dumps(found)


def test_committed_devices_file_replaces_storage(home, tmp_path):
    folder = home("{}", STORAGE).folder
    live = export(folder)
    assert main(["devices", str(folder), "-o", str(tmp_path / "devices.json")]) == 0
    other = tmp_path / "clone"
    (other / "crashtest").mkdir(parents=True)
    (other / "configuration.yaml").write_text("{}")
    (tmp_path / "devices.json").rename(other / "crashtest" / "devices.json")
    assert export(other) == live


def test_never_writes_in_the_config_directory(home):
    folder = home("{}", STORAGE).folder
    for command in ("export", "devices"):
        with pytest.raises(SystemExit, match="refusing"):
            main([command, str(folder), "-o", str(folder / "x.json")])
