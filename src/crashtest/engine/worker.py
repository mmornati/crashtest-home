"""One simulated home in its own process: JSON lines in, JSON lines out.

The clock is changed for the whole process, so nothing else may live here.
Each request {"do": ..., ...} gets one answer {"ok", "time", "events", "result"}.
"""
import asyncio
import json
import os
import random
import sys
from datetime import datetime

from .clock import VirtualLoop
from .compat import steady_jitter
from .home import Home


async def handle(home, request):
    do = request["do"]
    if do == "start":
        return await home.start(request.get("given"), request.get("respond"), request.get("react"))
    if do == "set":
        for entity_id, value in request["values"].items():
            await home.set(entity_id, value)
    elif do in ("lose", "restore", "freeze", "unfreeze"):
        for entity_id in request["entities"]:
            await getattr(home, do)(entity_id)
    elif do == "wait":
        await home.clock.advance(request["seconds"])
    elif do == "until":
        await home.clock.until(request["hour"], request["minute"])
    elif do == "next":
        await home.next_action(request["seconds"])
    elif do == "replay":
        await home.replay(request["helpers"], request["changes"], request["end"])
    elif do == "everything":
        return home.everything()
    elif do == "network":
        return home.network(request["name"])
    elif do == "states":
        return home.states(request["domains"])
    elif do == "unknown_actions":
        return home.unknown_actions(request["actions"])
    elif do == "event":
        await home.fire(request["type"], request.get("data"))
    elif do == "mqtt":
        await home.message(request["topic"], request["payload"])
    elif do == "respond":
        home.respond(request["answers"])
    elif do == "render":
        return [home.render(t) for t in request["templates"]]
    elif do == "get":
        states = [home.hass.states.get(e) for e in request["entities"]]
        return [s.state if s else None for s in states]
    else:
        raise ValueError(f"unknown request: {do}")
    return None


def main():
    # Anything HA prints goes to stderr: stdout only carries answers.
    out = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)
    random.seed(0)  # for the templates that use `random`
    steady_jitter()
    loop = VirtualLoop()
    asyncio.set_event_loop(loop)
    first = json.loads(sys.stdin.readline())
    home = Home(first["snapshot"], datetime.fromisoformat(first["start"]), loop, first.get("time_zone"))
    sent = 0
    request = {**first, "do": "start"}
    while True:
        try:
            answer = {"ok": True, "result": loop.run_until_complete(handle(home, request))}
        except Exception as err:  # the parent reports it, with what happened before
            answer = {"ok": False, "error": f"{type(err).__name__}: {err}"}
        events = home.recorder.events
        answer.update(time=home.clock.now.isoformat(timespec="milliseconds"), events=events[sent:])
        sent = len(events)
        out.write(json.dumps(answer, default=str, ensure_ascii=False) + "\n")
        out.flush()
        line = sys.stdin.readline()
        if not line:
            break
        request = json.loads(line)
    loop.run_until_complete(home.stop())
    out.flush()
    os._exit(0)  # HA's background threads would hold the exit back


if __name__ == "__main__":
    main()
