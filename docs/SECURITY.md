# Security and privacy

Guardian runs as the desktop user and reads the kernel power supply class,
udev properties and UPower through D-Bus. The D-Bus adapter uses enumeration
and property reads. Monitoring subscribes to relevant signals in the desktop
process. Tests use synthetic hardware data. CLI output omits serials and unique
device identifiers. It may show standard battery names such as BAT0.

Future privileged operations require a narrow authorization boundary, inputs
validated against observed capabilities, and explicit checks for completion.
A missing confirmation leaves the system in its current configuration.
