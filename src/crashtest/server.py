"""The interface's server: one simulated home per browser tab, driven over a WebSocket."""
import asyncio
import json
import re
from datetime import datetime
from pathlib import Path

import yaml
from aiohttp import WSMsgType, web

from .chaos import situation
from .scenario import Player, ScenarioError, check, load, play
from .simulation import Simulation, SimulationError

PAGE = Path(__file__).parent / "ui" / "index.html"
SNAPSHOT, FOLDER, DEFAULTS = (web.AppKey(n, object) for n in ("snapshot", "folder", "defaults"))
LOCAL = web.AppKey("local", bool)
# What a scenario can do, plus what only a person looking at a screen needs.
VERBS = {"set", "lose", "restore", "wait", "until", "event", "mqtt", "device", "respond", "expect",
         "expect_called", "expect_not_called"}


@web.middleware
async def local_only(request, handler):
    """Another web site open in the same browser must not reach us."""
    host = request.host.rsplit(":", 1)[0]
    if request.app[LOCAL] and host not in ("localhost", "127.0.0.1", "[::1]"):
        raise web.HTTPForbidden(text="wrong host")  # a foreign name made to point here
    origin = request.headers.get("Origin")
    if origin and origin.split("://")[-1] != request.host:
        raise web.HTTPForbidden(text="wrong origin")
    if request.method == "POST" and request.content_type != "application/json":
        raise web.HTTPUnsupportedMediaType
    return await handler(request)


async def page(request):
    if not PAGE.is_file():
        return web.Response(text="The interface is not built: run `npm ci && npm run build` in ui/.", status=503)
    return web.FileResponse(PAGE, headers={"Cache-Control": "no-cache"})


def scenario_files(folder):
    return sorted(folder.glob("*.y*ml")) if folder and folder.is_dir() else []


async def scenarios(request):
    found = []
    for path in scenario_files(request.app[FOLDER]):
        try:
            found += [{"file": path.name, "name": s["scenario"]} for s in load(path)]
        except (ScenarioError, yaml.YAMLError) as err:
            found.append({"file": path.name, "name": path.name, "error": str(err)})
    return web.json_response({"can_save": request.app[FOLDER] is not None, "scenarios": found})


def find(request, wanted):
    for path in scenario_files(request.app[FOLDER]):
        if path.name == wanted["file"]:
            for scenario in load(path):
                if scenario["scenario"] == wanted["name"]:
                    return scenario
    raise web.HTTPNotFound(text="no such scenario")


async def run_scenario(request):
    wanted = await request.json()
    run = await asyncio.to_thread(play, request.app[SNAPSHOT], find(request, wanted))
    return web.json_response({**run, "file": wanted["file"]}, dumps=lambda d: json.dumps(d, default=str))


async def run_chaos(request):
    scenario = find(request, await request.json())
    return web.json_response(await asyncio.to_thread(situation, request.app[SNAPSHOT], scenario))


class Dumper(yaml.SafeDumper):
    def increase_indent(self, flow=False, indentless=False):
        return super().increase_indent(flow, False)


async def save_scenario(request):
    """One new file per scenario; never over an existing one."""
    folder = request.app[FOLDER]
    if folder is None:
        raise web.HTTPConflict(text="start the interface with --scenarios DIR to save")
    scenario = await request.json()
    try:
        check([scenario], "new scenario")
    except ScenarioError as err:
        raise web.HTTPBadRequest(text=str(err)) from None
    stem = re.sub(r"\W+", "-", scenario["scenario"].lower()).strip("-")[:60] or "scenario"
    folder.mkdir(parents=True, exist_ok=True)
    text = yaml.dump(scenario, Dumper=Dumper, allow_unicode=True, sort_keys=False, width=110)
    for number in range(1, 1000):
        path = folder / f"{stem}{'' if number == 1 else f'-{number}'}.yaml"
        try:
            with path.open("x", encoding="utf-8") as f:
                f.write(text)
        except FileExistsError:
            continue
        return web.json_response({"file": path.name, "yaml": text})
    raise web.HTTPConflict(text="too many scenarios with this name")


async def live(request):
    ws = web.WebSocketResponse(heartbeat=30, max_msg_size=1 << 20)
    await ws.prepare(request)
    sim = player = None

    def answer(at, **more):
        return {"time": sim.time, "events": sim.events[at:], **more}

    def obey(order):
        nonlocal sim, player
        do = order["do"]
        if do == "start":
            if sim:
                sim.close()
            defaults = request.app[DEFAULTS]
            start = order.get("start") or defaults["start"] or f"{datetime.now():%Y-%m-%d %H:%M:%S}"
            sim = Simulation(request.app[SNAPSHOT], start, order.get("given"), defaults["time_zone"])
            player = Player(sim, {})
            return {"time": sim.time, "events": [], "started": True, "start": start, "home": sim.summary,
                    "time_zone": defaults["time_zone"], "entities": sim.ask(do="everything")}
        if sim is None:
            raise SimulationError("not started")
        at = len(sim.events)
        if do == "next":
            sim.ask(do="next", seconds=min(float(order.get("seconds", 86400)), 7 * 86400))
            return answer(at)
        if do == "refresh":
            return {**answer(at), "entities": sim.ask(do="everything")}
        if do not in VERBS:
            raise SimulationError(f"unknown order: {do}")
        return answer(at, checks=getattr(player, do)(order["arg"]) or [])

    try:
        async for message in ws:
            if message.type != WSMsgType.TEXT:
                continue
            order = json.loads(message.data)
            try:
                reply = await asyncio.to_thread(obey, order)
            except (SimulationError, ScenarioError, KeyError, TypeError, ValueError) as err:
                reply = {"error": str(err), "time": sim and sim.time, "events": []}
            await ws.send_str(json.dumps({"id": order.get("id"), **reply}, default=str, ensure_ascii=False))
    finally:
        if sim:
            await asyncio.to_thread(sim.close)
    return ws


def application(snapshot, folder=None, start=None, time_zone=None, local=True):
    app = web.Application(middlewares=[local_only], client_max_size=1 << 20)
    app[LOCAL] = local
    app[SNAPSHOT], app[FOLDER] = snapshot, folder
    app[DEFAULTS] = {"start": start, "time_zone": time_zone or snapshot.get("time_zone")}
    app.add_routes([web.get("/", page), web.get("/api/scenarios", scenarios), web.post("/api/run", run_scenario),
                    web.post("/api/chaos", run_chaos),
                    web.post("/api/scenarios", save_scenario), web.get("/api/live", live)])
    return app


def serve(snapshot, folder, start, time_zone, host, port):
    local = host in ("127.0.0.1", "localhost", "::1")
    web.run_app(application(snapshot, folder, start, time_zone, local), host=host, port=port,
                print=lambda *_: print(f"CrashTest Home is on http://{host}:{port} (Ctrl+C to stop)"))
