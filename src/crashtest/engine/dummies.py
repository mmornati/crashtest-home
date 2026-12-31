"""Fake devices. Real HA entities where a service must change the state."""
from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.components.climate import ClimateEntity, ClimateEntityFeature, HVACMode
from homeassistant.components.cover import CoverEntity, CoverEntityFeature
from homeassistant.components.light import ATTR_BRIGHTNESS, ColorMode, LightEntity
from homeassistant.components.number import NumberEntity
from homeassistant.components.select import SelectEntity
from homeassistant.components.sensor import SensorEntity
from homeassistant.components.switch import SwitchEntity
from homeassistant.const import UnitOfTemperature


class Dummy:
    _attr_should_poll = False

    # HA caches `_attr_*` values and drops the cache on assignment, but only for
    # attributes its own classes declare: the ones that change are set in reset().
    def __init__(self, entity_id, spec):
        self.entity_id = entity_id
        self._attr_name = spec.get("name") or entity_id.split(".")[1]
        self._attr_available = True
        self.spec = spec
        self.reset(spec.get("capabilities") or {})

    def reset(self, capabilities):
        pass

    def put(self, value):
        raise NotImplementedError

    def become(self, value):
        """`put`, plus "unavailable", which keeps the last value for later."""
        self._attr_available = value != "unavailable"
        if self._attr_available:
            self.put(value)

    def write(self):
        self.async_write_ha_state()


class Sensor(Dummy, SensorEntity):
    def put(self, value):
        self._attr_native_value = None if value == "unknown" else value


class Toggle(Dummy):
    def reset(self, capabilities):
        self._attr_is_on = False

    def put(self, value):
        if value is True or value == "on":
            self._attr_is_on = True
        elif value is False or value == "off":
            self._attr_is_on = False
        elif value == "unknown":
            self._attr_is_on = None
        else:
            raise ValueError(f"{self.entity_id} is on or off, not {value!r}")


class BinarySensor(Toggle, BinarySensorEntity):
    pass


class Switch(Toggle, SwitchEntity):
    async def async_turn_on(self, **kwargs):
        self._attr_is_on = True
        self.write()

    async def async_turn_off(self, **kwargs):
        self._attr_is_on = False
        self.write()


class Light(Switch, LightEntity):
    _attr_color_mode = ColorMode.BRIGHTNESS
    _attr_supported_color_modes = {ColorMode.BRIGHTNESS}

    async def async_turn_on(self, **kwargs):
        self._attr_brightness = kwargs.get(ATTR_BRIGHTNESS, 255)
        await super().async_turn_on()


class Cover(Dummy, CoverEntity):
    _attr_supported_features = (CoverEntityFeature.OPEN | CoverEntityFeature.CLOSE
                                | CoverEntityFeature.STOP | CoverEntityFeature.SET_POSITION)

    def reset(self, capabilities):
        self.put(0)

    def put(self, value):
        position = {"open": 100, "closed": 0}.get(value, value)
        self._attr_current_cover_position = int(position)
        self._attr_is_closed = int(position) == 0

    async def async_open_cover(self, **kwargs):
        self.put(100)
        self.write()

    async def async_close_cover(self, **kwargs):
        self.put(0)
        self.write()

    async def async_set_cover_position(self, position, **kwargs):
        self.put(position)
        self.write()

    async def async_stop_cover(self, **kwargs):
        pass


class Climate(Dummy, ClimateEntity):
    _attr_hvac_modes = list(HVACMode)
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_supported_features = ClimateEntityFeature.TARGET_TEMPERATURE | ClimateEntityFeature.PRESET_MODE

    def reset(self, capabilities):
        self._attr_hvac_mode = HVACMode.OFF
        self._attr_native_target_temperature = 19.0
        self._attr_preset_mode = "none"
        self.known = "preset_modes" in capabilities
        self._attr_preset_modes = list(capabilities.get("preset_modes") or ["none"])

    async def async_handle_set_preset_mode_service(self, preset_mode):
        if not self.known:  # only seen in the YAML: any mode will do
            self._attr_preset_modes = [*{*self._attr_preset_modes, preset_mode}]
        await super().async_handle_set_preset_mode_service(preset_mode)

    def put(self, value):
        self._attr_hvac_mode = HVACMode(value)

    async def async_set_hvac_mode(self, hvac_mode):
        self._attr_hvac_mode = hvac_mode
        self.write()

    async def async_set_temperature(self, temperature=None, **kwargs):
        if temperature is not None:
            self._attr_native_target_temperature = temperature
        self.write()

    async def async_set_preset_mode(self, preset_mode):
        self._attr_preset_mode = preset_mode
        self.write()


class Number(Dummy, NumberEntity):
    _attr_native_min_value, _attr_native_max_value, _attr_native_step = -1e6, 1e6, 0.01

    def reset(self, capabilities):
        self._attr_native_value = None

    def put(self, value):
        self._attr_native_value = None if value == "unknown" else float(value)

    async def async_set_native_value(self, value):
        self._attr_native_value = value
        self.write()


class Select(Dummy, SelectEntity):
    def reset(self, capabilities):
        self._attr_current_option = None
        self.known = "options" in capabilities
        self._attr_options = list(capabilities.get("options") or [])

    async def async_handle_select_option(self, option):
        if not self.known:  # only seen in the YAML: any option will do
            self._attr_options = [*{*self._attr_options, option}]
        await super().async_handle_select_option(option)

    def put(self, value):
        if value not in self._attr_options:
            self._attr_options = [*self._attr_options, value]
        self._attr_current_option = value

    async def async_select_option(self, option):
        self._attr_current_option = option
        self.write()


# Any other domain gets a plain state: automations see it, and the services
# called on it are recorded, but they do not change it.
KINDS = {"sensor": Sensor, "binary_sensor": BinarySensor, "switch": Switch, "light": Light,
         "cover": Cover, "climate": Climate, "number": Number, "select": Select}
