# Scenarios

A YAML file holds one scenario or a list. For completion in your editor, run
`crashtest schema > crashtest.schema.json` and put this on the first line:

```yaml
# yaml-language-server: $schema=./crashtest.schema.json
```

## The scenario

| Key | |
|---|---|
| `scenario` | what should happen, in one sentence |
| `start` | local date and time. Season and weekday matter: choose them |
| `time_zone` | default: the one of your config, else UTC |
| `given` | the home at the start: devices and `input_*` helpers |
| `respond` | what services answer |
| `react` | ties between devices |
| `watch` | only print events that contain one of these words |
| `steps` | what happens |

Devices not in `given` start with the state in `crashtest/states.json` if you have
one, else `unknown` (sensors) or `off`.

## Steps

| Step | |
|---|---|
| `set: {entity: value}` | change devices or helpers |
| `lose: entity`, `restore: entity` | unavailable, then back with its last value. A list works too |
| `lose: {network: mqtt}` | the same for every device of one integration. Needs `crashtest/devices.json` |
| `freeze: entity`, `unfreeze: entity` | it keeps saying the same thing, whatever really happens: a dead sensor, a stuck relay. Then it catches up |
| `wait: 1h30min` | let time pass. Every timer on the way runs |
| `until: "05:30"` | go to the next 05:30. Keep the quotes |
| `event: {type: x, data: {}}` | fire an event |
| `mqtt: {topic: a/b, payload: {}}` | receive an MQTT message |
| `device: {device_id: x, type: y, subtype: z}` | a device trigger without entity, such as a button pressed twice |
| `respond: {service: answer}` | change what a service answers from now on |
| `expect: {entity: value}` | check states |
| `expect_template: {"{{ ... }}": value}` | check what a template gives |
| `expect_called: {action: x, times: 1, ...}` | check an action, with part of its data |
| `expect_not_called: {action: x}` | the opposite |
| `forget_calls: true` | count calls from here |

## Values

```yaml
- set:
    sensor.temperature: 21.5
    switch.heater: on
    climate.bedroom: {state: heat, current_temperature: 17.5}   # with attributes
    input_datetime.last_run: -3h                                # three hours ago
    calendar.holidays: [{summary: Skiing, start: 2026-02-14, end: 2026-02-21}]
- expect:
    sensor.temperature: "> 20"      # also <, >=, <=
    sensor.humidity: 40..60
    climate.bedroom: not off
```

What your config computes (template sensors, groups) cannot be set: set what it
reads.

## Services that answer, are slow, or fail

```yaml
respond:
  weather.get_forecasts: {weather.home: {forecast: [{temperature: 31}]}}
  ai.ask: {answer: "yes", after: 90s}
  switch.turn_on: {fail: The plug does not answer}
```

`fail` also works on the devices the simulator does play.

## Ties between devices

Fake devices know nothing of each other. A plug that is off draws nothing:

```yaml
react:
- when: {switch.pump: off}
  set: {sensor.pump_power: 0}
```

## Good to know

- A dead sensor often keeps its last value for hours: that is `freeze`. `lose` is the
  kind case.
- In the interface, *Open it in Live* plays a scenario and goes on from there. Remove a
  step, add others, save. A file with several scenarios or with comments is never written
  over: the changed scenario goes in a new file.
- Write scenarios that can fail. Break the automation on purpose once, and check
  that the scenario turns red.
- YAML anchors (`&home`, `*home`, `<<:`) work inside a file.
