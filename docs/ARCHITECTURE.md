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

A countdown is available only in the simulator, only with a configured simulated
action, a warning-window mode, confirmed unplugged telemetry, and explicit
timeout opt-in. Loss of telemetry or a policy change cancels it. AC cancels
the entire episode. Acknowledgment, snooze, or a simulated dispatch ends the
countdown. The controller has no live power-action adapter.

The profile library and charging policy are platform-independent. The simulator
saves its profile library and active selection in a versioned JSON file next to
the regular preferences, with separate storage and atomic writes. An update
checks the prior saved revision under a lock before replacing it. The native
editor and Dashboard share the active preview profile.

A session override changes only the requested charging mode. The simulated
adapter independently reports observed mode and maximum charge, and the UI
uses matching readback to show the effective charging mode. The Dashboard's
verified-limit battery state additionally requires synthetic verification,
connected simulated AC and an idle battery at the target. Closing the window
drops the override. No charging adapter is instantiated for live controls in
this milestone.
