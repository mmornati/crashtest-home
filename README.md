# CrashTest Home

*Break your smart home before it breaks on you.*

Runs your real Home Assistant automations, unmodified, in the real Home Assistant
core, against fake devices ("dummies") and a clock you control. Lose a sensor,
cross a threshold, jump four hours: see what your home does.

**Status: prototype.** Not affiliated with Home Assistant.

## Try it

Use the Python version your Home Assistant release needs (3.14 for 2026.12).

```sh
uv venv --python 3.14 && uv pip install -e ".[run]" "homeassistant==2026.12.4"

.venv/bin/crashtest run examples/demo-home examples/scenarios   # 1 passes, 1 fails on purpose
.venv/bin/crashtest export /path/to/ha/config -o my.home.json   # your home, read-only
.venv/bin/crashtest run my.home.json my-scenarios/
```

`run` also takes the config directory itself, which is what you want in CI. It
exits with 1 when a scenario fails.

## Scenarios

| Step | Effect |
|---|---|
| `set: {entity: value}` | change a dummy or an `input_*` helper |
| `lose: entity` / `restore: entity` | unavailable / back with its last value |
| `wait: 1h30min` / `until: "05:30"` | move the clock, running every timer on the way |
| `event: {type: x, data: {}}` | fire an event (a Zigbee button...) |
| `expect: {entity: state}` | check a state |
| `expect_called` / `expect_not_called` | check an action, with part of its data |
| `forget_calls: true` | start counting calls again |

A dead sensor often keeps its last value for hours instead of becoming
unavailable: for that one, just `wait` without setting it.

## What is real, what is fake

- **Real**: automations, scripts, templates, helpers, groups, timers, utility meters,
  `min_max`, `trend`, `statistics`...
- **Fake**: every device. Services of integrations that are not loaded are recorded,
  never sent. No port is opened.
- `export` never opens `secrets.yaml` and never writes to the config directory. The
  snapshot still describes your home (entity names, automations): keep it private.

## Known limits

- MQTT, calendar and device triggers do not work yet.
- Dummies in domains other than sensor, binary_sensor, switch, light, cover, climate,
  number and select are plain states: services do not change them.
- Without `.storage` in the config directory, devices are guessed from the YAML: no
  units, no real options, first state `unknown` or `off`.
- Helpers made in the UI are read from `.storage`, except template / group ones.
- No physics: a running dehumidifier does not dry the cellar.
