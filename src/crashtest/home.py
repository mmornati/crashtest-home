"""Boot the real Home Assistant core on an exported home."""
import logging
import tempfile
from datetime import UTC, timedelta
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from homeassistant import auth, bootstrap, config_entries, loader
from homeassistant.const import EVENT_CALL_SERVICE, STATE_UNAVAILABLE
from homeassistant.core import CoreState, HomeAssistant, SupportsResponse, callback
from homeassistant.core_config import async_process_ha_core_config
from homeassistant.helpers.entity_component import DATA_INSTANCES
from homeassistant.setup import async_setup_component
from homeassistant.util import slugify

from .clock import Clock
from .dummies import KINDS

BOOT = timedelta(minutes=10)


class Log(logging.Handler):
    def __init__(self):
        super().__init__(logging.WARNING)
        self.records = []

    def emit(self, record):
        self.records.append(f"{record.levelname} {record.name}: {record.getMessage()}")


class Home:
    def __init__(self, snapshot, start, loop, time_zone=None):
        self.snapshot = snapshot
        self.time_zone = time_zone or snapshot.get("time_zone") or "UTC"
        self.begin = start.replace(tzinfo=ZoneInfo(self.time_zone)).astimezone(UTC)
        self.clock = Clock(loop, (self.begin - BOOT).astimezone(ZoneInfo(self.time_zone)))
        self.dummies, self.plain, self.calls, self.log = {}, {}, [], Log()
        self.temp = tempfile.TemporaryDirectory(prefix="crashtest-")

    async def start(self, given=None):
        folder = Path(self.temp.name)
        for name, text in self.snapshot["files"].items():
            path = (folder / name).resolve()
            if not path.is_relative_to(folder.resolve()):
                raise ValueError(f"unsafe path in snapshot: {name}")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        root = logging.getLogger()
        root.handlers = [self.log]
        root.setLevel(logging.WARNING)

        self.hass = hass = HomeAssistant(str(folder))
        hass.config.skip_pip = True
        loader.async_setup(hass)
        hass.config_entries = config_entries.ConfigEntries(hass, {})
        await bootstrap.async_load_base_functionality(hass)
        hass.auth = await auth.auth_manager_from_config(hass, [], [])
        # A made-up location: enough for sun and zones, says nothing about the house.
        await async_process_ha_core_config(hass, {
            "name": "crashtest", "time_zone": self.time_zone, "latitude": 50.6, "longitude": 3.1,
            "elevation": 20, "unit_system": "metric", "currency": "EUR", "country": "FR"})
        hass.bus.async_listen(EVENT_CALL_SERVICE, self._called)

        # Nothing may leave the sandbox, nor listen on a port.
        async def no_server(*_):
            return None
        self.patches = [patch("homeassistant.components.http.server.HomeAssistantHTTP.start", no_server)]
        for p in self.patches:
            p.start()

        self.failed = []
        logic = self.snapshot["logic"]
        for domain in ("homeassistant", "persistent_notification", *KINDS, "sun"):
            await self._setup(domain, {domain: logic[domain]} if domain in logic else {})
        await self._add_dummies(given or {})
        # Automations last, once everything they look at exists.
        for domain in sorted(logic, key=lambda d: (d in ("script", "automation"), d == "automation", d)):
            if domain not in KINDS:
                await self._setup(domain, {domain: logic[domain]})
        await self.clock.settle()
        self._stub_services()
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
        self.calls.clear()

    async def _setup(self, domain, config):
        if not await async_setup_component(self.hass, domain, config):
            self.failed.append(domain)

    @callback  # else HA runs it in a thread, and the order of the calls is lost
    def _called(self, event):
        self.calls.append((self.clock.now, event.data["domain"] + "." + event.data["service"],
                           dict(event.data["service_data"])))

    async def _add_dummies(self, given):
        # An id the logic itself provides (a template sensor...) is not a dummy.
        # Told apart by default_entity_id / key; the rest is settled at runtime.
        provided = set()
        for block in self.snapshot["logic"].get("template", []):
            for value in block.values():
                for item in value if isinstance(value, list) else [value]:
                    if isinstance(item, dict) and item.get("default_entity_id"):
                        provided.add(item["default_entity_id"])
        for key in self.snapshot["logic"].get("utility_meter", {}):
            provided.add(f"sensor.{key}")
        for domain in ("sensor", "binary_sensor"):
            for item in self.snapshot["logic"].get(domain, []):
                names = [item.get("name")] if item.get("name") else [
                    s.get("friendly_name") or s.get("name") or k for k, s in (item.get("sensors") or {}).items()] + list(item.get("sensors") or {})
                provided.update(f"{domain}.{slugify(str(n))}" for n in names)
        clash = provided & set(given)
        if clash:
            raise ValueError(f"computed by your config, set its sources instead: {sorted(clash)}")
        by_domain = {}
        for entity_id in sorted({*self.snapshot["dummies"], *given} - provided):
            domain = entity_id.split(".")[0]
            spec = self.snapshot["dummies"].get(entity_id, {})
            if domain in KINDS:
                dummy = KINDS[domain](entity_id, spec)
                if entity_id in given:
                    self._put(dummy, given[entity_id])
                by_domain.setdefault(domain, []).append(dummy)
                self.dummies[entity_id] = dummy
            else:
                self.plain[entity_id] = str(given.get(entity_id, "unknown"))
                self.hass.states.async_set(entity_id, self.plain[entity_id])
        for domain, entities in by_domain.items():
            await self.hass.data[DATA_INSTANCES][domain].async_add_entities(entities)

    def _stub_services(self):
        """Integrations that are not loaded: calls recorded, never sent.

        A missing service of a domain that *is* loaded stays an error: that is
        a typo in the config, exactly what a test should catch.
        """
        services = self.hass.services
        real, loaded = type(services).async_call, {*services.async_services(), *KINDS} - {"notify"}

        async def stub(call):
            return {} if call.return_response else None

        async def async_call(registry, domain, service, *args, **kwargs):
            if domain not in loaded and not registry.has_service(domain, service):
                registry.async_register(domain, service, stub, supports_response=SupportsResponse.OPTIONAL)
            return await real(registry, domain, service, *args, **kwargs)
        p = patch.object(type(services), "async_call", async_call)
        p.start()
        self.patches.append(p)

    @staticmethod
    def _put(dummy, value):
        dummy._attr_available = value != STATE_UNAVAILABLE
        if dummy._attr_available:
            dummy.put(value)

    # --- what a scenario can do ---------------------------------------------
    async def set(self, entity_id, value):
        if entity_id in self.dummies:
            self._put(self.dummies[entity_id], value)
            self.dummies[entity_id].write()
        elif entity_id in self.plain:
            self.plain[entity_id] = str(value) if value != STATE_UNAVAILABLE else self.plain[entity_id]
            self.hass.states.async_set(entity_id, str(value))
        elif entity_id.startswith("input_"):
            domain = entity_id.split(".")[0]
            service, data = {
                "input_boolean": (f"turn_{'on' if value in (True, 'on') else 'off'}", {}),
                "input_select": ("select_option", {"option": value}),
                "input_datetime": ("set_datetime", {"datetime": value}),
            }.get(domain, ("set_value", {"value": value}))
            await self.hass.services.async_call(domain, service, {"entity_id": entity_id, **data}, blocking=True)
            self.calls = [c for c in self.calls if c[2].get("entity_id") != entity_id or c[0] != self.clock.now]
        else:
            raise ValueError(f"{entity_id} is not a dummy: computed by your config, or unknown")
        await self.clock.settle()

    async def lose(self, entity_id):
        await self.set(entity_id, STATE_UNAVAILABLE)

    async def restore(self, entity_id):
        """Back with the value it had."""
        if entity_id in self.dummies:
            self.dummies[entity_id]._attr_available = True
            self.dummies[entity_id].write()
        else:
            self.hass.states.async_set(entity_id, self.plain[entity_id])
        await self.clock.settle()

    async def stop(self):
        try:
            for p in getattr(self, "patches", []):
                p.stop()
            if hasattr(self, "hass"):
                self.hass.set_state(CoreState.not_running)
        finally:
            self.clock.stop()
            self.temp.cleanup()
