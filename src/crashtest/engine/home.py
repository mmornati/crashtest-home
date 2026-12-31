"""An exported home, running in the real Home Assistant core."""
import logging
import tempfile
from datetime import UTC, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from homeassistant.const import EVENT_CALL_SERVICE, EVENT_STATE_CHANGED, STATE_UNAVAILABLE
from homeassistant.core import Context, CoreState, callback
from homeassistant.setup import async_setup_component
from homeassistant.util import slugify

from . import compat
from .clock import Clock
from .dummies import KINDS

BOOT = timedelta(minutes=10)
EVENT_AUTOMATION = "automation_triggered"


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
        self.recorder.add("log", level=record.levelname.lower(), logger=record.name, text=record.getMessage())


def provided_by(logic):
    """Entity ids the config itself computes: never dummies."""
    ids = {f"sensor.{key}" for key in logic.get("utility_meter", {})}
    for block in logic.get("template", []):
        for value in block.values():
            for item in value if isinstance(value, list) else [value]:
                if isinstance(item, dict) and item.get("default_entity_id"):
                    ids.add(item["default_entity_id"])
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
        self.own = set()  # contexts of the tester's own actions
        self.temp = tempfile.TemporaryDirectory(prefix="crashtest-")

    async def start(self, given=None):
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

        # Computed sensors first: `sun` or `template` would load `sensor` without them.
        for domain in ("homeassistant", "persistent_notification", *KINDS, "sun"):
            await self._setup(domain, {domain: self.logic[domain]} if domain in self.logic else {})
        await self._add_dummies(given or {})
        # Automations last, once everything they look at exists.
        for domain in sorted(self.logic, key=lambda d: (d in ("script", "automation"), d == "automation", d)):
            if domain not in KINDS:
                await self._setup(domain, {domain: self.logic[domain]})
        await self.clock.settle()
        self._patch(compat.stub_services(hass, {*hass.services.async_services(), *KINDS} - {"notify"}))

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
            domain = entity_id.split(".")[0]
            if domain in KINDS:
                dummy = KINDS[domain](entity_id, self.snapshot["dummies"].get(entity_id, {}))
                if entity_id in given:
                    dummy.become(given[entity_id])
                by_domain.setdefault(domain, []).append(dummy)
                self.dummies[entity_id] = dummy
            else:
                self.plain[entity_id] = str(given.get(entity_id, "unknown"))
                self.hass.states.async_set(entity_id, self.plain[entity_id])
        for domain, entities in by_domain.items():
            await compat.add_entities(self.hass, domain, entities)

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

    @callback
    def _on_automation(self, event):
        self.recorder.add("automation", event.context, entity_id=event.data.get("entity_id"),
                          name=event.data.get("name"), trigger=event.data.get("source"))

    # --- what a tester can do -------------------------------------------------
    async def set(self, entity_id, value):
        domain = entity_id.split(".")[0]
        if entity_id in self.dummies:
            self.dummies[entity_id].become(value)
            self.dummies[entity_id].write()
        elif entity_id in self.plain:
            if value != STATE_UNAVAILABLE:
                self.plain[entity_id] = str(value)
            self.hass.states.async_set(entity_id, str(value))
        elif domain.startswith("input_") and self.hass.states.get(entity_id):
            service, data = {
                "input_boolean": (f"turn_{value}", {}),
                "input_select": ("select_option", {"option": value}),
                "input_datetime": ("set_datetime", {"datetime": value}),
                "input_button": ("press", {}),
            }.get(domain, ("set_value", {"value": value}))
            context = Context()
            self.own.add(context.id)
            await self.hass.services.async_call(
                domain, service, {"entity_id": entity_id, **data}, blocking=True, context=context)
        else:
            raise ValueError(f"{entity_id} is not a dummy: computed by your config, or unknown")
        await self.clock.settle()

    async def lose(self, entity_id):
        if entity_id not in self.dummies and entity_id not in self.plain:
            raise ValueError(f"{entity_id} is not a dummy: computed by your config, or unknown")
        await self.set(entity_id, STATE_UNAVAILABLE)

    async def restore(self, entity_id):
        """Back with the value it had."""
        if entity_id in self.dummies:
            self.dummies[entity_id]._attr_available = True
            self.dummies[entity_id].write()
        elif entity_id in self.plain:
            self.hass.states.async_set(entity_id, self.plain[entity_id])
        else:
            raise ValueError(f"{entity_id} is not a dummy")
        await self.clock.settle()

    async def fire(self, event_type, data=None):
        self.hass.bus.async_fire(event_type, data or {})
        await self.clock.settle()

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
