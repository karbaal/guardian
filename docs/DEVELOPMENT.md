# Development

Use Fedora 45 and the system Python. PyGObject, GTK4, Libadwaita, pyudev and UPower
come from Fedora. Install `uv`, then run these commands from the repository root.

```bash
uv venv --system-site-packages --python /usr/bin/python3
uv sync --locked
.venv/bin/ruff format --check .
.venv/bin/ruff check .
.venv/bin/mypy src
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/pytest
```

The GTK test uses the active display or Xvfb. Mocked tests use temporary sysfs
files and fake UPower devices. Run live CLI and GTK smoke tests separately.
See [packaging](PACKAGING.md) for clean Fedora build and lifecycle verification.
