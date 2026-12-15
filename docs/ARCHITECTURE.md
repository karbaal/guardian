# Architecture

The pure core defines snapshots, measurements, threshold evidence and assessment
rules. Linux readers normalize UPower, sysfs and udev observations. The Fedora
composition provides those readers to a shared snapshot service through a
platform contract. The CLI and GTK use a common formatting module. Native imports
are deferred until Fedora integrations are used.

Snapshots reconcile named system batteries using UPower telemetry with field-level
sysfs fallback. A health estimate uses a complete pair of capacity readings from
one source in matching units. Threshold classification retains all source values
alongside capability evidence and activation state.

The desktop subscribes to device changes and UPower ownership changes on the
system bus. One worker collects snapshots, with refresh requests coalesced during
collection. The GTK thread renders snapshots and schedules reconciliation.
Automatic updates can be paused for the session.
