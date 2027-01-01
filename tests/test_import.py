"""`crashtest import`, against a real Home Assistant that listens on this machine."""
import json
import subprocess
import sys
import textwrap

import pytest

from crashtest import assume
from crashtest.cli import main
from crashtest.export import export

pytest.importorskip("homeassistant")
SERVER = textwrap.dedent('''
    import asyncio, json, socket, sys
    from datetime import timedelta
    from crashtest.engine import compat
    from homeassistant.components.sensor import SensorEntity
    from homeassistant.helpers import area_registry, device_registry, entity_registry
    from homeassistant.setup import async_setup_component

    class Power(SensorEntity):
        _attr_should_poll, _attr_unique_id, _attr_name = False, "secret-unique-id", "Plug A8:03:2A:B1:23:45"
        _attr_native_unit_of_measurement, _attr_device_class, _attr_native_value = "W", "power", 42

    async def main():
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        hass = await compat.create(sys.argv[1], "Europe/Paris")
        for domain, config in (("http", {"server_host": ["127.0.0.1"], "server_port": port}), ("websocket_api", {}),
                               ("config", {}), ("input_boolean", {}), ("sensor", {})):
            assert await async_setup_component(hass, domain, {domain: config}), domain
        await compat.add_entities(hass, "sensor", [Power()])
        hass.states.async_set("person.me", "home", {"latitude": 1.5, "user_id": "private-user"})
        hass.states.async_set("group.ping_10_0_0_32", "seen 192.168.1.20", {"entity_id": ["sensor.plug_a8_03_2a_b1_23_45"],
                                                                     "ip_address": "10.0.0.9", "via": "10.0.0.8"})
        room = area_registry.async_get(hass).async_create("Cellar")
        entity_registry.async_get(hass).async_update_entity("sensor.plug_a8_03_2a_b1_23_45", area_id=room.id)
        await hass.async_start()
        user = await hass.auth.async_create_system_user("test", group_ids=["system-admin"])
        token = await hass.auth.async_create_refresh_token(user)
        print(json.dumps({"port": port, "token": hass.auth.async_create_access_token(token)}), flush=True)
        await asyncio.sleep(120)
    asyncio.run(main())
''')


@pytest.fixture
def real(tmp_path):
    (tmp_path / "ha/.storage").mkdir(parents=True)
    (tmp_path / "ha/.storage/input_boolean").write_text(json.dumps(
        {"version": 1, "key": "input_boolean", "data": {"items": [{"id": "guests", "name": "Guests"}]}}))
    server = subprocess.Popen([sys.executable, "-c", SERVER, str(tmp_path / "ha")], stdout=subprocess.PIPE, text=True)
    yield json.loads(server.stdout.readline())
    server.kill()
    server.wait()


def test_devices_and_states_of_a_running_home(real, home, tmp_path, monkeypatch, capsys):
    folder = home("automation: [{id: a, alias: A, triggers: [{trigger: state, entity_id: sensor.x}], actions: []}]").folder
    url, out = f"http://127.0.0.1:{real['port']}", tmp_path / "out"
    monkeypatch.setenv("HA_TOKEN", "wrong")
    with pytest.raises(SystemExit, match="refuses this token"):
        main(["import", url, "-o", str(out), "--config", str(folder)])
    monkeypatch.setenv("HA_TOKEN", real["token"])
    assert main(["import", url, "-o", str(out), "--config", str(folder)]) == 0
    devices, states = (json.loads((out / f"{n}.json").read_text()) for n in ("devices", "states"))
    assert devices["entities"]["sensor.plug_address_1"] == {
        "name": "Plug address 1", "platform": "sensor", "area": "cellar", "device_class": "power", "unit": "W"}
    assert devices["areas"] == {"cellar": "Cellar"} and devices["time_zone"] == "Europe/Paris"
    assert devices["helpers"] == {"input_boolean": {"guests": {"name": "Guests"}}}
    assert states["states"]["sensor.plug_address_1"] == {"state": "42"}
    assert states["states"]["person.me"] == {"state": "home"}
    assert states["states"]["group.ping_address_2"]["attributes"]["entity_id"] == ["sensor.plug_address_1"]
    for private in ("10.0.0", "10_0_0", "192.168", "a8:03", "a8_03", "secret-unique-id", "private-user", "1.5"):
        assert private not in json.dumps([devices, states]).lower()
    # Dropped next to the config, both are used.
    (folder / "crashtest").mkdir()
    for path in out.iterdir():
        path.rename(folder / "crashtest" / path.name)
    found = export(folder)
    assert found["dummies"]["sensor.plug_address_1"]["state"] == "42" and found["missing"] == ["sensor.x"]


def test_no_home_there(monkeypatch, tmp_path):
    monkeypatch.setenv("HA_TOKEN", "t")
    with pytest.raises(SystemExit, match="cannot talk to"):
        main(["import", "http://127.0.0.1:1", "-o", str(tmp_path / "out")])
    assert not (tmp_path / "out").exists()


def test_assumed_states_never_replace_real_ones():
    home = {"dummies": {"sensor.a": {"device_class": "temperature", "unit": "°C"}, "sensor.b": {"unit": "W", "state": "7"},
                        "sensor.c": {}, "select.d": {"capabilities": {"options": ["eco"]}}, "sensor.e": {"device_class": "timestamp"}}}
    filled, count = assume.fill(home, "2026-01-10 12:00:00")
    assert {e: s.get("state") for e, s in filled["dummies"].items()} == {
        "sensor.a": 20, "sensor.b": "7", "sensor.c": None, "select.d": "eco", "sensor.e": "2026-01-10T12:00:00+00:00"}
    assert count == 3 and "state" not in home["dummies"]["sensor.a"]


@pytest.mark.parametrize("command", [["states"], ["import"], ["day", "--start", "2026-01-01T00:00:00+00:00"]])
def test_the_token_never_follows_a_redirection(command, monkeypatch, tmp_path):
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from threading import Thread
    asked = []

    class Elsewhere(BaseHTTPRequestHandler):
        def do_GET(self):
            asked.append(self.path)
            self.send_error(404)

        def log_message(self, *_):
            pass

    class Here(Elsewhere):
        def do_GET(self):
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{elsewhere.server_port}/x")
            self.end_headers()
    here, elsewhere = HTTPServer(("127.0.0.1", 0), Here), HTTPServer(("127.0.0.1", 0), Elsewhere)
    for server in (here, elsewhere):
        Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("HA_TOKEN", "t")
    try:
        with pytest.raises(SystemExit, match="The token was not sent there"):
            main([command[0], f"http://127.0.0.1:{here.server_port}", *command[1:], "-o", str(tmp_path / "out")])
    finally:
        for server in (here, elsewhere):
            server.shutdown()
            server.server_close()
    assert asked == []
