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


STORY = {"scenario": "Cold", "start": "2026-01-10 18:00:00", "time_zone": "Europe/Paris", "given": {"sensor.t": 20},
         "steps": [{"set": {"sensor.t": 2}}, {"wait": "11min"}, {"expect": {"switch.h": "on"}}]}


def test_a_scenario_opened_then_changed(client):
    async def test(c, folder):
        await c.post("/api/scenarios", json=STORY)
        listed = (await (await c.get("/api/scenarios")).json())["scenarios"][0]
        assert listed["scenario"] == STORY
        async with c.ws_connect("/api/live") as ws:
            async def start(scenario):
                await ws.send_str(json.dumps({"do": "start", "scenario": scenario}))
                return json.loads((await ws.receive()).data)
            opened = await start(listed["scenario"])
            assert opened["time"].startswith("2026-01-10T18:11") and opened["played"][2]["checks"][0]["ok"]
            assert next(e for e in opened["entities"] if e["entity_id"] == "sensor.t")["used"] == ["automation: A"]
            broken = await start({**STORY, "steps": [{"lose": "sensor.nope"}]})
            assert broken["failed"].startswith("Step 1 failed") and broken["entities"]
            assert "unreadable step" in (await start({**STORY, "steps": [{"x": 1}]}))["error"]
        changed = {**STORY, "scenario": "Colder"}

        async def replace(file, name):
            return await c.post("/api/scenarios/replace", json={"file": file, "name": name, "scenario": changed})
        assert await (await replace("cold.yaml", "Cold")).json() | {"yaml": ""} == {"file": "cold.yaml", "yaml": "", "replaced": True}
        assert [p.name for p in folder.iterdir()] == ["cold.yaml"] and "Colder" in (folder / "cold.yaml").read_text()
        assert (await replace("cold.yaml", "Cold")).status == 404
        assert (await replace("../cold.yaml", "Colder")).status == 404
        # Somebody's notes are never lost.
        noted = "# why this matters\n" + (folder / "cold.yaml").read_text()
        (folder / "cold.yaml").write_text(noted)
        answer = await (await replace("cold.yaml", "Colder")).json()
        assert answer["file"] == "colder.yaml" and not answer["replaced"]
        assert (folder / "cold.yaml").read_text() == noted
    client(test)


def test_the_analysis_runs_once_and_is_kept(client):
    async def test(c, folder):
        assert await (await c.get("/api/check")).json() == {"running": False, "doing": None, "error": None, "result": None}
        for _ in range(2):
            assert (await (await c.post("/api/check", json={})).json())["running"]
        for _ in range(600):
            state = await (await c.get("/api/check")).json()
            if not state["running"]:
                break
            await asyncio.sleep(0.1)
        assert state["error"] is None and state["result"]["home"]["automations"] == 1
    client(test)


def test_only_our_own_names(home):
    folder = home("automation: []").folder

    async def main():
        async with TestClient(TestServer(application(export(folder), names=["NAS.lan"]))) as c:
            async def status(host, path="/api/scenarios"):
                return (await c.get(path, headers={"Host": host, "Origin": f"http://{host}"})).status
            for host in ("localhost:8321", "127.0.0.1", "192.168.1.10:8321", "[::1]:8321", "nas.lan:8321"):
                assert await status(host) == 200, host
            # A site that makes its own name point here: same origin for the browser, not for us.
            for host in ("evil.example:8321", "localhost.evil.example", "127.0.0.1.evil.example", "nas", ""):
                assert await status(host) == 403, host
            assert await status("evil.example", "/api/live") == 403
    asyncio.run(main())


def test_too_many_homes_and_unreadable_orders(client, monkeypatch):
    monkeypatch.setattr("crashtest.server.MOST_HOMES", 1)

    async def test(c, folder):
        async def ask(ws, text):
            await ws.send_str(text)
            return json.loads((await ws.receive()).data)
        start = json.dumps({"do": "start", "start": "2026-01-10 18:00:00"})
        async with c.ws_connect("/api/live") as one, c.ws_connect("/api/live") as two:
            for text in ("not json", "[]", '"x"', "{}", '{"do": "set", "arg": 1}'):
                assert (await ask(one, text))["error"], text
            for _ in range(2):  # starting again takes no other place
                assert (await ask(one, start))["home"]
            assert "already open" in (await ask(two, start))["error"]
            await one.close()
            for _ in range(100):
                if "error" not in (found := await ask(two, start)):
                    break
                await asyncio.sleep(0.1)
            assert "home" in found, found
    client(test)


def test_a_browser_that_leaves_takes_its_home_away(home):
    """Even with every thread busy, when the cleanup itself has to wait."""
    from concurrent.futures import ThreadPoolExecutor

    from crashtest.server import HOMES, MOST_HOMES
    app = application(export(home("automation: []").folder))

    async def main():
        asyncio.get_running_loop().set_default_executor(ThreadPoolExecutor(2))
        async with TestClient(TestServer(app)) as c:
            async def visit():
                ws = await c.ws_connect("/api/live")
                await ws.send_str(json.dumps({"do": "start", "start": "2026-01-10 18:00:00"}))
                await ws.receive()
                await ws.close()
            await asyncio.gather(*(visit() for _ in range(MOST_HOMES)))
            for _ in range(200):
                if app[HOMES]._value == MOST_HOMES:
                    return
                await asyncio.sleep(0.1)
        raise AssertionError(f"{MOST_HOMES - app[HOMES]._value} homes never closed")
    asyncio.run(main())
