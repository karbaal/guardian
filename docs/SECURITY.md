# Security and privacy

The desktop and CLI run as the user and read the kernel power supply class,
udev properties and UPower through D-Bus. The D-Bus adapter uses enumeration
and property reads. The foreground monitor and optional user service subscribe
to relevant system signals. Tests use synthetic hardware data. CLI output omits serials and unique
device identifiers. It may show standard battery names such as BAT0.

## Live protection boundaries

The Fedora charging unit can only write the fixed end-threshold and supported
charging-behavior attributes for a validated internal battery. Polkit authorizes
new operations against the original unique system bus sender. The source
policy requires fresh administrator authentication for active local sessions
and for callers outside a local seat. Polkit's allow_any covers all such
callers, including remote and sessionless processes. It grants no implicit or
retained permission. Inactive local sessions remain denied. The earlier local release 13 denied
allow_any outright. On denial, the service uses logind for diagnostics only.
Explicit profile changes and retries use interactive Apply when the driver
needs a change. The service passes AllowUserInteraction to Polkit. The
noninteractive method remains available for older clients. Startup and
periodic status reads never request authentication.
The service checks the original sender UID again after authorization before a
write. Guardian runs as the signed-in user and GNOME handles credentials. Automatic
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
