# Changelog

## Unreleased

Security:

- With `--host 0.0.0.0`, as in a container, a web site open in the same browser could make its
  own name point to the interface and read the simulated home. The interface now answers only to
  `localhost`, to an address, and to the names given with `--allow-host`.
- `!include secrets.yaml`, or a link to it among the templates and blueprints, no longer puts
  your secrets in an export.
- `import`, `states` and `day` no longer follow a redirection: your token would have gone along.

Also:

- A scenario that cannot be read is a red line in the report. The others are played.
- The action plays the engine of its own version, and never an old image kept by the runner.
  Images also exist as `<Home Assistant>-<our version>`, which keep the same engine.
- Images made for a new Home Assistant are built from our latest release, not from what is
  being prepared.
- The interface opens at most 8 homes at the same time, and always closes them when the browser
  leaves: some could stay in memory.
- Ctrl+C stops the interface at once, even with a page still open. It took up to a minute.

## 1.1.1

- A scenario no longer stops with "the home never settles" when a wait ends at the very
  instant a `statistics` sensor forgets a sample.

## 1.1.0

- The interface and `report.html` speak French as well as English. They follow your
  browser, and you can choose at the top right. Scenario files do not change.
- [A film](https://mmornati.github.io/crashtest-home/video/start/) shows the getting started guide, in 80 seconds.

## 1.0.0

First release.

- `demo`: an invented home, Maple House, to try everything before you export yours.
- `check`: a whole home analysed in one command.
- `ui`: your home in the browser. Change, lose or freeze devices, follow each action back
  to its cause, save a scenario, change one without YAML.
- `run`, and a GitHub action: scenarios on each pull request, with a report to watch again.
- `import`: devices and states read from a running Home Assistant.
- `suggest`: first scenarios, from what the home does today.
- `chaos`, `diff`, `day`: lose everything in turn, compare two configs, play a real day again.
- Images for each Home Assistant version since 2026.10.0, for PCs and 64-bit ARM.

From here on, commands, scenarios, `devices.json` and the inputs of the action only change
in a compatible way until 2.0. What the interface and its server say to each other may change.
