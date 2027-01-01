"""Everything that leans on Home Assistant internals. If a release breaks us, fix it here."""
from random import Random
from unittest.mock import patch

from homeassistant import auth, bootstrap, config_entries, loader
from homeassistant.core import HomeAssistant
from homeassistant.core_config import async_process_ha_core_config
from homeassistant.helpers import event, update_coordinator
from homeassistant.helpers.entity_component import DATA_INSTANCES


async def create(folder: str, time_zone: str) -> HomeAssistant:
    """The part of HA's bootstrap that comes before the integrations."""
    hass = HomeAssistant(folder)
    hass.config.skip_pip = True
    loader.async_setup(hass)
    hass.config_entries = config_entries.ConfigEntries(hass, {})
    await bootstrap.async_load_base_functionality(hass)
    hass.auth = await auth.auth_manager_from_config(hass, [], [])
    # A made-up location: enough for sun and zones, says nothing about the house.
    await async_process_ha_core_config(hass, {
        "name": "crashtest", "time_zone": time_zone, "latitude": 50.6, "longitude": 3.1,
        "elevation": 20, "unit_system": "metric", "currency": "EUR", "country": "FR"})
    return hass


async def add_entities(hass, domain, entities):
    await hass.data[DATA_INSTANCES][domain].async_add_entities(entities)


def steady_jitter():
    """HA spreads its timers over a random fraction of a second. Draw it apart: any
    library using `random` in between would otherwise move every automation."""
    event.randint = update_coordinator.randint = Random(0).randint


def no_server():
    """`http` is a dependency of `automation`: let it load, never listen."""
    from homeassistant.components.http.server import HomeAssistantHTTP

    async def nothing(*_):
        return None
    # Recent versions take the port while loading (`async_bind`), before they start.
    names = [n for n in ("async_bind", "start") if hasattr(HomeAssistantHTTP, n)]
    return patch.multiple(HomeAssistantHTTP, **dict.fromkeys(names, nothing))


def intercept_services(hass, handle):
    """Give `handle(domain, service, data, target, context, wants_answer)` a look at
    every action first. It returns (True, answer) when it took care of it."""
    services = type(hass.services)
    real = services.async_call

    async def async_call(registry, domain, service, service_data=None, blocking=False, context=None,
                         target=None, return_response=False):
        taken, answer = await handle(domain, service, {**(service_data or {}), **(target or {})}, context,
                                     return_response)
        if taken:
            return answer
        return await real(registry, domain, service, service_data, blocking, context, target, return_response)
    return patch.object(services, "async_call", async_call)


async def put_in_areas(hass, areas, entities):
    """`target: {area_id: ...}` and area templates work on the dummies too."""
    from homeassistant.helpers import area_registry, entity_registry
    registry, known = area_registry.async_get(hass), entity_registry.async_get(hass)
    ids = {area: registry.async_create(name).id for area, name in areas.items()}
    for entity_id, area in entities.items():
        if area in ids and known.async_get(entity_id):
            known.async_update_entity(entity_id, area_id=ids[area])
    return {area: made for area, made in ids.items() if area != made}
