# Product requirements

Guardian gives Fedora desktop users a live view of battery condition,
power source, and charge threshold evidence. The CLI exposes the same data in a
graphical-session-independent form. Users can inspect each system battery, see
missing or conflicting information, and distinguish measured values from an
estimated capacity health percentage.

Verify usability on GNOME, correct units and source attribution, the four CLI
commands, and desktop use under ordinary user permissions.

The Fedora package applies configured limits on supported hardware with
authorized writes and verified readback. It exposes pause, resume, and bounded
full-charge overrides only where the driver can verify and restore the
relevant setting. Users can opt into a graphical-session background monitor
and set one explicit low-battery action per profile. Real automatic dispatch
requires fresh telemetry, platform capability, and existing authorization.
See the [approved plan](PLAN.md) and [verification checklist](PROGRESS.md).
