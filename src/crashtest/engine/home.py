"""An exported home, running in the real Home Assistant core."""
import asyncio
import json
import logging
import shutil
import sys
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from homeassistant.const import EVENT_CALL_SERVICE, EVENT_STATE_CHANGED, STATE_UNAVAILABLE
from homeassistant.core import Context, CoreState, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.template import Template
from homeassistant.setup import async_setup_component
from homeassistant.util import slugify

from . import compat
from .clock import Clock
from .dummies import KINDS, effect

BOOT = timedelta(minutes=10)
EVENT_AUTOMATION = "automation_triggered"
STANDINS = Path(__file__).parent / "standins"
# Answers with the shape templates expect, for services scenarios say nothing about.
ANSWERS = {
    "weather.get_forecasts": lambda ids: {i: {"forecast": []} for i in ids},
    "recorder.get_statistics": lambda ids: {"statistics": {}},
}


class Recorder:
    """What happened, in order, each event with the one that caused it.

    HA gives every chain of reactions a context. `cause` is the number of the
    first event seen in that context, or in its parent: following it leads from
    a notification back to the sensor that started it all.
    """

    def __init__(self, clock):
        self.clock, self.events, self.first, self.on = clock, [], {}, False

    def add(self, kind, context=None, **fields):
        number = len(self.events)
        event = {"n": number, "time": self.clock.now.isoformat(timespec="milliseconds"), "kind": kind, **fields}
        if context:
            cause = self.first.get(context.id, self.first.get(context.parent_id))
            if cause is not None:
                event["cause"] = cause
            self.first.setdefault(context.id, number)
        self.events.append(event)
        return event


class Log(logging.Handler):
    def __init__(self, recorder):
        super().__init__(logging.WARNING)
        self.recorder = recorder

    def emit(self, record):
        if record.name == "homeassistant.loader" and "custom integration" in record.getMessage():
            return  # our own stand-ins
        self.recorder.add("log", level=record.levelname.lower(), logger=record.name, text=record.getMessage())


def provided_by(logic):
    """Entity ids the config itself computes: never dummies."""
    ids = {f"sensor.{key}" for key in logic.get("utility_meter", {})}
    for block in logic.get("template", []):
        for kind, value in block.items():
            for item in value if isinstance(value, list) else [value]:
                if not isinstance(item, dict):
                    continue
                if item.get("default_entity_id"):
                    ids.add(item["default_entity_id"])
                elif item.get("name") and "{" not in str(item["name"]):
                    ids.add(f"{kind}.{slugify(str(item['name']))}")
    for domain in ("sensor", "binary_sensor"):
        for item in logic.get(domain, []):
            sensors = item.get("sensors") or {}
            names = [item["name"]] if item.get("name") else [
                *sensors, *(s.get("friendly_name") or s.get("name") or k for k, s in sensors.items())]
            ids.update(f"{domain}.{slugify(str(name))}" for name in names)
    return ids


class Home:
    def __init__(self, snapshot, start, loop, time_zone=None):
        self.snapshot, self.logic = snapshot, snapshot["logic"]
        self.time_zone = time_zone or snapshot.get("time_zone") or "UTC"
        zone = ZoneInfo(self.time_zone)
        self.begin = start.replace(tzinfo=zone).astimezone(UTC)
        self.clock = Clock(loop, (self.begin - BOOT).astimezone(zone))
        self.recorder = Recorder(self.clock)
        self.hass, self.dummies, self.plain, self.failed, self.patches = None, {}, {}, [], []
        self.frozen = set()
        self.own = set()  # contexts of the tester's own actions
        self.answers, self.rules, self.loaded = {}, [], set()
        self.temp = tempfile.TemporaryDirectory(prefix="crashtest-")

    async def start(self, given=None, respond=None, react=None):
        self.respond(respond or {})
        self.rules = react or []
        folder = Path(self.temp.name).resolve()
        for name, text in self.snapshot["files"].items():
            path = (folder / name).resolve()
            if not path.is_relative_to(folder):
                raise ValueError(f"unsafe path in snapshot: {name}")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        root = logging.getLogger()
        root.handlers = [Log(self.recorder)]
        root.setLevel(logging.WARNING)

        self.hass = hass = await compat.create(str(folder), self.time_zone)
        hass.bus.async_listen(EVENT_CALL_SERVICE, self._on_call)
        hass.bus.async_listen(EVENT_STATE_CHANGED, self._on_state)
        hass.bus.async_listen(EVENT_AUTOMATION, self._on_automation)
        self._patch(compat.no_server())

        if "mqtt" in json.dumps(self.logic, default=str):
            shutil.copytree(STANDINS, folder / "custom_components")
            sys.path.insert(0, str(folder))
        # Computed sensors first: `sun` or `template` would load `sensor` without them.
        for domain in ("homeassistant", "persistent_notification", *KINDS, "sun"):
            await self._setup(domain, {domain: self.logic[domain]} if domain in self.logic else {})
        await self._add_dummies(given or {})
        if (folder / "custom_components").exists():
            await self._setup("mqtt", {})
        # Automations last, once everything they look at exists.
        for domain in sorted(self.logic, key=lambda d: (d in ("script", "automation"), d == "automation", d)):
            if domain not in KINDS:
                await self._setup(domain, {domain: self.logic[domain]})
        await self.clock.settle()
        self.loaded = {*hass.services.async_services(), *KINDS} - {"notify"}
        self._patch(compat.intercept_services(hass, self._intercept))

        # HA's own start sequence arms the automations. It may wait on timers.
        starting = hass.async_create_background_task(hass.async_start(), "start")
        await self.clock.settle()
        while not starting.done():
            await self.clock.advance(5)
        starting.result()
        # Booted a little early: the scenario begins at the time it asks for.
        late = (self.begin - self.clock.now).total_seconds()
        if late < 0:
            raise RuntimeError("Home Assistant took over 10 (simulated) minutes to start")
        await self.clock.advance(late)
        return self.summary()

    def _patch(self, patcher):
        patcher.start()
        self.patches.append(patcher)

    async def _setup(self, domain, config):
        if not await async_setup_component(self.hass, domain, config):
            self.failed.append(domain)

    async def _add_dummies(self, given):
        provided = provided_by(self.logic)
        if clash := provided & set(given):
            raise ValueError(f"computed by your config, set its sources instead: {sorted(clash)}")
        by_domain = {}
        for entity_id in sorted({*self.snapshot["dummies"], *given} - provided):
            domain, spec = entity_id.split(".")[0], self.snapshot["dummies"].get(entity_id, {})
            if domain in KINDS:
                dummy = KINDS[domain](entity_id, spec)
                if "state" in spec:
                    try:
                        dummy.become({"state": spec["state"], **spec.get("attributes", {})})
                    except ValueError:
                        pass  # a state this dummy cannot have: it stays unknown
                if entity_id in given:
                    dummy.become(given[entity_id])
                by_domain.setdefault(domain, []).append(dummy)
                self.dummies[entity_id] = dummy
            else:
                named = {"friendly_name": spec["name"]} if spec.get("name") else {}
                self.plain[entity_id] = (str(spec.get("state", "unknown")), {**named, **spec.get("attributes", {})})
                self._write_plain(entity_id, given.get(entity_id, {}))
        for domain, entities in by_domain.items():
            await compat.add_entities(self.hass, domain, entities)
        areas = {e: d.spec["area"] for e, d in self.dummies.items() if d.spec.get("area")}
        await compat.put_in_areas(self.hass, self.snapshot.get("areas", {}), areas)

    def _write_plain(self, entity_id, value):
        state, attributes = self.plain[entity_id]
        if isinstance(value, dict):
            attributes = {**attributes, **{k: v for k, v in value.items() if k != "state"}}
            value = value.get("state", state)
        if value != STATE_UNAVAILABLE:  # the last real state is kept for later
            self.plain[entity_id] = (str(value), attributes)
        if entity_id in self.frozen:
            return
        self.hass.states.async_set(entity_id, str(value), attributes)

    def _write(self, entity_id, value):
        if entity_id in self.dummies:
            self.dummies[entity_id].become(value)
            self.dummies[entity_id].write()
        elif entity_id in self.plain:
            self._write_plain(entity_id, value)
        else:
            raise ValueError(f"{entity_id} is not a dummy: computed by your config, or unknown")

    # --- actions ---------------------------------------------------------------
    async def _intercept(self, domain, service, data, context, wants_answer):
        """Integrations that are not loaded: actions recorded, never sent.

        A missing service of a domain that *is* loaded stays an error: that is
        a typo in the config, exactly what a test should catch.
        """
        action = f"{domain}.{service}"
        ids = data.get("entity_id") or []
        ids = ids if isinstance(ids, list) else [i.strip() for i in str(ids).split(",")]
        on_plain = bool(ids) and all(i in self.plain for i in ids)
        if domain in ("script", "automation") or (
                action not in self.answers and not on_plain and (domain in self.loaded)):
            return False, None
        answer = dict(self.answers.get(action) or {})
        if domain in self.loaded and not on_plain and "fail" not in answer:
            return False, None
        # Announced the way HA does, so that everybody hears it in the usual order.
        self.hass.bus.async_fire(EVENT_CALL_SERVICE, {"domain": domain, "service": service, "service_data": data},
                                 context=context or Context())
        if after := answer.pop("after", None):
            await asyncio.sleep(after)
        if "fail" in answer:
            raise HomeAssistantError(answer["fail"])
        for entity_id in ids:
            if entity_id in self.plain and self.hass.states.get(entity_id).state != STATE_UNAVAILABLE:
                changed = effect(action, data, self.plain[entity_id][0])
                if changed:
                    self._write_plain(entity_id, {"state": changed[0], **changed[1]})
        if not answer and action in ANSWERS:
            answer = ANSWERS[action](ids)
        return True, answer if wants_answer else None

    def respond(self, answers):
        """What a service answers from now on: data, `fail: message`, `after: seconds`."""
        self.answers.update(answers)

    # --- recording. @callback, else HA uses threads and the order is lost ---
    @callback
    def _on_call(self, event):
        if event.context.id not in self.own:
            self.recorder.add("call", event.context, action=f"{event.data['domain']}.{event.data['service']}",
                              data=dict(event.data["service_data"]))

    @callback
    def _on_state(self, event):
        old, new = event.data["old_state"], event.data["new_state"]
        before, after = old and old.state, new and new.state
        if before != after:
            self.recorder.add("state", event.context, entity_id=event.data["entity_id"], old=before, new=after)
            for rule in self.rules:
                if event.data["entity_id"] in rule["when"] and all(
                        (s := self.hass.states.get(e)) and s.state == str(v) for e, v in rule["when"].items()):
                    # Next turn of the loop: HA is still telling others about this state.
                    self.hass.loop.call_soon(self._react, rule["set"])

    @callback
    def _react(self, values):
        for entity_id, value in values.items():
            self._write(entity_id, value)

    @callback
    def _on_automation(self, event):
        self.recorder.add("automation", event.context, entity_id=event.data.get("entity_id"),
                          name=event.data.get("name"), trigger=event.data.get("source"))

    # --- what a tester can do -------------------------------------------------
    async def set(self, entity_id, value):
        domain = entity_id.split(".")[0]
        if entity_id in self.dummies or entity_id in self.plain:
            self._write(entity_id, value)
        elif domain.startswith("input_") and self.hass.states.get(entity_id):
            service, data = {
                "input_boolean": (f"turn_{value}", {}),
                "input_select": ("select_option", {"option": value}),
                "input_datetime": ("set_datetime", self._moment(entity_id, value)),
                "input_button": ("press", {}),
            }.get(domain, ("set_value", {"value": value}))
            context = Context()
            self.own.add(context.id)
            await self.hass.services.async_call(
                domain, service, {"entity_id": entity_id, **data}, blocking=True, context=context)
        else:
            raise ValueError(f"{entity_id} is not a dummy: computed by your config, or unknown")
        await self.clock.settle()

    def _moment(self, entity_id, value):
        """"-2h" is two hours ago, "+30min" in thirty minutes."""
        if isinstance(value, dict):
            return {"timestamp": self.clock.now.timestamp() + value["from_now"]}
        attributes = self.hass.states.get(entity_id).attributes
        key = {(True, True): "datetime", (True, False): "date"}.get(
            (attributes.get("has_date"), attributes.get("has_time")), "time")
        return {key: value}

    async def lose(self, entity_id):
        if entity_id not in self.dummies and entity_id not in self.plain:
            raise ValueError(f"{entity_id} is not a dummy: computed by your config, or unknown")
        self._thaw(entity_id)
        await self.set(entity_id, STATE_UNAVAILABLE)

    def _thaw(self, entity_id):
        self.frozen.discard(entity_id)
        if entity_id in self.dummies:
            self.dummies[entity_id].frozen = False

    async def freeze(self, entity_id):
        """It keeps saying the same thing, whatever really happens: a dead battery, a stuck relay."""
        if entity_id not in self.dummies and entity_id not in self.plain:
            raise ValueError(f"{entity_id} is not a dummy: computed by your config, or unknown")
        self.frozen.add(entity_id)
        if entity_id in self.dummies:
            self.dummies[entity_id].frozen = True

    async def unfreeze(self, entity_id):
        """It catches up with what it really is."""
        if entity_id not in self.frozen:
            raise ValueError(f"{entity_id} is not frozen")
        self._thaw(entity_id)
        if entity_id in self.dummies:
            self.dummies[entity_id].write()
        else:
            self._write_plain(entity_id, {})
        await self.clock.settle()

    def network(self, name):
        """The devices of one integration: they are lost together when its stick or its server stops."""
        found = [e for e in sorted({*self.dummies, *self.plain})
                 if self.snapshot["dummies"].get(e, {}).get("platform") == name]
        if not found:
            raise ValueError(f"no device on {name!r}. Networks come from crashtest/devices.json")
        return found

    async def restore(self, entity_id):
        """Back with the value it had."""
        self._thaw(entity_id)
        if entity_id in self.dummies:
            self.dummies[entity_id]._attr_available = True
            self.dummies[entity_id].write()
        elif entity_id in self.plain:
            self._write_plain(entity_id, {})
        else:
            raise ValueError(f"{entity_id} is not a dummy")
        await self.clock.settle()

    async def message(self, topic, payload):
        if "mqtt" not in self.hass.config.components:
            raise ValueError("nothing in this config uses MQTT")
        from custom_components.mqtt import deliver
        deliver(self.hass, topic, payload)
        await self.clock.settle()

    def render(self, template):
        return Template(template, self.hass).async_render(parse_result=False)

    async def fire(self, event_type, data=None):
        self.hass.bus.async_fire(event_type, data or {})
        await self.clock.settle()

    async def replay(self, helpers, changes, end):
        """A recorded day. What this config computes, or no longer has, is left out."""
        for entity_id, value in helpers.items():
            if value not in ("unknown", STATE_UNAVAILABLE) and self.hass.states.get(entity_id):
                try:
                    await self.set(entity_id, value)
                except (HomeAssistantError, ValueError):
                    pass  # an option or a limit that changed since
        for moment, entity_id, value in changes:
            late = (datetime.fromisoformat(moment) - self.clock.now).total_seconds()
            if late > 0:
                await self.clock.advance(late)
            if entity_id in self.dummies or entity_id in self.plain:
                try:
                    self._write(entity_id, value)
                except ValueError:
                    continue
        await self.clock.advance(max((datetime.fromisoformat(end) - self.clock.now).total_seconds(), 0))

    async def next_action(self, limit):
        """Move to the next time the config does something."""
        seen = len(self.recorder.events)
        await self.clock.advance(limit, lambda: any(e["kind"] == "call" for e in self.recorder.events[seen:]))

    def everything(self):
        """Every entity, for the interface."""
        found, used = [], self.snapshot.get("used", {})
        for state in self.hass.states.async_all():
            entity_id, domain = state.entity_id, state.entity_id.split(".")[0]
            spec = self.snapshot["dummies"].get(entity_id, {})
            kind = ("device" if entity_id in self.dummies or entity_id in self.plain
                    else "helper" if domain.startswith("input_") or domain in ("timer", "counter", "schedule")
                    else domain if domain in ("automation", "script", "scene") else "computed")
            attributes = {k: v for k, v in state.attributes.items()
                          if isinstance(v, (str, int, float, bool, list)) and k != "friendly_name"}
            found.append({"entity_id": entity_id, "state": state.state, "name": state.name, "kind": kind,
                          "area": self.snapshot.get("areas", {}).get(spec.get("area")),
                          "platform": spec.get("platform"), "attributes": attributes,
                          "used": used.get(entity_id, []), "frozen": entity_id in self.frozen})
        return sorted(found, key=lambda e: e["entity_id"])

    def states(self, domains):
        """Only the states, and only of these domains: a big home has thousands of entities."""
        return {s.entity_id: s.state for s in self.hass.states.async_all(domains)}

    def unknown_actions(self, actions):
        """Actions of integrations that are here, that they do not have."""
        return [a for a in actions
                if a.split(".")[0] in self.loaded and not self.hass.services.has_service(*a.split("."))]

    def summary(self):
        automations = self.hass.states.async_all("automation")
        return {"automations": sum(s.state != STATE_UNAVAILABLE for s in automations),
                "invalid": sorted(s.entity_id for s in automations if s.state == STATE_UNAVAILABLE),
                "scripts": len(self.hass.states.async_all("script")),
                "dummies": len(self.dummies) + len(self.plain), "failed": self.failed}

    async def stop(self):
        for patcher in self.patches:
            patcher.stop()
        if self.hass:
            self.hass.set_state(CoreState.not_running)
        self.clock.stop()
        self.temp.cleanup()
