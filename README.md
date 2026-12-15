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

**Dashboard** shows battery charge, charging status, health, power, and
Guardian's alert status. Expand **Battery Details** for capacity, energy, and
cycle readings when available. Open **Settings → Hardware Diagnostics** for
threshold evidence, source availability, and expandable measurement sources.

## Protection preview

**Protection** offers Desk (60% maximum, 20% warning), Balanced (80%, 20%),
Travel (100%, 15%), and Custom profiles. In the simulator you can edit and
save profiles, create or duplicate them, and try temporary charging overrides
from the Dashboard. The preview library is separate from the real notification
preference. Use the [simulator](docs/DEVELOPMENT.md#battery-notification-simulation)
to try these controls and the seven Dashboard states.

## Low-battery notifications

In the desktop app, open **Protection → Low-battery notifications**. Guardian
alerts at 20% by default while a battery is discharging and external power
is not reported connected. Set a different percentage there, or click
**Test Notification** to send a sample GNOME notification. The threshold
is saved in your user preferences. Notifications run while Guardian is open.
The Protection page marks charge limit management, automatic power actions,
and background monitoring as unavailable.

Each battery alerts once per discharge episode. A reading above the threshold
or a connection to external power starts a new episode. If Guardian opens while
the battery is already low and discharging, it can alert on the first reading.

See [Development](docs/DEVELOPMENT.md) for the battery simulation.
