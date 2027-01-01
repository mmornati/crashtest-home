# A crash test on every change

Your Home Assistant config is in Git. A change is a pull request, and your home pulls what is merged. This
guide puts your home between the two.

```text
branch  ->  pull request  ->  CrashTest  ->  merge  ->  your home pulls it
                                  |
                          red: it stays here
```

[Maple House](../examples/maple-house) is a complete config made this way. To get it: `crashtest demo --copy maple-house`.

## 1. What to commit

```text
.HA_VERSION                  the version you run: the tests use the same one
configuration.yaml, packages/, automations.yaml ...
crashtest/
  devices.json               your devices, from `crashtest import`
  states.json                optional, and only in a private repository: it says who is at home
  scenarios/*.yaml           what you care about
.github/workflows/crashtest.yaml
```

`secrets.yaml` is never read. Do not commit it for the tests.

## 2. The workflow

```yaml
name: CrashTest
on: pull_request
permissions:
  contents: read
jobs:
  crashtest:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: mmornati/crashtest-home@v1
        id: crashtest
      - uses: actions/upload-artifact@v7
        if: always()
        with:
          name: crashtest
          path: ${{ steps.crashtest.outputs.report }}
```

Your config is not at the root of the repository? Add `with: {config: path/to/it}`. Then, in the settings of the
repository, make `crashtest` a required check of `main`: nothing red can reach your home.

The report describes your home. In a public repository, leave out the artifact.

## 3. Show what changes in the house

A YAML diff says what you typed. This one says what your home will do differently. Add a job:

```yaml
  changes:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
        with: {path: after}
      - uses: actions/checkout@v7
        with: {path: before, ref: "${{ github.base_ref }}"}
      - run: |
          mkdir out
          docker run --rm --pull always --network none -v "$PWD/before:/before:ro" -v "$PWD/after:/after:ro" -v "$PWD/out:/out" \
            ghcr.io/mmornati/crashtest-home:$(cat after/.HA_VERSION) \
            diff /before /after /after/crashtest/scenarios --summary /out/changes.md
          cat out/changes.md >> "$GITHUB_STEP_SUMMARY"
```

On Maple House, one line of YAML is corrected, and this is the page of the run:

```diff
+ 12:07 switch.turn_on switch.dehumidifier
```

A cleanup should change nothing here. If it does, you know before your home does.

## 4. Before you upgrade Home Assistant

Change `.HA_VERSION` in a pull request: every scenario is played in the new version. To know in advance, play them
each week in the latest one:

```yaml
name: Next Home Assistant
on:
  schedule: [{cron: "0 6 * * 6"}]
  workflow_dispatch:
permissions:
  contents: read
jobs:
  next:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - id: latest
        run: echo "version=$(curl -fsS https://version.home-assistant.io/stable.json | jq -r .homeassistant.default)" >> "$GITHUB_OUTPUT"
      - uses: mmornati/crashtest-home@v1
        with:
          ha-version: ${{ steps.latest.outputs.version }}
```

An image is published within a day of each version. It tests your automations, not the integrations of your devices.

## 5. After a bad surprise

1. Play the evening again: in `crashtest ui`, do what happened, until the home does the wrong thing.
2. Press *Save scenario*, with what you expected. It is red.
3. Correct the config until it is green, and commit both.

The same surprise cannot be merged again. This is how the scenarios of a home grow: one per story, not one per
automation. To start with more, `crashtest suggest` writes drafts.

## 6. Then, your home

Nothing changes in how you deploy: the Git pull add-on, a webhook, Argo CD, Flux. They follow `main`, and `main` is
green. Keep your usual `check_config` too: it knows your custom integrations, CrashTest Home does not.

On another CI, [the container is enough](ci.md).
