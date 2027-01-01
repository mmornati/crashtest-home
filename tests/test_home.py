"""What a whole home needs: MQTT, calendars, areas, device triggers, answers."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from xml.etree import ElementTree as ET

import pytest
from conftest import verdicts

from crashtest import states
from crashtest.cli import main
from crashtest.export import export
from crashtest.report import junit, markdown

pytest.importorskip("homeassistant")


def test_mqtt_trigger_and_loopback(home):
    run = home("""
automation:
- id: button
  alias: Button
  triggers: [{trigger: mqtt, topic: zigbee2mqtt/+/action, payload: double, value_template: "{{ value_json.action }}"}]
  actions:
  - {action: switch.turn_on, target: {entity_id: switch.x}}
  - {action: mqtt.publish, data: {topic: other/a, payload: "hello {{ trigger.payload_json.n }}"}}
- {id: other, alias: Other, triggers: [{trigger: mqtt, topic: "other/#"}], actions: [{action: notify.me, data: {message: "{{ trigger.payload }}"}}]}
""")("""
- mqtt: {topic: zigbee2mqtt/b/action, payload: {action: single}}
- expect: {switch.x: off}
- mqtt: {topic: zigbee2mqtt/b/action, payload: {action: double, n: 7}}
- expect: {switch.x: on}
- expect_called: {action: notify.me, message: hello 7}
""")
    assert verdicts(run) == [True] * 3


def test_calendar(home):
    run = home("""
automation: [{id: c, alias: C, triggers: [{trigger: calendar, event: start, entity_id: calendar.k}], actions: [{action: notify.me, data: {message: "{{ trigger.calendar_event.summary }}"}}]}]
""")("""
- expect: {calendar.k: off}
- wait: 2h
- expect: {calendar.k: on}
- expect_called: {action: notify.me, message: Holidays}
""", given={"calendar.k": [{"summary": "Holidays", "start": "2026-01-10 19:30:00", "end": "2026-01-11 19:30:00"}]})
    assert verdicts(run) == [True] * 3


def test_answers_failures_and_delays(home):
    run = home("""
automation:
- id: a
  alias: A
  triggers: [{trigger: event, event_type: go}]
  actions:
  - {action: ai.ask, data: {q: hi}, response_variable: r, continue_on_error: true}
  - {action: notify.me, data: {message: "{{ r.answer if r is defined else 'nothing' }}"}}
""")("""
- event: {type: go}
- expect_called: {action: notify.me, message: "42", times: 1}
- respond: {ai.ask: {fail: down}}
- event: {type: go}
- expect_called: {action: notify.me, message: nothing}
- respond: {ai.ask: {answer: slow, after: 10min}}
- event: {type: go}
- expect_not_called: {action: notify.me, message: slow}
- wait: 11min
- expect_called: {action: notify.me, message: slow}
""", respond={"ai.ask": {"answer": "42"}})
    assert verdicts(run) == [True] * 4


def test_react_ties_a_sensor_to_its_plug(home):
    run = home("automation: []")("[{set: {switch.p: off}}, {expect: {sensor.w: 0}}]",
                                 given={"switch.p": "on", "sensor.w": 300},
                                 react=[{"when": {"switch.p": False}, "set": {"sensor.w": 0}}])
    assert verdicts(run) == [True]


def test_plain_domains_follow_well_known_services(home):
    run = home("""
automation: [{id: a, alias: A, triggers: [{trigger: event, event_type: go}], actions: [
  {action: vacuum.start, target: {entity_id: vacuum.v}}, {action: lock.lock, target: {entity_id: lock.l}},
  {action: fan.set_percentage, target: {entity_id: fan.f}, data: {percentage: 40}}]}]
""")("[{event: {type: go}}, {expect: {vacuum.v: cleaning, lock.l: locked}}, {expect_template: {\"{{ state_attr('fan.f', 'percentage') }}\": 40}}]")
    assert verdicts(run) == [True] * 3


def test_attributes_and_comparisons(home):
    run = home("template: [{sensor: [{name: t, default_entity_id: sensor.t, state: \"{{ state_attr('climate.c', 'current_temperature') }}\"}]}]")("""
- expect: {sensor.t: 17.5, climate.c: heat}
- expect: {sensor.t: "> 17"}
- expect: {sensor.t: "10..20"}
- expect: {climate.c: not off}
- expect: {sensor.t: "> 18"}
""", given={"climate.c": {"state": "heat", "current_temperature": 17.5}})
    assert verdicts(run) == [True] * 5 + [False]


DEVICES = {".storage/core.entity_registry": json.dumps({"data": {"entities": [
    {"entity_id": "light.lamp", "id": "e1", "area_id": "salon", "platform": "hue"},
    {"entity_id": "sensor.t", "id": "e2", "platform": "zha"}]}}),
    ".storage/core.area_registry": json.dumps({"data": {"areas": [{"id": "salon", "name": "Salon"}]}}),
    ".storage/core.device_registry": json.dumps({"data": {"devices": [{"id": "d1", "name": "Remote"}]}})}


def test_areas_and_device_triggers(home):
    run = home("""
automation:
- id: a
  alias: A
  triggers:
  - {trigger: device, device_id: d1, domain: zha, type: remote_button_double_press, subtype: turn_on}
  actions: [{action: light.turn_on, target: {area_id: salon}}]
- id: b
  alias: B
  triggers: [{trigger: device, device_id: d1, domain: light, entity_id: e1, type: turned_on}]
  conditions: [{condition: device, device_id: d1, domain: sensor, entity_id: e2, type: is_temperature, above: 10}]
  actions: [{device_id: d1, domain: light, entity_id: e1, type: turn_off}, {action: notify.me}]
""", DEVICES)("""
- device: {device_id: d1, type: remote_button_short_press, subtype: turn_on}
- expect_not_called: light.turn_on
- device: {device_id: d1, type: remote_button_double_press, subtype: turn_on}
- expect_called: light.turn_on
- expect_called: notify.me
- expect: {light.lamp: off}
""", given={"sensor.t": 20})
    assert verdicts(run) == [True] * 4


def test_states_file(home, tmp_path, monkeypatch):
    live = [{"entity_id": "sensor.t", "state": "21", "attributes": {"battery": 80, "friendly_name": "T"}},
            {"entity_id": "person.me", "state": "home", "attributes": {"latitude": 1.234567, "source": "phone"}}]
    asked = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            asked.append((self.path, self.headers["Authorization"]))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(live).encode())

        def log_message(self, *args):
            pass
    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("HA_TOKEN", "tok")
    out = tmp_path / "states.json"
    assert main(["states", f"http://127.0.0.1:{server.server_port}", "-o", str(out)]) == 0
    server.shutdown()
    assert asked == [("/api/states", "Bearer tok")]
    assert "1.234567" not in out.read_text() and "tok" not in out.read_text()
    config = "automation: [{id: a, alias: A, triggers: [{trigger: state, entity_id: [sensor.t, person.me]}], actions: []}]"
    run = home(config, {"crashtest/states.json": out.read_text()})(
        "[{expect: {sensor.t: 21, person.me: home}}, {expect_template: {\"{{ state_attr('sensor.t', 'battery') }}\": 80}}]")
    assert verdicts(run) == [True] * 3


def test_states_are_cleaned():
    assert states.clean([{"entity_id": "camera.x", "state": "idle", "attributes": {"access_token": "s"}}]) == {
        "format": 1, "states": {"camera.x": {"state": "idle"}}}


def test_reports(home):
    run = home("automation: []")("[{expect: {sensor.x: '<b>|\\u0007'}}]")
    run.update(file="f.yaml", seconds=1.0)
    text = markdown.render([run], "2026.12.4")
    assert "0/1 scenarios passed" in text and "<b>" not in text and "\\|" in text
    assert ET.fromstring(junit.render([run])).get("failures") == "1"


def test_export_is_plain_json(home):
    folder = home("automation: [{id: a, alias: A, triggers: [{trigger: time, at: 08:00:00}], actions: []}]").folder
    json.dumps(export(folder), default=str)


def test_a_cover_on_its_way(home):
    run = home(
        {"automation": [{"id": "a", "alias": "A", "triggers": [{"trigger": "state", "entity_id": "cover.c", "to": "closing"}],
                         "actions": [{"action": "notify.me", "data": {"message": "x"}}]}]})(
        "[{set: {cover.c: closing}}, {expect_called: notify.me}, {expect: {cover.c: closing}}, {set: {cover.c: closed}}, {expect: {cover.c: closed}}]",
        given={"cover.c": "open"})
    assert verdicts(run) == [True] * 3


def test_frozen_devices_keep_saying_the_same(home):
    run = home({"automation": []})("""
- freeze: [sensor.t, switch.s, fan.f]
- set: {sensor.t: 30, switch.s: on, fan.f: on}
- expect: {sensor.t: 20, switch.s: off, fan.f: off}
- unfreeze: [sensor.t, switch.s, fan.f]
- expect: {sensor.t: 30, switch.s: on, fan.f: on}
- freeze: sensor.t
- lose: sensor.t
- expect: {sensor.t: unavailable}
- restore: sensor.t
- expect: {sensor.t: 30}
""", given={"sensor.t": 20, "switch.s": "off", "fan.f": "off"})
    assert verdicts(run) == [True] * 8


def test_a_whole_network_is_lost(home):
    known = {"format": 1, "time_zone": None, "areas": {}, "helpers": {}, "entities": {
        "switch.a": {"platform": "mqtt"}, "sensor.b": {"platform": "mqtt"}, "switch.c": {"platform": "hue"}}}
    play = home({"automation": []}, {"crashtest/devices.json": json.dumps(known)})
    run = play("""
- lose: {network: mqtt}
- expect: {switch.a: unavailable, sensor.b: unavailable, switch.c: off}
- restore: {network: mqtt}
- expect: {switch.a: off}
""")
    assert verdicts(run) == [True] * 4
    assert "no device on 'zwave'" in play("[{lose: {network: zwave}}]")["error"]
    assert "unreadable" in play("[{lose: {room: cellar}}]")["error"]


def test_somebody_is_home_unless_told_otherwise(home):
    light = {"automation": [{"id": "a", "alias": "A", "triggers": [{"trigger": "event", "event_type": "x"}],
                             "conditions": [{"condition": "numeric_state", "entity_id": "zone.home", "above": 0}],
                             "actions": [{"action": "light.turn_on", "target": {"entity_id": "light.l"}}]}]}
    run = home(light)("""
- event: {type: x}
- expect: {light.l: on}
- set: {light.l: off, zone.home: 0}
- event: {type: x}
- expect: {light.l: off}
""")
    assert verdicts(run) == [True, True]
