# Changelog

## Unreleased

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
