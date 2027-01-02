"""Read the devices and their states from a running Home Assistant, over its WebSocket.

Nothing but questions: no state changed, no action called. Needs an administrator's
token, and aiohttp, which comes with Home Assistant.
"""
import asyncio

from .devices import CAPABILITIES, HELPERS, build, kept
from .states import HomeError as LiveHomeError
from .states import clean, moved


async def ask(url, token, timeout=60):
    from aiohttp import ClientError, ClientSession, ClientTimeout, TraceConfig

    async def redirected(session, context, found):
        raise moved(url, found.response.headers.get("Location"))
    watch = TraceConfig()
    watch.on_request_redirect.append(redirected)
    try:
        async with ClientSession(timeout=ClientTimeout(total=timeout), trace_configs=[watch]) as session:
            async with session.ws_connect(url.rstrip("/") + "/api/websocket", max_msg_size=0) as ws:
                await ws.receive_json()
                await ws.send_json({"type": "auth", "access_token": token})
                if (await ws.receive_json())["type"] != "auth_ok":
                    raise LiveHomeError("Home Assistant refuses this token")
                number = 0

                async def get(kind, missing=None, **more):
                    nonlocal number
                    number += 1
                    await ws.send_json({"id": number, "type": kind, **more})
                    while (answer := await ws.receive_json()).get("id") != number:
                        pass
                    if not answer["success"]:
                        if missing is not None and answer["error"]["code"] == "unknown_command":
                            return missing
                        raise LiveHomeError(f"{kind}: {answer['error']['message']}")
                    return answer["result"]
                entities = await get("config/entity_registry/list")
                return {
                    "config": await get("get_config"), "states": await get("get_states"), "entities": entities,
                    "details": await get("config/entity_registry/get_entries",
                                         entity_ids=[e["entity_id"] for e in entities]),
                    "areas": await get("config/area_registry/list"),
                    "devices": await get("config/device_registry/list"),
                    "helpers": {d: await get(f"{d}/list", missing=[]) for d in HELPERS}}
    except (ClientError, TimeoutError, OSError) as err:
        raise LiveHomeError(f"cannot talk to {url}: {err or type(err).__name__}") from None


def read(url, token, named=lambda entity_id: False, kept_ids=None):
    """(devices.json, states.json)"""
    found = asyncio.run(ask(url, token))
    states = {s["entity_id"]: s for s in found["states"]}
    registry = []
    for entity in found["entities"]:
        entity_id = entity["entity_id"]
        shown = states.get(entity_id, {}).get("attributes", {})
        details = found["details"].get(entity_id) or {}
        # The registry's own answer leaves out the unit: the state has it.
        registry.append({"unit_of_measurement": shown.get("unit_of_measurement"), **entity, **details,
                         "capabilities": {**kept(shown, CAPABILITIES), **(details.get("capabilities") or {})}})
    areas = [{"id": a["area_id"], "name": a["name"]} for a in found["areas"]]
    devices, cleaner = build(registry, areas, found["devices"], found["helpers"], found["config"]["time_zone"], named,
                             kept_ids)
    for entity_id in states:
        cleaner.entity(entity_id)  # the ones without a place in the registry
    found = clean(states.values())
    return devices, {**found, "states": {cleaner.entity(e): cleaner.walk(s) for e, s in found["states"].items()}}
