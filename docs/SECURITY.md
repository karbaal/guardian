# Security and privacy

The desktop and CLI run as the user and read the kernel power supply class,
udev properties and UPower through D-Bus. The D-Bus adapter uses enumeration
and property reads. The foreground monitor and optional user service subscribe
to relevant system signals. Tests use synthetic hardware data. CLI output omits serials and unique
device identifiers. It may show standard battery names such as BAT0.

## Live protection boundaries

The Fedora charging unit can only write the fixed end-threshold and supported
charging-behavior attributes for a validated internal battery. New operations
require Polkit administrator authentication from an active local session.
Polkit checks the unique system bus sender and determines its session. The
service checks the original sender UID again after authentication before a
write. GNOME supplies the authentication agent for its session. Automatic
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
