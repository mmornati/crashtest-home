"""Everything that leans on Home Assistant internals. If a release breaks us, fix it here."""
from unittest.mock import patch

from homeassistant import auth, bootstrap, config_entries, loader
from homeassistant.core import HomeAssistant, SupportsResponse
from homeassistant.core_config import async_process_ha_core_config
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


def no_server():
    """`http` is a dependency of `automation`: let it load, never listen."""
    async def start(*_):
        return None
    return patch("homeassistant.components.http.server.HomeAssistantHTTP.start", start)


def stub_services(hass, loaded):
    """Services of integrations that are not loaded: accepted, never sent.

    A missing service of a domain that *is* loaded stays an error: that is a
    typo in the config, exactly what a test should catch.
    """
    services = type(hass.services)
    real = services.async_call

    async def stub(call):
        return {} if call.return_response else None

    async def async_call(registry, domain, service, *args, **kwargs):
        if domain not in loaded and not registry.has_service(domain, service):
            registry.async_register(domain, service, stub, supports_response=SupportsResponse.OPTIONAL)
        return await real(registry, domain, service, *args, **kwargs)
    return patch.object(services, "async_call", async_call)
