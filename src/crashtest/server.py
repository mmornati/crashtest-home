"""The interface's server: one simulated home per browser tab, driven over a WebSocket."""
import asyncio
import json
import re
from datetime import datetime
from pathlib import Path

import yaml
from aiohttp import WSMsgType, web

from .chaos import situation
from .check import check as check_home
from .scenario import NOTE, Dumper, Player, ScenarioError, check, load, play, prepare, write_new
from .simulation import Simulation, SimulationError

PAGE = Path(__file__).parent / "ui" / "index.html"
SNAPSHOT, FOLDER, DEFAULTS = (web.AppKey(n, object) for n in ("snapshot", "folder", "defaults"))
CHECK = web.AppKey("check", dict)
LOCAL = web.AppKey("local", bool)
# What a scenario can do, plus what only a person looking at a screen needs.
VERBS = {"set", "lose", "restore", "wait", "until", "freeze", "unfreeze", "event", "mqtt", "device", "respond",
         "expect", "expect_called", "expect_not_called"}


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


def answer_json(content):
    return web.json_response(content, dumps=lambda d: json.dumps(d, default=str, ensure_ascii=False))


def scenario_files(folder):
    return sorted(folder.glob("*.y*ml")) if folder and folder.is_dir() else []


async def scenarios(request):
    found = []
    for path in scenario_files(request.app[FOLDER]):
        try:
            found += [{"file": path.name, "name": s["scenario"], "scenario": {**s, "start": str(s["start"])}}
                      for s in load(path)]
        except (ScenarioError, yaml.YAMLError) as err:
            found.append({"file": path.name, "name": path.name, "error": str(err)})
    return answer_json({"can_save": request.app[FOLDER] is not None, "scenarios": found})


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
    return answer_json({**run, "file": wanted["file"]})


async def run_chaos(request):
    scenario = find(request, await request.json())
    return web.json_response(await asyncio.to_thread(situation, request.app[SNAPSHOT], scenario))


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
    try:
        path, text = write_new(folder, scenario)
    except FileExistsError as err:
        raise web.HTTPConflict(text=str(err)) from None
    return web.json_response({"file": path.name, "yaml": text})


async def replace_scenario(request):
    """Write over a file that holds this scenario and nothing else. Otherwise, beside it."""
    asked = await request.json()
    find(request, asked)
    scenario, path = asked["scenario"], request.app[FOLDER] / asked["file"]
    try:
        check([scenario], "changed scenario")
    except ScenarioError as err:
        raise web.HTTPBadRequest(text=str(err)) from None
    before = path.read_text(encoding="utf-8").removeprefix(NOTE)
    if len(load(path)) > 1 or re.search(r"(^|\s)#", before):
        path, text = write_new(request.app[FOLDER], scenario)
        return web.json_response({"file": path.name, "yaml": text, "replaced": False})
    text = yaml.dump(scenario, Dumper=Dumper, allow_unicode=True, sort_keys=False, width=110)
    fresh = path.with_name(f".{path.name}.new")
    fresh.write_text(text, encoding="utf-8")
    fresh.replace(path)  # all or nothing
    return web.json_response({"file": path.name, "yaml": text, "replaced": True})


async def check_state(request):
    return answer_json({k: request.app[CHECK].get(k) for k in ("running", "doing", "error", "result")})


async def check_begin(request):
    """One analysis at a time, for everybody: it keeps the whole computer busy."""
    state, app = request.app[CHECK], request.app
    if not state["running"]:
        state.update(running=True, doing="starting the home", error=None)

        async def analyse():
            try:
                scenarios = [s for f in scenario_files(app[FOLDER]) for s in load(f)]
                defaults = app[DEFAULTS]
                state["result"] = await asyncio.to_thread(
                    check_home, app[SNAPSHOT], defaults["start"] or f"{datetime.now():%Y-%m-%d} 12:00:00",
                    defaults["time_zone"], scenarios, tell=lambda text: state.update(doing=text))
            except (SimulationError, ScenarioError, yaml.YAMLError) as err:
                state["error"] = str(err)
            finally:
                state["running"] = False
        state["task"] = asyncio.create_task(analyse())  # kept: a task nobody holds can vanish
    return await check_state(request)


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
            zone, given, options = defaults["time_zone"], {}, {"start": start, "given": order.get("given")}
            if scenario := order.get("scenario"):
                check([scenario], "scenario")
                given, options = prepare(scenario)
                start, zone = options["start"], options["time_zone"] or zone
            sim = Simulation(request.app[SNAPSHOT], **{**options, "time_zone": zone})
            player, failed = Player(sim, given), None
            try:
                for step in scenario["steps"] if scenario else ():
                    (verb, arg), = step.items()
                    player.do(verb, arg)
            except (SimulationError, ScenarioError) as err:  # the home is there all the same
                failed = f"Step {len(player.steps) + 1} failed: {err}"
            return {"time": sim.time, "events": sim.events, "boot": sim.boot, "start": start, "home": sim.summary,
                    "played": player.steps, "failed": failed, "time_zone": zone,
                    "entities": sim.ask(do="everything")}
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
    app[CHECK] = {"running": False}
    app.add_routes([web.get("/api/check", check_state), web.post("/api/check", check_begin),
                    web.post("/api/scenarios/replace", replace_scenario),
                    web.get("/", page), web.get("/api/scenarios", scenarios), web.post("/api/run", run_scenario),
                    web.post("/api/chaos", run_chaos),
                    web.post("/api/scenarios", save_scenario), web.get("/api/live", live)])
    return app


def serve(snapshot, folder, start, time_zone, host, port):
    local = host in ("127.0.0.1", "localhost", "::1")
    web.run_app(application(snapshot, folder, start, time_zone, local), host=host, port=port,
                print=lambda *_: print(f"CrashTest Home is on http://{host}:{port} (Ctrl+C to stop)"))
