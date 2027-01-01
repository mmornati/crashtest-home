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
        "name": "Mode", "platform": "zha", "area": "a1", "device": "d1", "capabilities": {"options": ["eco", "boost"]}}}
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


def test_addresses_in_names_are_taken_out(home):
    """Integrations put them in names and entity ids, where a list of allowed fields does not see them."""
    ids = ["sensor.0x00158d0001a2b3c4_power", "switch.plug_a8_03_2a_b1_23_45", "sensor.shelly_b12345_power",
           "binary_sensor.ping_10_0_0_32", "sensor.0x00158d0001ffffff_used", "sensor.room_2026_12_24_10"]
    names = {ids[0]: "0x00158d0001a2b3c4 Power", ids[1]: "Plug A8:03:2A:B1:23:45", ids[3]: "Ping 192.168.1.20",
             ids[2]: "me@example.org", ids[5]: "From 12:30:00 to 2026-12-24"}
    registry = {"data": {"entities": [{"entity_id": e, "id": f"{n:032x}", "original_name": names.get(e), "device_id": "d1"}
                                      for n, e in enumerate(ids)]}}
    device = {"id": "d1", "name": "shelly-B12345", "serial_number": "SN998877",
              "connections": [["mac", "a8:03:2a:b1:23:45"]], "identifiers": [["mqtt", "zigbee2mqtt_0x00158d0001a2b3c4"]]}
    other = {"id": "d2", "name": "Box SN998877 fe80::1ff:fe23:4567:890a", "connections": [], "identifiers": []}
    folder = home("automation: !include a.yaml\n", {
        **STORAGE, ".storage/core.entity_registry": json.dumps(registry),
        ".storage/core.device_registry": json.dumps({"data": {"devices": [device, other]}}),
        "a.yaml": "[{id: a, triggers: [{trigger: state, entity_id: sensor.0x00158d0001ffffff_used}], actions: []}]"}).folder
    kept = set()
    found = devices.read(folder, kept)
    assert kept == {ids[4]}  # the config names it: renaming would lose it
    assert len(found["entities"]) == len(ids) and {ids[4], ids[5]} <= set(found["entities"])
    text = json.dumps(found).lower()
    for private in ("a2b3c4", "a8:03", "a8_03", "b12345", "10_0_0_32", "192.168", "example.org", "998877", "fe80", "890a"):
        assert private not in text
    assert found["entities"][ids[5]]["name"] == names[ids[5]]
    plug, shelly = (next(e for e in found["entities"] if w in e) for w in ("plug", "shelly"))
    assert plug.split("address_")[1] == shelly.split("address_")[1].split("_")[0]  # one device, one number
    assert set(found["ids"].values()) == set(found["entities"])


def test_addresses_are_found_however_they_are_written():
    clean = devices.Cleaner([{"serial_number": "AB-1234/x9"}]).text
    for text in ("ping_192.168.1.20", "192.168.1.20_ch1", "Meter AB-1234/X9", "sensor.meter_ab_1234_x9_power", "ab1234x9"):
        assert "address" in clean(text) and not any(p in clean(text).lower() for p in ("192", "1234"))
    assert clean("button.jo_doe_gmail_com_snapshot") == "button.address_3_snapshot"
    for text in ("switch.free_wifi", "Version 2026.12.4", "1.2.3", "sensor.room_2026_12_24_10", "From 12:30:00", "decade facade"):
        assert clean(text) == text


def test_names_are_the_ones_people_see():
    assert devices.full_name({"original_name": "Power", "has_entity_name": True}, "Cellar plug") == "Cellar plug Power"
    assert devices.full_name({"original_name": None, "has_entity_name": True}, "Cellar plug") == "Cellar plug"
    assert devices.full_name({"original_name": "Cellar plug Power"}, "Cellar plug") == "Cellar plug Power"
    assert devices.full_name({"name": "Mine", "original_name": "Power", "has_entity_name": True}, "Cellar plug") == "Mine"


def test_no_way_round_to_the_secrets(home, tmp_path):
    (tmp_path / "outside.jinja").write_text("hunter2")
    folder = home("""
script: !include secrets.yaml
scene: !include more/secrets.yaml
group: !include innocent.yaml
timer: !include .storage/auth
counter: !include .STORAGE/auth
schedule: !include Secrets.YAML
input_button: !include linked/.storage/auth
input_number: !include ſecrets.yaml
input_text: {a: {name: fine}}
""", {name: "x: {name: hunter2}" for name in ("secrets.yaml", "more/secrets.yaml", ".storage/auth", "plain/auth")}).folder
    (folder / "linked").mkdir()
    (folder / "linked/.storage").symlink_to("../plain")
    for place in ("custom_templates", "blueprints/automation"):
        (folder / place).mkdir(parents=True)
    (folder / "innocent.yaml").symlink_to("secrets.yaml")
    (folder / "custom_templates/a.jinja").symlink_to("../secrets.yaml")
    (folder / "custom_templates/b.jinja").symlink_to(tmp_path / "outside.jinja")
    (folder / "custom_templates/good.jinja").write_text("{{ 1 }}")
    (folder / "blueprints/automation/secrets.yaml").write_text("x: hunter2")
    snapshot = export(folder)
    assert "hunter2" not in json.dumps(snapshot) and len(snapshot["warnings"]) == 11
    assert set(snapshot["files"]) == {"custom_templates/good.jinja"} and snapshot["logic"]["input_text"]
