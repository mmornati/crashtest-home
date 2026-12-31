"""Chaos, comparison of two configs, and a day played again."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from crashtest import chaos, day, diff
from crashtest.cli import main
from crashtest.export import export
from crashtest.scenario import play

pytest.importorskip("homeassistant")
PUMP = """
automation:
- {id: on, alias: "Start", triggers: [{trigger: state, entity_id: sensor.level, from: low, to: high}], actions: [{action: switch.turn_on, target: {entity_id: switch.pump}}]}
- {id: off, alias: "Stop", triggers: [{trigger: state, entity_id: sensor.level, to: [low, unavailable]}], actions: [{action: switch.turn_off, target: {entity_id: switch.pump}}]}
- {id: tick, alias: "Tick", triggers: [{trigger: time_pattern, minutes: /10}], actions: [{action: notify.me, data: {message: "{{ states('sensor.nope') | float }}"}}]}
""".replace("id: on", "id: start").replace("id: off", "id: stop")
FIXED = PUMP.replace("from: low, ", "")
HIGH = {"scenario": "high", "start": "2026-01-10 18:00:00", "given": {"sensor.level": "low"},
        "steps": [{"set": {"sensor.level": "high"}}, {"wait": "1min"}, {"expect": {"switch.pump": "on"}}]}


def test_chaos_finds_what_never_recovers(home):
    before = export(home(PUMP).folder)
    (found,) = chaos.situation(before, HIGH, "1min", "20min")
    assert found["entity_id"] == "sensor.level"
    assert found["stuck"] == [{"entity_id": "switch.pump", "before": "on", "after": "off"}]
    assert found["reactions"] == ["-> switch.turn_off switch.pump"]
    (found,) = chaos.situation(export(home(FIXED).folder), HIGH, "1min", "20min")
    assert found["stuck"] == []


def test_chaos_blames_only_the_lost_device(home):
    config = PUMP + """
- {id: frail, alias: Frail, triggers: [{trigger: state, entity_id: sensor.a}], actions: [{action: number.set_value, target: {entity_id: number.n}, data: {value: "{{ states('sensor.a') | float }}"}}]}
"""
    found, _ = chaos.sweep(export(home(config).folder), "2026-01-10 18:00:00")
    # `Tick` fails every ten minutes whatever happens: not the fault of sensor.level or switch.pump.
    assert [f["entity_id"] for f in found if f["errors"]] == ["sensor.a", "sensor.nope"]


def test_diff_shows_only_what_changes(home, tmp_path, capsys):
    story = {**HIGH, "given": {"sensor.level": "unavailable"}}
    before, after = export(home(PUMP).folder), export(home(FIXED).folder)
    assert diff.compare(play(before, HIGH), play(after, HIGH)) == []
    assert [x[0::2] for x in diff.compare(play(before, story), play(after, story))] == [("+", "switch.turn_on")]
    for name, snapshot in (("a", before), ("b", after)):
        (tmp_path / f"{name}.json").write_text(json.dumps(snapshot))
    (tmp_path / "s.yaml").write_text(json.dumps(story))
    summary = tmp_path / "s.md"
    assert main(["diff", str(tmp_path / "a.json"), str(tmp_path / "b.json"), str(tmp_path / "s.yaml"), "--summary", str(summary)]) == 0
    assert "+ 18:00 switch.turn_on switch.pump" in summary.read_text()
    assert "1 of 1 stories change" in capsys.readouterr().out


def test_a_real_day_played_again(home, tmp_path, monkeypatch):
    level = [{"entity_id": "sensor.level", "state": s, "attributes": {}, "last_updated": f"2026-01-10T{t}+00:00"}
             for s, t in (("low", "00:00:00"), ("unavailable", "05:00:00"), ("high", "05:01:00"), ("low", "06:00:00"))]

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            body = [level] if self.path.startswith("/api/history/period/2026-01-10") else [level[0]]
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(body).encode())

        def log_message(self, *args):
            pass
    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("HA_TOKEN", "tok")
    out = tmp_path / "day.json"
    main(["day", f"http://127.0.0.1:{server.server_port}", "--start", "2026-01-10T00:00:00+00:00", "--hours", "8", "-o", str(out)])
    server.shutdown()
    recorded = json.loads(out.read_text())
    assert len(recorded["changes"]) == 3
    before, after = (day.play(export(home(c).folder), recorded, "Europe/Paris") for c in (PUMP, FIXED))
    assert before["error"] is None
    # 05:01 UTC is 06:01 in Paris: only the fixed config sees the level come back high.
    assert diff.compare(before, after) == [("+", "2026-01-10T06:01", "switch.turn_on", "switch.pump")]
