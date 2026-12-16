# Roadmap

The first Fedora alpha includes the GNOME app, CLI, profile editor, optional
monitor and authenticated charging service. The following work remains.

1. Verify profile selection, authentication cancellation and the real discharge
   warning through the desktop. Check notification visibility while locked.
2. Test temporary full charging and recovery after unplug, service failure,
   sleep and reboot. Measure driver rounding and hysteresis on more devices.
3. Validate native inhibit on hardware exposing it. Keep threshold-based pause
   experimental until interruption and restoration are repeatable.
4. Test power actions separately on prepared systems, including a supervised
   hibernate and resume cycle with explicit approval.
5. Validate signed COPR distribution on Fedora 45 x86_64. Require a clean
   install and upgrade for each additional target before claiming support.

See the [hardware matrix](HARDWARE_SUPPORT.md) and [test history](PROGRESS.md).
