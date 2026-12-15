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
**Settings → About Guardian** shows the product version, RPM release, build
commit, developer, license and operating system. Run `guardian --version` for
the current CLI build. In Hardware Diagnostics and `guardian diagnose`, the
running build and the RPM currently installed on disk appear independently.

## Protection

Edit and select profiles in **Protection**. The first live profile inherits the
existing notification threshold and acknowledgment preference. The selected
profile and its limits are saved independently of simulation.

Select **Desk**, **Balanced**, **Travel**, or a custom profile in **Protection**
to apply its charge limit. If the driver already reports the requested limit,
Guardian verifies it without a write. If administrator authentication is
required, complete the GNOME system prompt when selecting the profile.
After cancellation, use **Authorize and Apply** to retry. The source policy
requires administrator authentication in active local and seatless sessions.
An authentication agent must be available. Release 13 still denies seatless
requests. The Protection page and Dashboard show the
request outcome alongside the driver readback. Use **Apply Charge Limit** to
retry or reconcile a changed threshold. Opening Guardian restores the saved selection.
**Settings → Hardware Diagnostics** shows service error details. Charging
behavior and threshold persistence depend on the driver and firmware.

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
