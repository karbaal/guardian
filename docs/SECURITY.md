# Security and privacy

Guardian runs as the desktop user and reads the kernel power supply class,
udev properties and UPower through D-Bus. The D-Bus adapter uses enumeration
and property reads. Monitoring subscribes to relevant signals in the desktop
process. Tests use synthetic hardware data. CLI output omits serials and unique
device identifiers. It may show standard battery names such as BAT0.

Future privileged operations require a narrow authorization boundary, inputs
validated against observed capabilities, and explicit checks for completion.
A missing confirmation leaves the system in its current configuration.


## Live protection boundaries

The Fedora charging unit can only write the fixed end-threshold and supported
charging-behavior attributes for a validated internal battery. New operations
require Polkit administrator authentication from an active session. Automatic
charging restoration is limited to the verified pre-override state authorized
at override start. The private root-owned journal is used to reconcile
interruptions. Treat ambiguous ownership, missing data, and readback
mismatches as errors. Never pass user paths or commands to the charging unit.

The user monitor has no root privileges. It uses existing logind permissions,
respects blocking inhibitors, and claims a dispatch before contacting logind.
Automatic actions default to off and need explicit profile authorization.
Simulation starts without the monitor client or charging service. Swap,
bootloader, Secure Boot, firmware and resume changes require separate user
authorization.
