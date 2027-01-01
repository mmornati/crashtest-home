"""Tiny homes in the real Home Assistant core. Each feature is also seen failing."""
import json
import socket
import time
from contextlib import suppress

import pytest
from conftest import verdicts

from crashtest.engine.clock import VirtualLoop
from crashtest.report.terminal import render

pytest.importorskip("homeassistant")

HEATER = """
automation:
- id: cold
  alias: Cold
  triggers: [{trigger: numeric_state, entity_id: sensor.temp, below: 18, for: "00:10:00"}]
  actions: [{action: switch.turn_on, target: {entity_id: switch.heater}}]
- id: told
  alias: Tell
  triggers: [{trigger: state, entity_id: switch.heater, to: "on"}]
  actions: [{action: notify.phone, data: {message: Heating}}]
"""


def test_delays_are_exact(home):
    run = home(HEATER)("""
- set: {sensor.temp: 15}
- wait: 599s
- expect: {switch.heater: off}
- wait: 2s
- expect: {switch.heater: on}
- expect_called: {action: notify.phone, message: heating}
""", given={"sensor.temp": 21})
    assert verdicts(run) == [True, True, True]
    assert run["ok"]


def test_it_never_opens_a_port(home):
    """Else homes played at the same time refuse each other, or the real one next door."""
    with socket.socket(socket.AF_INET6) as busy:
        with suppress(OSError):  # somebody else has it: as good
            busy.bind(("::", 8123))
            busy.listen()
        run = home(HEATER)("[{expect: {switch.heater: off}}]", given={"switch.heater": "off"})
    assert run["ok"] and run["home"]["failed"] == []


def test_a_refused_automation_is_shown(home):
    run = home("automation: [{id: true, alias: Broken, triggers: [], actions: []}]")("[{expect: {sensor.x: 1}}]")
    assert "Broken" in render(run, 0)


def test_a_wrong_expectation_fails(home):
    run = home(HEATER)("""
- set: {sensor.temp: 15}
- wait: 5min
- expect: {switch.heater: on}
- expect_called: notify.phone
- expect_not_called: notify.phone
""", given={"sensor.temp": 21})
    assert verdicts(run) == [False, False, True]
    assert not run["ok"]


def test_no_check_is_not_a_success(home):
    assert not home(HEATER)("[{wait: 1min}]")["ok"]


def test_the_cause_of_a_notification_is_the_sensor(home):
    run = home(HEATER)("[{set: {sensor.temp: 15}}, {wait: 11min}, {expect_called: notify.phone}]",
                       given={"sensor.temp": 21})
    events = run["events"]
    event = next(e for e in events if e.get("action") == "notify.phone")
    chain = []
    while event:
        chain.append(event.get("action") or event.get("name") or event["entity_id"])
        event = events[event["cause"]] if "cause" in event else None
    assert chain == ["notify.phone", "Tell", "Cold", "sensor.temp"]


def test_lost_and_back(home):
    run = home("""
template: [{sensor: [{name: double, default_entity_id: sensor.double, state: "{{ states('sensor.a') | float(-1) * 2 }}"}]}]
""")("""
- expect: {sensor.double: 14}
- lose: sensor.a
- expect: {sensor.a: unavailable, sensor.double: -2}
- restore: sensor.a
- expect: {sensor.a: 7, sensor.double: 14}
""", given={"sensor.a": 7})
    assert verdicts(run) == [True] * 5


def test_clock_change_in_spring(home):
    """2026-03-29, Paris: 02:00 becomes 03:00."""
    run = home("""
automation: [{id: a, alias: A, triggers: [{trigger: time, at: "03:30:00"}], actions: [{action: switch.turn_on, target: {entity_id: switch.x}}]}]
""")("[{wait: 31min}, {expect: {switch.x: off}}, {wait: 2min}, {expect: {switch.x: on}}]", start="2026-03-29 01:58:00")
    assert verdicts(run) == [True, True]


def test_a_typo_in_an_action_is_an_error_not_a_stub(home):
    run = home("""
automation: [{id: a, alias: A, triggers: [{trigger: event, event_type: go}], actions: [{action: light.trun_on, target: {entity_id: light.x}}]}]
""")("[{event: {type: go}}, {expect_not_called: light.trun_on}]")
    assert verdicts(run) == [True]
    assert any("light.trun_on not found" in e.get("text", "") for e in run["events"])


def test_every_kind_of_dummy_obeys(home):
    calls = {
        "light.turn_on": ("light.l", {"brightness": 100}), "cover.open_cover": ("cover.c", {}),
        "climate.set_hvac_mode": ("climate.t", {"hvac_mode": "heat"}), "climate.set_preset_mode": ("climate.t", {"preset_mode": "away"}),
        "number.set_value": ("number.n", {"value": 4}), "select.select_option": ("select.s", {"option": "eco"})}
    actions = [{"action": a, "target": {"entity_id": e}, "data": d} for a, (e, d) in calls.items()]
    run = home({"automation": [{"id": "a", "alias": "A", "triggers": [{"trigger": "event", "event_type": "go"}], "actions": actions}]})(
        "[{event: {type: go}}, {expect: {light.l: on, cover.c: open, climate.t: heat, number.n: 4, select.s: eco}}]")
    assert verdicts(run) == [True] * 5
    assert not [e for e in run["events"] if e["kind"] == "log" and e["level"] == "error"]


def test_helpers_are_set_without_counting_as_calls(home):
    run = home("input_number: {n: {min: 0, max: 9}}\ninput_boolean: {b: {}}")("""
- set: {input_number.n: 3, input_boolean.b: on}
- expect: {input_number.n: 3, input_boolean.b: on}
- expect_not_called: input_number.set_value
""")
    assert verdicts(run) == [True] * 3


def test_computed_entities_cannot_be_faked(home):
    run = home("template: [{sensor: [{name: t, default_entity_id: sensor.t, state: '1'}]}]")("[{set: {sensor.t: 2}}]")
    assert "not a dummy" in run["error"]


def test_an_endless_loop_is_reported(home):
    run = home("""
automation:
- {id: a, alias: A, mode: parallel, triggers: [{trigger: event, event_type: ping}], actions: [{event: pong}]}
- {id: b, alias: B, mode: parallel, triggers: [{trigger: event, event_type: pong}], actions: [{event: ping}]}
""")("[{event: {type: ping}}, {expect: {sensor.x: 1}}]")
    assert not run["ok"]
    assert "never settles" in run["error"]


def test_a_wait_that_ends_when_a_sample_is_forgotten(home):
    """At that very instant it is not too old yet: the sensor asks again, and time has to pass."""
    run = home("""
sensor:
- {platform: statistics, name: Hot, entity_id: sensor.temp, state_characteristic: value_max, max_age: {minutes: 20}}
""")("""
- set: {sensor.temp: 30}
- wait: 10min
- set: {sensor.temp: 20}
- expect: {sensor.hot: 30}
- wait: 10min
- expect: {sensor.hot: 20}
- wait: 5min
- expect: {sensor.hot: 20}
""", given={"sensor.temp": 15})
    assert verdicts(run) == [True, True, True]
    assert run["steps"][-1]["time"][11:19] == "18:25:00"


def test_a_wait_as_long_as_the_delay_reaches_it(home):
    run = home(HEATER)("""
- wait: 10min
- set: {sensor.temp: 15}
- wait: 5min
- wait: 5min
- expect: {switch.heater: on}
""", given={"sensor.temp": 21})
    assert verdicts(run) == [True]


def test_same_input_same_run(home):
    play = home(HEATER + """
- {id: tick, alias: Tick, triggers: [{trigger: time_pattern, minutes: /5}], actions: [{action: notify.tick}]}
sensor:
- {platform: min_max, name: mean, type: mean, entity_ids: [sensor.a, sensor.b]}
- {platform: statistics, name: stat, entity_id: sensor.a, state_characteristic: mean, sampling_size: 5}
""")
    steps = "[{set: {sensor.temp: 15}}, {wait: 1h}, {expect: {switch.heater: on}}]"
    first, second = play(steps), play(steps)
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)
    assert "PASS" in render(first, 0)


def test_timers_of_the_same_instant_keep_their_order():
    """Whatever else is waiting: plain asyncio shuffles them, differently on each machine."""
    for others in range(0, 40, 3):
        loop, ran = VirtualLoop(), []
        for n in range(others):
            loop.call_later(1 + n * 37 % 11, lambda: None)
        for n in range(20):
            loop.call_later(5, ran.append, n)
        loop.virtual += 100
        loop.call_soon(loop.stop)
        loop.run_forever()
        loop.close()
        assert ran == list(range(20))


def test_a_thread_never_overtakes_the_loop():
    """HA's threads fill caches the loop reads: how fast they are must not show."""
    loop, done = VirtualLoop(), []

    async def look():
        job = loop.run_in_executor(None, done.append, 1)
        time.sleep(0.05)  # a slow loop, or a fast thread
        seen = list(done)
        await job
        return seen, done

    assert loop.run_until_complete(look()) == ([], [1])
    loop.close()
