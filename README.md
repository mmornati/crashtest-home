# CrashTest Home

**Break your smart home before it breaks on you.**

CrashTest Home runs your real Home Assistant automations, unmodified, in the real
Home Assistant core, against fake devices and a clock you control. Lose a sensor,
cross a threshold, jump four hours: see what your home does, and why.

![A home in the simulator: the grid meter is lost, and the dehumidifier stops](docs/live.png)

- **Check** the whole home in one command: what is broken, and what a lost device breaks.
- **Explore** in the browser: break things, and follow each action back to its cause.
- **Keep it** as a scenario, and play it on every pull request.
- **Lose or freeze** a device, or a whole network, and find what breaks, or never recovers.
- **Compare two versions** of your config: only the actions that change.

Not affiliated with Home Assistant. Commands and scenarios that work with 1.0 keep
working until 2.0.

## Try it

With Docker, on the demo home of this repository:

```sh
docker run --rm -p 127.0.0.1:8321:8321 -v "$PWD/examples/demo-home:/config:ro" \
  ghcr.io/mmornati/crashtest-home:2026.12.4 ui /config --host 0.0.0.0
```

Then open http://127.0.0.1:8321. It runs on PCs, on a Raspberry Pi (64-bit) and on
Apple computers. The image tag is the Home Assistant version: take
yours. For your own home, replace the path by your config directory. It is only
ever read, and `secrets.yaml` is never opened.

Without Docker, use the Python that your Home Assistant needs (3.14 for 2026.12):

```sh
(cd ui && npm ci && npm run build)
uv venv --python 3.14 && uv pip install -e ".[run]" "homeassistant==2026.12.4"
.venv/bin/crashtest ui examples/demo-home --scenarios my-scenarios/
```

## Your own home

**[Getting started](docs/start.md)**: from nothing to a first scenario, in about 20
minutes. In short, with a copy of your config in `config/`:

```sh
crashtest import http://192.168.1.10:8123 --config config -o config/crashtest   # your devices, once
crashtest check config                                                          # what is wrong
crashtest suggest config                                                        # first scenarios
```

## A scenario

```yaml
- scenario: The meter drops out for a minute, the dehumidifier comes back
  start: 2026-06-15 12:00:00
  steps:
  - set: {sensor.grid_power: -1500}
  - wait: 6min
  - lose: sensor.grid_power
  - wait: 1min
  - restore: sensor.grid_power
  - wait: 1h
  - expect: {switch.dehumidifier: on}
```

`crashtest run <config> <scenarios>` plays them, at the same time, and exits with 1
if one fails. [All the steps](docs/scenarios.md).

## Commands

| Command | What it does |
|---|---|
| `crashtest ui` | your home in the browser |
| `crashtest check` | analyse the whole home, without writing anything |
| `crashtest run` | play scenarios, with a report for people and one for CI |
| `crashtest chaos` | lose the devices one by one |
| `crashtest diff` | what changes between two versions of a config |
| `crashtest import` | read your devices and their states from your Home Assistant |
| `crashtest suggest` | write first scenarios for the automations that have none |
| `crashtest devices`, `states` | the two halves of `import`, the first one without a token |
| `crashtest day` | read a real day in the history, to play it again with `diff` |
| `crashtest export` | the whole home in one file |
| `crashtest schema` | JSON Schema of scenarios, for your editor |

## Is it a staging environment?

For the logic, yes: automations, scripts, templates and helpers, in the exact
version you run. For the rest, no. It says nothing about radio problems, about an
integration that changed, or about dashboards. [What is real and what is
fake](docs/how-it-works.md).

## More

- [Getting started](docs/start.md)
- [Scenarios](docs/scenarios.md)
- [In CI, with a config in Git](docs/ci.md)
- [How it works, and its limits](docs/how-it-works.md)
- [Contributing](CONTRIBUTING.md)

Apache-2.0.
