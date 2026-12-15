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

GTK integration tests use the active display or Xvfb. Mocked tests use temporary sysfs
files and fake UPower devices. Run live CLI and GTK smoke tests separately.
See [packaging](PACKAGING.md) for clean Fedora build and lifecycle verification.

## Battery notification simulation

From the source checkout, launch the simulator with the development environment.

```bash
.venv/bin/python tools/simulate_battery.py
```

Open **Settings → Battery simulation**. The simulator starts at 21%,
discharging, with AC disconnected. Change the simulated charge to 20% to
trigger one alert. Change it to 19% to confirm that the alert does not repeat.
Return to 21%, enable simulated AC power and reduce the charge to 20%.
Disconnect simulated AC to start a new discharge episode. Change the simulated
state to exercise charging, full and idle cases. Use **Protection → Test
Notification** to verify desktop delivery independently of battery state.

For layout review, check the Dashboard at 100%, 60%, 20%, and 5%. The simulator
supplies synthetic health, power and capacity readings. Toggle **Battery
readings unavailable** to preview missing data. At narrow widths the navigation
moves to the bottom bar. The desktop follows the GNOME appearance. GTK tests
exercise both color schemes with application-local overrides.

The simulator labels the window, measurements and alerts as simulated. It uses
in-memory readings and preferences and starts without initializing any hardware
adapter or system battery monitor. The helper is available in the source checkout.
