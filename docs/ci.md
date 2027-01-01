# In CI, with a config in Git

```yaml
- uses: actions/checkout@v7
- uses: mmornati/crashtest-home@main
  id: crashtest
- uses: actions/upload-artifact@v7
  if: always()
  with:
    name: crashtest
    path: ${{ steps.crashtest.outputs.report }}
```

It reads `.HA_VERSION`, plays `crashtest/scenarios/` and writes a summary on the run
page. `report.html` in the artifact opens without a server: every scenario can be
watched again. The container has no network and the config is mounted read-only.

Without the action, on any CI:

```sh
docker run --rm --network none -v "$PWD:/config:ro" -v "$PWD/out:/out" \
  ghcr.io/mmornati/crashtest-home:$(cat .HA_VERSION) \
  run /config /config/crashtest/scenarios --report /out
```

## Without a scenario

```sh
crashtest check /config --report out/
```

It needs nothing but your config. It looks for automations that Home Assistant refuses,
entities and actions that do not exist, and errors on an ordinary day. Then it loses each
device that your config uses, one at a time. It plays `crashtest/scenarios` too, if you
have some, and lists the automations that none of them makes run.

- `--strict` exits with 1 when something is broken: for a CI.
- `--deep` also loses each device in the middle of each scenario. Slow, and the best way
  to find what never recovers.

Entities that do not exist are only found with the list of your devices, just below.

## Your devices

`.storage` knows your devices but must not be in Git: it holds tokens. Where Home
Assistant runs, make a clean list, read it, and commit it as `crashtest/devices.json`:

```sh
crashtest devices /config -o devices.json
```

It has names, rooms, units and options. No unique id, token or coordinate. Addresses
found in names become `address_1`, except in entity ids that your config already names:
the command lists those.
Do it again when you add devices.

`crashtest states http://homeassistant.local:8123 -o states.json` (token in
`HA_TOKEN`) gives a realistic start. That file tells who is at home: commit it only
in a private repository, or keep it for yourself.

## What a pull request changes

```sh
git worktree add ../main main
crashtest diff ../main . crashtest/scenarios --summary changes.md
```

Every scenario is played on both, and only the actions that differ are shown:

```diff
+ 13:07 switch.turn_on switch.dehumidifier
```

With a real day, it also finds what no scenario thought of:

```sh
crashtest day http://homeassistant.local:8123 --start 2026-12-15T00:00:00+01:00
crashtest diff ../main . --day day.json
```

`day.json` tells how you live. Keep it out of public repositories.

## Before a Home Assistant upgrade

Play the same scenarios with the image of the next version. The smoke boot says that
Home Assistant starts; this says that your automations still do the same thing.
