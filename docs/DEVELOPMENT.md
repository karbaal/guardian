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

Open **Settings → Developer Mode → Adjust simulated readings**. The simulator
starts at 21%, discharging, with AC disconnected. Change the simulated charge to 20% to
trigger one alert. Change it to 19% to confirm that the alert does not repeat.
Return to 21%, enable simulated AC power and reduce the charge to 20%.
Disconnect simulated AC to start a new discharge episode. Change the simulated
state to exercise charging, full and idle cases. Use **Protection → Test
Notification** to verify desktop delivery independently of battery state.

In the profile editor, set **Acknowledgment** to Standard, Persistent, or
Strict. Click **Protection → Preview Low-Battery Warning** to trigger the
selected mode on synthetic readings. While a persistent warning is open,
toggle simulated AC in Settings to verify cancellation. In Strict mode type
`CONTINUE` before using **Continue Working** or **Snooze for 5 Minutes**.
Select an action and explicitly allow it after timeout in the simulator
profile to show the countdown. **Cancel Automatic Action** stops the
countdown and leaves the warning open. Any action dispatch is reported with a
simulation toast.

For profile review, open **Protection** and select Desk, Balanced, Travel, or
Custom. Use **New Profile** or the card’s three-dot menu to edit thresholds, icons,
notifications and simulated protective options. The card border and **Active**
badge mark the selected profile. Preview profiles and selection survive
restart in the separate `simulation-profiles.json` file. The **Dashboard
preview** selector in **Settings → Developer Mode** offers charging, simulated
verified limit, discharging, low, critical, full, and unavailable presets. Reopen
Dashboard after selecting a preset. Use **Adjust simulated readings** to
compare AC connected and disconnected, or a verified and unverified limit.
With simulated AC connected, use **Pause Charging**, **Resume Charging**, or
**Charge to 100%** directly under **Dashboard → Charging controls**.
**Simulated charging hardware** lets you turn off individual capabilities or
fail the next readback. Unplugging
requests a return to the profile. A failed restoration remains visible for
manual retry. Closing the simulator discards all overrides.

For layout review, check the Dashboard at 100%, 60%, 20%, and 5%. The simulator
supplies synthetic health, power and capacity readings. Toggle **Battery
readings unavailable** to preview missing data. At narrow widths the navigation
moves to the bottom bar. The desktop follows the GNOME appearance. GTK tests
exercise both color schemes with application-local overrides.

Developer Mode appears only in the simulator, which labels the window,
measurements and alerts as simulated. It uses in-memory readings and overrides and starts without initializing any hardware
adapter or system battery monitor. The helper is available in the source checkout.
