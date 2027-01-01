# Maple House

An invented home, in the shape of a real one: 23 automations in packages, 40 devices, 9 rooms.
Use it to try CrashTest Home before you export your own.

```sh
crashtest demo                    # in the browser
crashtest demo --copy maple-house # your own copy, to change and break
```

It is also a model for a config in Git: scenarios in `crashtest/scenarios`, the list of devices in
`crashtest/devices.json`, and a [workflow](.github/workflows/crashtest.yaml) that plays everything on
each pull request.

## What is wrong with this house

Three ordinary bugs, left on purpose. `crashtest check` finds them. Try it before you read on.

1. **The dehumidifier stays off after a glitch of the meter.** It waits for the surplus to go
   *from off to on*. After one lost minute, it goes from *unavailable* to on. One scenario is red
   because of it. In `packages/energy.yaml`, remove `from: "off"`.
2. **Nobody is told that the garage is open.** The sensor was renamed
   `binary_sensor.garage_door_contact`. The automation of 22:45 still reads the old name.
3. **The consumption of the house fails** each time the meter or the inverter is lost: its template has
   no `availability`.
