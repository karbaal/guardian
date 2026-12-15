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
Automatic updates can be paused for the session in Settings. Pending
warnings keep snapshot collection active so external power can cancel them.

The GTK navigation has Dashboard, Protection and Settings pages. Dashboard
summaries retain the same widgets during snapshot refreshes and keep available
detail measurements in an expander. Settings opens a diagnostics dialog with
the shared threshold and measurement formatting used by the CLI. Measurement
sources are collapsed on entry. Notes and threshold evidence retain the
distinction between configured, driver-reported and calculated readings.

The low-battery state machine tracks one unresolved episode across system
batteries and selects the lowest qualifying discharging reading. The shared
policy controls eligibility, acknowledgment, snooze, and automatic-action
cancellation. GTK presents a standard notification or a nonmodal, transient
Libadwaita warning window, plus one notification for discoverability. In the
live app that notification can reopen the existing window.
Live settings persist the threshold and acknowledgment mode in
`$XDG_CONFIG_HOME/karbaal-guardian/preferences.json`, with `~/.config` as the
default configuration root. Profiles in the simulator persist their own mode.

On GNOME Wayland, the compositor decides whether to focus a window. Guardian
presents a warning once and supports a user-initiated activation from the
notification. The warning uses ordinary keyboard focus within its own window.
Window dismissal requests do not acknowledge an active warning. Continue,
Snooze, or an explicitly selected simulated power action are the response paths.
Other windows and system input stay available.
[Wayland XDG activation](https://wayland.app/protocols/xdg-activation-v1)

The simulator still owns a separate foreground countdown and uses separate
profile storage and fake hardware. Real profiles use the same domain types
and versioned storage with atomic, revision-checked writes. The first live
profile inherits the prior warning preferences. An explicit selection or an
edit that changes the selected limit saves the requested policy and starts
charging verification. Loading the saved selection at startup only reads hardware.

## Fedora charging service

The package installs a system-bus-activated service that exposes charge
capabilities, explicit profile application, and bounded overrides. Polkit
checks the caller’s unique system bus name for each new request. The service
discovers a single internal battery, opens only allowlisted sysfs attributes
within the kernel device tree, and verifies writes with readback. The Linux
interface represents percentages. Hardware-specific ranges and rounding may
remain unknown until the driver reports an observed value. UPower-managed
thresholds and known competing charge services block writes. Firmware
enforcement and the cause of later drift remain separate evidence.

An override journal in a private systemd state directory records the original
setting, requested change, device identity, owner, boot, and deadline before
writing. Restore only the recorded setting while matching the current device
and expected value. Unplug, completion, expiry, or an explicit cancel can end
an override. A stopped service attempts restoration when ownership is still
known. After reboot, or when state no longer matches, the user sees recovery
status. Profile activation samples the driver before requesting authorization.
A matching supported limit can be verified without a write. After a request,
the desktop waits for a new readback before reporting success. It handles
only one charging change at a time. No GNOME or power-action code runs inside
this system service.

## Fedora graphical-session monitoring

An opt-in systemd user unit owns the live warning state, countdown, and
dispatch. The desktop subscribes to status and submits episode-scoped responses
over the session bus. The service combines UPower signals, kernel power-supply
events, bounded fallback reads, and logind sleep events. Main-window closure
and desktop locking leave the unit running. Graphical logout stops it. Lock
screen notifications remain subject to shell preferences.

Dispatch requires the selected policy, fresh unambiguous battery data,
direct kernel confirmation that AC is disconnected, logind authorization, and
no relevant blocking inhibitor. The service records its claim before handing
off the exact action to logind with noninteractive flags. A restart, policy
change, or suspend interrupts an old countdown. Traceable errors and capability
reasons return through the session API. A future GNOME integration can replace
the presentation or scheduling layer independently of the pure policy and
Fedora charging mechanism.

On a UPower owner change or logind sleep boundary the user monitor invalidates
in-flight samples and clears the pending countdown. Stale telemetry requires a
fresh full countdown. A recorded power dispatch can be cleared only after
confirmed AC or confirmed recovery above its warning threshold. The charging
service records when an override becomes due for restoration, including on
unplug. A short unavailable-controller window can be retried after reconnect
or service restart. A competing writer, a different device, or a failed
readback requires explicit recovery.

Potential upstream work includes more consistent charge-ownership and
readback reporting in UPower, and an OS-managed mechanism for authenticated
sleep policy in a locked graphical session. The source-independent profile
and warning rules can be tested independently of GTK, UPower and logind.
Firmware controls, user-session authorization and persistent swap remain
separate integration boundaries.
