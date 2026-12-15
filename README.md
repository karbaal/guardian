# Guardian

Guardian is a Karbaal project for read-only battery monitoring on Fedora. See the
[approved implementation plan](docs/PLAN.md) and [progress checklist](docs/PROGRESS.md)
for the current status.

Guardian is licensed under [GPL-3.0-or-later](LICENSE).

## Develop on Fedora

Use Fedora's system Python with GTK4, Libadwaita, PyGObject, pyudev and UPower.
Install the project with `uv venv --system-site-packages --python /usr/bin/python3`
followed by `uv sync --locked`.

```bash
.venv/bin/guardian status
.venv/bin/guardian battery info
.venv/bin/guardian diagnose
.venv/bin/guardian charge status
.venv/bin/guardian-gtk
```

See the [hardware notes](docs/HARDWARE_SUPPORT.md) for source interpretation.

## Desktop

**Dashboard** shows battery charge and state, compact health and power cards,
profile status, and direct charging controls on supported previews. Expand **Battery Details** for capacity, energy, and
cycle readings when available. Open **Settings → Hardware Diagnostics** for
threshold evidence, source availability, and expandable measurement sources.

## Protection preview

**Protection** offers Desk (60% maximum, 20% warning), Balanced (80%, 20%),
Travel (100%, 15%), and Custom profiles. In the simulator you can edit and
save profiles from their three-dot menus, create new profiles with
**New Profile**, and try temporary charging overrides from the Dashboard.
Simulation controls appear under **Settings → Developer Mode**. The preview library is separate from the real notification
preference. Use the [simulator](docs/DEVELOPMENT.md#battery-notification-simulation)
to try these controls and the seven Dashboard states.

## Low-battery alerts

Open **Protection → Low-battery notifications** to change the live warning
threshold or acknowledgment mode. The simulator configures these per
profile in the profile editor. The warning threshold defaults to 20%.

- **Standard** sends a native GNOME notification.
- **Persistent**, the default, adds a warning window. Choose **Continue
  Working** or **Snooze for 5 Minutes** to dismiss it.
- **Strict** requires typing `CONTINUE` before either dismissal. A protective
  action chosen explicitly in the simulator can proceed without the phrase.

Guardian shows one warning per low-battery episode while the app is open.
External power cancels the warning and any countdown. Snoozing or continuing
also cancels the countdown. The simulator previews actions such as hibernation
and their optional countdowns. The live app presents alerts only.

See [Development](docs/DEVELOPMENT.md#battery-notification-simulation) to
preview a warning.
