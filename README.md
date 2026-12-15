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
