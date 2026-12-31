import asyncio
import json

import pytest

pytest.importorskip("homeassistant")
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from crashtest.export import export  # noqa: E402
from crashtest.server import application  # noqa: E402


@pytest.fixture
def client(home, tmp_path):
    folder = home("""
automation: [{id: a, alias: A, triggers: [{trigger: numeric_state, entity_id: sensor.t, below: 5, for: "00:10:00"}], actions: [{action: switch.turn_on, target: {entity_id: switch.h}}]}]
""").folder
    scenarios = tmp_path / "scenarios"

    def use(test):
        async def main():
            async with TestClient(TestServer(application(export(folder), scenarios, time_zone="Europe/Paris"))) as c:
                await test(c, scenarios)
        asyncio.run(main())
    return use


def test_live_session_then_save_then_run(client):
    async def test(c, folder):
        async with c.ws_connect("/api/live") as ws:
            async def order(**what):
                await ws.send_str(json.dumps(what))
                return json.loads((await ws.receive()).data)
            started = await order(do="start", start="2026-01-10 18:00:00", id=1)
            assert started["id"] == 1 and started["home"]["automations"] == 1
            assert {"sensor.t", "switch.h"} <= {e["entity_id"] for e in started["entities"] if e["kind"] == "device"}
            assert "not a dummy" in (await order(do="set", arg={"sensor.zzz": 1}))["error"]
            assert "unknown order" in (await order(do="__init__", arg={}))["error"]
            await order(do="set", arg={"sensor.t": 2})
            reply = await order(do="next")
            assert reply["time"].startswith("2026-01-10T18:10:00")
            assert "switch.turn_on" in [e.get("action") for e in reply["events"]]
            assert (await order(do="expect", arg={"switch.h": "on"}))["checks"][0]["ok"]
        scenario = {"scenario": "Cold / night", "start": "2026-01-10 18:00:00", "time_zone": "Europe/Paris",
                    "steps": [{"set": {"sensor.t": 2}}, {"wait": "11min"}, {"expect": {"switch.h": "on"}}]}
        for name in ("cold-night.yaml", "cold-night-2.yaml"):
            assert (await (await c.post("/api/scenarios", json=scenario)).json())["file"] == name
        listed = (await (await c.get("/api/scenarios")).json())["scenarios"]
        assert [s["name"] for s in listed] == ["Cold / night"] * 2
        run = await (await c.post("/api/run", json=listed[0])).json()
        assert run["ok"]
    client(test)


def test_refusals(client):
    async def test(c, folder):
        assert (await c.post("/api/scenarios", json={"scenario": "x"})).status == 400
        assert (await c.post("/api/scenarios", data="{}")).status == 415
        assert (await c.get("/api/scenarios", headers={"Origin": "http://evil.example"})).status == 403
        assert (await c.post("/api/run", json={"file": "../x", "name": "x"})).status == 404
        assert not folder.exists()
    client(test)
