# Getting started

From nothing to a first scenario on your own home, in about ten minutes, plus the first
download. [Watch it done](https://mmornati.github.io/crashtest-home/video/start/) in 80
seconds (voice: elevenlabs.io).

You need Docker, and a terminal on Linux or macOS (on Windows, use WSL). Nothing is
installed in your Home Assistant, and nothing is ever written to it.

Only curious? This opens an invented home at http://127.0.0.1:8321, with three bugs to find:

```sh
docker run --rm --pull always -p 127.0.0.1:8321:8321 ghcr.io/mmornati/crashtest-home:2026.12.4 demo --host 0.0.0.0
```

## 1. A copy of your config

Make a directory, and put a copy of your Home Assistant config in `config`:

```text
my-home/
  config/
    configuration.yaml
    automations.yaml
    ...
```

With the Samba or SSH add-on, copy what is in `/config`. If your config is in Git, clone
it there. Leave out the database, the backups and `secrets.yaml`: they are not used.

Everything below is typed in `my-home`.

## 2. The command

Take the version your Home Assistant runs (Settings, About), from 2026.10 on:

```sh
crashtest() {
  docker run --rm -e HA_TOKEN --user "$(id -u):$(id -g)" -v "$PWD:/work" \
    ghcr.io/mmornati/crashtest-home:2026.12.4 "$@"
}
crashtest --version
```

The function lives as long as the terminal. The first time, Docker downloads about 700 MB.
Later, `docker pull` with the same name brings our newest release.

## 3. Your devices

Without them, your config is a list of ids: no names, no rooms, and no way to tell
that an entity does not exist.

In Home Assistant, open your profile, then Security, and make a long-lived access token.
The user must be an administrator. Then:

```sh
printf 'Token: '; read -rs HA_TOKEN; export HA_TOKEN
crashtest import http://192.168.1.10:8123 --config config -o config/crashtest
unset HA_TOKEN
```

Use the IP address: inside Docker, `homeassistant.local` is often not found. The
command only asks questions. It writes two files, and [what they hold](ci.md#your-devices)
matters if your config is public. Then delete the token.

## 4. What is wrong today

```sh
crashtest check config --report report
```

Two to three minutes for a large home. Open `report/report.html`. Start from the top:

- **Entities that do not exist**: renamed or removed, and something still reads them.
- **Errors on an ordinary day**: nothing was lost, and it fails all the same.
- **Breaks when a device is lost**: a template or an automation that does not expect
  `unavailable`.

Correct one in your config, copy it again, and run the command again.

## 5. Play with it

```sh
docker run --rm -p 127.0.0.1:8321:8321 --user "$(id -u):$(id -g)" -v "$PWD:/work" \
  ghcr.io/mmornati/crashtest-home:2026.12.4 \
  ui config --scenarios config/crashtest/scenarios --host 0.0.0.0
```

Open http://127.0.0.1:8321. Under another name than `localhost` or an address, the interface
refuses to answer: add `--allow-host that-name`. Ctrl+C in the terminal stops it. The interface is in English
or French, as your browser asks: change it at the top right. Now ask your home a question you have
wondered about:

1. Find a device, and change it. Your automations react in *What happened*.
2. Press *Next action* to go to the next thing your home does, or *+1 h*.
3. Click an action to see why it happened.
4. Pick another device, choose what you expect from it, and press *Check*.
5. Give it a name, and press *Save scenario*.

That is your first scenario. It is a small YAML file in `config/crashtest/scenarios`. In
*Scenarios*, play it again after each change:

![A scenario that fails: the dehumidifier does not come back after the meter was lost](scenario.png)

## 6. More scenarios, without writing them

```sh
crashtest suggest config
```

It tries each automation that no scenario makes run, and writes drafts in `suggested`.
A draft says what your home does today, not what it should do. Read each one, correct
what you expect, and move the good ones to `config/crashtest/scenarios`.

## 7. Before each change

```sh
crashtest run config config/crashtest/scenarios
```

Green: what you care about still works. With a config in Git, [let CI do
it](gitops.md) on each pull request.

## When it does not work

| | |
|---|---|
| `manifest unknown` from Docker | there is no image for this version. They start at 2026.10.0, and a new one comes within a day |
| `import` cannot connect | try the IP address, with `http://` and the port. Is `https` needed? |
| Many devices are `unknown` | `config/crashtest/states.json` is missing: do step 3 |
| An automation does nothing | its conditions may not be met, or it waits for something that the simulation does not play: [what is real and what is fake](how-it-works.md) |
| Something else | [open an issue](https://github.com/mmornati/crashtest-home/issues), with a small home that shows it. Reports and `states.json` describe your home: do not attach them |
