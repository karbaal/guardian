# Guardian

A GNOME desktop app and command-line battery monitor for Fedora laptops.
See how much energy your battery holds, check which charge limits the driver
reports, and choose a charging profile for your desk or travel.

**[v0.1.0-alpha.1](https://github.com/karbaal/guardian/releases/tag/v0.1.0-alpha.1)**
is an early preview for Fedora 45. Keep a separate plan for protecting
unsaved work. Power actions and recovery still need hardware testing.

| Dashboard | Protection |
| --- | --- |
| ![Dashboard with battery charge, health and power cards](docs/images/dashboard.png) | ![Protection page with Desk, Balanced, Travel and Custom profiles](docs/images/protection.png) |

Both screenshots show the real GTK interface with simulated battery data.

## Install on Fedora 45

Use a new directory. The release includes an unsigned noarch RPM, a source
RPM for rebuilding and SHA-256 checksums. Checksums detect corruption but
cannot independently authenticate the publisher.

```bash
base=https://github.com/karbaal/guardian/releases/download/v0.1.0-alpha.1
rpm=karbaal-guardian-0.1.0-0.1.alpha.1.fc45.noarch.rpm
curl -fLO "$base/$rpm" &&
  curl -fLO "$base/SHA256SUMS" &&
  sha256sum --check --ignore-missing SHA256SUMS &&
  sudo dnf install "./$rpm"
```

Open **Guardian** in GNOME or run `guardian-gtk`. The desktop and CLI run
as your user. The RPM also installs a system service for authenticated charge
controls. Background monitoring and automatic power actions start disabled.

## Explore your battery

- **Dashboard** shows charge, power draw and calculated health. Expand
  **Battery Details** for energy, capacity and cycle count when available.
- **Settings → Hardware Diagnostics** separates kernel readings, UPower
  settings and udev defaults. Configured values can differ from active limits.
- **Protection** offers editable Desk (60%), Balanced (80%), Travel (100%)
  and custom profiles. Selecting a live profile can request administrator
  authentication to change the end limit. Check the driver readback after
  applying a profile. A saved selection alone cannot confirm a change.
- **Low-battery alerts** range from a notification to a persistent window
  or typed acknowledgment. Keep Guardian open or enable **Protection →
  Advanced settings → Background monitoring** for the graphical session.

The CLI provides read-only access to readings and build information.

```bash
guardian --version
guardian status
guardian battery info
guardian charge status
guardian diagnose
```

## Hardware support and limitations

| Capability | Evidence for this alpha |
| --- | --- |
| Live monitoring | Tested on Fedora 45 x86_64 with GNOME. Available fields depend on the driver. |
| End limits | Authenticated service requests and driver readback verified on one laptop. Charging resumed at a 100% limit and stopped above an 80% limit. The original 60% limit was restored. |
| Profile switching | GTK requests and error handling tested with fixtures. Full desktop authentication and cancellation still need hardware verification. |
| Start limit and native pause | Unsupported on the test device. An end threshold alone does not provide native pause. |
| Temporary full charge | Recovery tested in simulation. Automatic restoration and persistence across reboot or sleep remain unverified on hardware. |
| Warnings and power actions | Warning logic and countdowns tested with simulated readings. Real low-charge delivery, lock-screen visibility and hibernate/resume still need verification. |

Use notification-only profiles during evaluation. Guardian does not configure
swap or resume. See the [hardware matrix](docs/HARDWARE_SUPPORT.md) and
[security design](docs/SECURITY.md) before enabling additional controls.

## Remove

End active overrides, check the driver limit, disable background monitoring
and close Guardian. Run `sudo dnf remove karbaal-guardian`. User preferences
and charge limits may persist.

## Develop on Fedora

```bash
sudo dnf install git uv python3-devel python3-gobject python3-pyudev gtk4 libadwaita upower
git clone https://github.com/karbaal/guardian.git
cd guardian
uv venv --system-site-packages --python /usr/bin/python3
uv sync --locked
.venv/bin/ruff format --check .
.venv/bin/ruff check .
.venv/bin/mypy src
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/pytest
.venv/bin/python tools/simulate_battery.py
```

The simulator uses synthetic readings and its own profile library. See the
[development guide](docs/DEVELOPMENT.md) and [RPM build guide](docs/PACKAGING.md).

## Roadmap and contributions

Next priorities include desktop authorization, warning delivery, override
recovery and more hardware coverage. See the [roadmap](docs/ROADMAP.md).
Follow the [contribution guide](CONTRIBUTING.md) and use synthetic fixtures.
Remove device identifiers and private paths from issue reports.

[Report vulnerabilities privately](https://github.com/karbaal/guardian/security/advisories/new).
See [SECURITY.md](SECURITY.md) for details.

## License

Guardian is distributed under [GPL-3.0-or-later](LICENSE).
