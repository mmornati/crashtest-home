# In CI, with a config in Git

The reference. For the whole way from a branch to your home, see [A crash test on every change](gitops.md).

```yaml
- uses: actions/checkout@v7
- uses: mmornati/crashtest-home@v1
  id: crashtest
- uses: actions/upload-artifact@v7
  if: always()
  with:
    name: crashtest
    path: ${{ steps.crashtest.outputs.report }}
```

It reads `.HA_VERSION` (or give `ha-version`), plays `crashtest/scenarios/` and writes a summary on the run
page. `report.html` in the artifact opens without a server: every scenario can be
watched again. It describes your home: in a public repository, leave out the artifact.
The container has no network and the config is mounted read-only.

Without the action, on any CI:

```sh
docker run --rm --pull always --network none -v "$PWD:/config:ro" -v "$PWD/out:/out" \
  ghcr.io/mmornati/crashtest-home:$(cat .HA_VERSION) \
  run /config /config/crashtest/scenarios --report /out
```

The image `2026.12.4` holds our newest release for that Home Assistant. `2026.12.4-1.1.2` keeps
the same engine for good; the action asks for its own version first.

## Without a scenario

```sh
crashtest check config --report out/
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

Make a long-lived token of an administrator in Home Assistant (your profile, Security),
put it in `HA_TOKEN`, and from your config directory (from elsewhere, `--config` and `-o`):

```sh
crashtest import http://192.168.1.10:8123
```

It only asks questions, and writes two files in `crashtest/`:

- `devices.json`: names, rooms, units and options. No unique id, token or coordinate.
  Addresses found in names become `address_1`, except in entity ids that your config
  already names: the command lists those. Read it, then commit it. Do it again when you
  add devices.
- `states.json`: what each device said at that moment, so that a home starts from
  something real. It tells who is at home: commit it only in a private repository, or
  keep it for yourself.

Both are used as soon as they are there. Delete the token when you are done.

Without a token, `crashtest devices /config -o devices.json` makes the first file from
`.storage`, where Home Assistant runs.

## First scenarios

```sh
crashtest suggest config -o suggested/
```

For each automation that none of your scenarios makes run, it does what the trigger waits
for, at noon and late in the evening, and writes down what the home does. These are drafts: they
say what happens today, which may be wrong. Read them, correct what you expect, and move
the good ones to `crashtest/scenarios`.

It lists the automations it could not make run: templates, and sensors that your config
computes, need a person.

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
