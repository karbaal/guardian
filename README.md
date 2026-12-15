# Guardian

Guardian monitors and protects laptop batteries on Fedora. See the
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
profile status, and charging controls when the Fedora package and hardware support them. Expand **Battery Details** for capacity, energy, and
cycle readings when available. Open **Settings → Hardware Diagnostics** for
threshold evidence, source availability, and expandable measurement sources.

## Protection

Edit and select profiles in **Protection**. The first live profile inherits the
existing notification threshold and acknowledgment preference. The selected
profile and its limits are saved independently of simulation.

From an active local GNOME session, select **Dashboard → Charging controls →
Apply Charge Limit** and complete the system administrator prompt. The selected
limit is verified when the driver reports the same value. If they differ, the
Dashboard and Protection page show the selected target and the observed limit.
Remote sessions can monitor the battery. To apply a limit, open Guardian at the
laptop. **Settings → Hardware Diagnostics** shows charging service error
details. Charging behavior and persistence depend on the driver and firmware.

Pause and Resume require a driver that supports both charging inhibit and
automatic behavior. **Charge to 100%** requires a verified lower profile limit
to restore. Unplugging or cancelling restores the prior setting, and every
override has a three-hour maximum. The charging controls show when an
interrupted override requires explicit recovery.

## Low-battery alerts

Enable **Protection → Advanced settings → Background monitoring** to continue
protection with the window closed or GNOME locked. It starts at graphical login
when enabled. Desktop notification visibility follows GNOME settings.

- **Standard** uses a desktop notification, with controls accessible from
  Guardian when the warning is active.
- **Persistent**, the default, adds a warning window when Guardian is open.
- **Strict** requires typing `CONTINUE` before acknowledgment or snooze.

Profiles default to notification only. To allow an unattended action, select
the desired action, set the timeout, and explicitly enable **Allow action after
timeout** in that profile. Guardian rechecks battery, power, authorization, and
inhibitors at dispatch. A blocked or authentication-required action is shown
as unavailable for unattended dispatch. See [hibernation compatibility](docs/HARDWARE_SUPPORT.md#hibernation-on-fedora).

The [simulator](docs/DEVELOPMENT.md#battery-notification-simulation) uses a
separate profile library and synthetic interfaces.
