# How it works

The engine starts Home Assistant's own core in a process of its own, with:

- **a virtual clock**. The event loop, `now()` and every timer share it, so a
  four-hour delay takes milliseconds and still fires at the right second;
- **dummies** in place of devices. They are real entities, so services go through
  Home Assistant's own checks and other automations see the change;
- **your logic**, untouched: automations, scripts, scenes, templates, helpers,
  groups, timers, utility meters, `min_max`, `trend`, `statistics` and the like.

Services of integrations that are not loaded are recorded and never sent. Nothing
listens on a port. The same input gives the same events, to the millisecond and in the same order.

Home Assistant links every action to what started it. That is how the interface
answers "why".

## Files

| | |
|---|---|
| `src/crashtest/export.py`, `devices.py`, `states.py`, `day.py` | read a home. No Home Assistant needed |
| `src/crashtest/engine/` | runs inside Home Assistant, in its own process |
| `src/crashtest/engine/compat.py` | everything that leans on Home Assistant internals |
| `src/crashtest/simulation.py` | talks to that process, in JSON lines |
| `src/crashtest/scenario.py`, `chaos.py`, `diff.py` | what to play |
| `src/crashtest/report/`, `server.py`, `ui/` | show it |

## Limits

- **Not the hardware.** Radio, Wi-Fi, latency and the integrations themselves are not
  there. A custom integration is replaced like any other.
- **Dummies are polite.** Real devices lag, repeat themselves and freeze. Turn each
  real incident into a scenario.
- **No physics.** A heater does not heat. Use `react` or `set`.
- **Device conditions and actions** without an entity are not simulated: conditions
  are false and actions only recorded. The export says so.
- **Not simulated**: Node-RED, AppDaemon, pyscript, dashboards, `history_stats` and
  other sensors that read the database, and template or group helpers made in the
  interface. These become dummies.
- **Entity ids built in templates** (`'sensor.' ~ room`) are only known with
  `devices.json`.
