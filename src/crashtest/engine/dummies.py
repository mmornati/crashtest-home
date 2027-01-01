"""Fake devices.

Real HA entities where a service must go through HA's own checks (KINDS); for
the other domains, a plain state that a few well-known services change (EFFECTS).
"""
from datetime import datetime, timedelta

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.components.calendar import CalendarEntity, CalendarEntityFeature, CalendarEvent
from homeassistant.components.climate import ClimateEntity, ClimateEntityFeature, HVACMode
from homeassistant.components.cover import CoverEntity, CoverEntityFeature
from homeassistant.components.light import ColorMode, LightEntity
from homeassistant.components.number import NumberEntity
from homeassistant.components.select import SelectEntity
from homeassistant.components.sensor import SensorEntity
from homeassistant.components.switch import SwitchEntity
from homeassistant.const import UnitOfTemperature
from homeassistant.util import dt as dt_util

UNAVAILABLE = "unavailable"


class Dummy:
    _attr_should_poll = False
    frozen = False

    # HA caches `_attr_*` values and drops the cache on assignment, but only for
    # attributes its own classes declare: the ones that change are set in reset().
    def __init__(self, entity_id, spec):
        self.entity_id = entity_id
        if spec.get("area"):  # only registered entities can be in an area
            self._attr_unique_id = f"crashtest_{entity_id}"
        self._attr_name = spec.get("name") or entity_id.split(".")[1]
        self._attr_available = True
        self._attr_extra_state_attributes = {}
        self.spec = spec
        self.reset(spec.get("capabilities") or {})

    def reset(self, capabilities):
        pass

    def put(self, value):
        raise NotImplementedError

    def become(self, value):
        """A state, "unavailable" (which keeps the last one for later), or a
        dict of attributes with an optional `state`."""
        if isinstance(value, dict):
            attributes = {k: v for k, v in value.items() if k != "state"}
            self._attr_extra_state_attributes = {**self._attr_extra_state_attributes, **attributes}
            if "state" not in value:
                return
            value = value["state"]
        self._attr_available = value != UNAVAILABLE
        if self._attr_available:
            self.put(value)

    def write(self):
        if not self.frozen:
            self.async_write_ha_state()


class Sensor(Dummy, SensorEntity):
    def reset(self, capabilities):
        self._attr_native_value = None
        self._attr_native_unit_of_measurement = self.spec.get("unit")

    def put(self, value):
        if value in ("unknown", None):
            self._attr_native_value = None
            return
        if self.spec.get("unit"):
            try:
                float(value)
            except (TypeError, ValueError):
                raise ValueError(f"{self.entity_id} is in {self.spec['unit']}: {value!r} is not a number") from None
        self._attr_native_value = value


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
    def reset(self, capabilities):
        super().reset(capabilities)
        modes = {ColorMode(m) for m in capabilities.get("supported_color_modes") or ["color_temp", "hs"]}
        self._attr_supported_color_modes = modes
        self._attr_color_mode = sorted(modes)[0]
        self._attr_brightness = self._attr_color_temp_kelvin = self._attr_hs_color = None
        if ColorMode.COLOR_TEMP in modes:
            self._attr_min_color_temp_kelvin, self._attr_max_color_temp_kelvin = 2000, 6500

    async def async_turn_on(self, **kwargs):
        if self._attr_color_mode != ColorMode.ONOFF:
            self._attr_brightness = kwargs.get("brightness", self._attr_brightness or 255)
        if "color_temp_kelvin" in kwargs:
            self._attr_color_mode, self._attr_color_temp_kelvin = ColorMode.COLOR_TEMP, kwargs["color_temp_kelvin"]
        if "hs_color" in kwargs:
            self._attr_color_mode, self._attr_hs_color = ColorMode.HS, kwargs["hs_color"]
        await super().async_turn_on()


class Cover(Dummy, CoverEntity):
    _attr_supported_features = (CoverEntityFeature.OPEN | CoverEntityFeature.CLOSE
                                | CoverEntityFeature.STOP | CoverEntityFeature.SET_POSITION)

    def reset(self, capabilities):
        self.put(0)

    def put(self, value):
        self._attr_is_opening, self._attr_is_closing = value == "opening", value == "closing"
        if value in ("opening", "closing"):  # on its way, wherever it was
            self._attr_is_closed = False
            return
        position = {"open": 100, "closed": 0}.get(value, value)
        if position == "unknown":
            self._attr_current_cover_position = self._attr_is_closed = None
            return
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
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_supported_features = ClimateEntityFeature.TARGET_TEMPERATURE | ClimateEntityFeature.PRESET_MODE

    def reset(self, capabilities):
        self._attr_hvac_modes = [HVACMode(m) for m in capabilities.get("hvac_modes") or HVACMode]
        self._attr_hvac_mode = HVACMode.OFF
        self._attr_native_target_temperature = 19.0
        self._attr_preset_mode = "none"
        self.known = "preset_modes" in capabilities
        self._attr_preset_modes = list(capabilities.get("preset_modes") or ["none"])

    async def async_handle_set_preset_mode_service(self, preset_mode):
        if not self.known:  # only seen in the YAML: any mode will do
            self._attr_preset_modes = list(dict.fromkeys([*self._attr_preset_modes, preset_mode]))
        await super().async_handle_set_preset_mode_service(preset_mode)

    def put(self, value):
        self._attr_hvac_mode = None if value == "unknown" else HVACMode(value)

    def forget(self, *names):
        """A service was called: what the scenario imposed no longer holds."""
        self._attr_extra_state_attributes = {
            k: v for k, v in self._attr_extra_state_attributes.items() if k not in names}

    async def async_set_hvac_mode(self, hvac_mode):
        self._attr_hvac_mode = hvac_mode
        self.write()

    async def async_set_temperature(self, temperature=None, hvac_mode=None, **kwargs):
        self.forget("temperature")
        if temperature is not None:
            self._attr_native_target_temperature = temperature
        if hvac_mode:
            self._attr_hvac_mode = hvac_mode
        self.write()

    async def async_set_preset_mode(self, preset_mode):
        self.forget("preset_mode")
        self._attr_preset_mode = preset_mode
        self.write()


class Number(Dummy, NumberEntity):
    def reset(self, capabilities):
        self._attr_native_value = None
        self._attr_native_min_value = capabilities.get("min", -1e6)
        self._attr_native_max_value = capabilities.get("max", 1e6)
        self._attr_native_step = capabilities.get("step", 0.01)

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
            self._attr_options = list(dict.fromkeys([*self._attr_options, option]))
        await super().async_handle_select_option(option)

    def put(self, value):
        value = None if value == "unknown" else value
        if value is not None and value not in self._attr_options:
            self._attr_options = [*self._attr_options, value]
        self._attr_current_option = value

    async def async_select_option(self, option):
        self._attr_current_option = option
        self.write()


class Calendar(Dummy, CalendarEntity):
    """Its value is a list of events: {summary, start, end}, in local time."""
    _attr_supported_features = CalendarEntityFeature.CREATE_EVENT

    def reset(self, capabilities):
        self.events = []

    def put(self, value):
        if isinstance(value, str):  # "unknown", "on", "off": the events decide
            return
        self.events = sorted((self.parse(e) for e in value), key=lambda e: e.start_datetime_local)

    @staticmethod
    def parse(event):
        def moment(text):
            text = str(text)
            if len(text) == 10:
                return datetime.fromisoformat(text).date()
            return datetime.fromisoformat(text).replace(tzinfo=dt_util.get_default_time_zone())
        start = moment(event["start"])
        end = moment(event["end"]) if event.get("end") else start + timedelta(hours=1)
        return CalendarEvent(start=start, end=end, summary=event.get("summary", ""),
                             description=event.get("description"), location=event.get("location"))

    @property
    def event(self):
        now = dt_util.now()
        return next((e for e in self.events if e.end_datetime_local > now), None)

    async def async_get_events(self, hass, start_date, end_date):
        return [e for e in self.events if e.end_datetime_local > start_date and e.start_datetime_local < end_date]

    async def async_create_event(self, **kwargs):
        self.events.append(CalendarEvent(start=kwargs["dtstart"], end=kwargs["dtend"], summary=kwargs["summary"],
                                         description=kwargs.get("description"), location=kwargs.get("location")))
        self.events.sort(key=lambda e: e.start_datetime_local)
        self.write()


KINDS = {"sensor": Sensor, "binary_sensor": BinarySensor, "switch": Switch, "light": Light, "cover": Cover,
         "climate": Climate, "number": Number, "select": Select, "calendar": Calendar}

ON_OFF = {f"{d}.turn_{s}": s for d in ("fan", "siren", "humidifier", "remote", "media_player", "water_heater")
          for s in ("on", "off")}
EFFECTS = {
    **ON_OFF, "lock.lock": "locked", "lock.unlock": "unlocked", "lock.open": "open",
    "vacuum.start": "cleaning", "vacuum.pause": "paused", "vacuum.stop": "idle", "vacuum.return_to_base": "returning",
    "lawn_mower.start_mowing": "mowing", "lawn_mower.pause": "paused", "lawn_mower.dock": "docked",
    "valve.open_valve": "open", "valve.close_valve": "closed", "update.install": "off",
    "media_player.media_play": "playing", "media_player.media_pause": "paused", "media_player.media_stop": "idle",
    "media_player.play_media": "playing", "alarm_control_panel.alarm_disarm": "disarmed",
    **{f"alarm_control_panel.alarm_arm_{m}": f"armed_{m}" for m in ("away", "home", "night", "vacation")},
}
# Services that carry the attribute they change: fan.set_percentage has `percentage`.
SETTERS = ("percentage", "preset_mode", "oscillating", "direction", "volume_level", "source", "humidity", "temperature",
           "fan_speed", "position")


def effect(action, data, state):
    """What a service does to a plain state: (new state, changed attributes) or None."""
    domain, service = action.split(".")
    if service == "toggle":
        return ("off" if state == "on" else "on"), {}
    if action == "text.set_value":
        return data.get("value", ""), {}
    if action == "button.press":
        return dt_util.utcnow().isoformat(), {}
    changed = {k: data[k] for k in SETTERS if k in data}
    if action in EFFECTS or changed:
        return EFFECTS.get(action, state), changed
    return None
