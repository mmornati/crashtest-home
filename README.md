# CrashTest Home

*Break your smart home before it breaks on you.*

Runs your real Home Assistant automations, unmodified, in the real Home Assistant
core, against fake devices ("dummies") and a clock you control. Lose a sensor,
cross a threshold, jump four hours: see what your home does.

**Status: prototype.** Not affiliated with Home Assistant.

## Try it

Use the Python version your Home Assistant release needs (3.14 for 2026.12).

```sh
uv venv --python 3.14 && uv pip install -e ".[run,dev]" "homeassistant==2026.12.4"

.venv/bin/crashtest run examples/demo-home examples/scenarios   # 1 passes, 1 fails on purpose
.venv/bin/crashtest export /path/to/ha/config -o my.home.json   # your home, read-only
.venv/bin/crashtest run my.home.json my-scenarios/
```

`run` also takes the config directory itself, which is what you want in CI. It
exits with 1 when a scenario fails. `-v` adds state changes and HA warnings;
`--record DIR` writes one `run.json` per scenario: every event, with the one that
caused it.

### Your devices

`.storage` knows your devices, but it holds tokens and is not in Git. Where Home
Assistant runs, make a clean list and commit it as `crashtest/devices.json`:

```sh
crashtest devices /config -o devices.json
```

It keeps names, areas, units and options. Never ids, addresses, tokens or
coordinates. Without it, devices are guessed from the YAML.

### Docker

`docker/Dockerfile` adds the engine to the official image of one HA version:

```sh
docker build --build-arg HA_VERSION=2026.12.4 -f docker/Dockerfile -t crashtest-home .
docker run --rm --network none -v "$PWD:/work:ro" crashtest-home run examples/demo-home examples/scenarios
```

`docker/check.sh` compares its runs with a recorded reference.

## Develop

```sh
.venv/bin/ruff check . && .venv/bin/pytest
```

- `src/crashtest/engine/` runs inside Home Assistant, in its own process, because
  the clock is changed for the whole process. `compat.py` holds everything that
  leans on HA internals.
- The rest needs no Home Assistant: `simulation.py` talks to that process,
  `scenario.py` plays the YAML, `report/` shows the result.

## Scenarios

A file holds one scenario or a list. `watch: [word]` limits what is printed.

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
- Devices start as `unknown` or `off`, unless the scenario says otherwise in `given`.
- Helpers made in the UI are known, except template / group ones.
- No physics: a running dehumidifier does not dry the cellar.

## License

Apache-2.0
