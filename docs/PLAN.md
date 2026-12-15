# Guardian approved implementation and distribution plan

The read-only MVP and simulation milestones below are historical. The approved
Fedora real-protection milestone is tracked in [Architecture](ARCHITECTURE.md)
and [Progress](PROGRESS.md).

Guardian is an independent Karbaal open-source desktop application. Initial
development targets a read-only Fedora MVP on Fedora 45. The permanent project
directory is `~/Projects/guardian`. Verify that the destination is empty before
relocating the existing main-branch repository, preserve Git metadata, and use
this location for subsequent development. Use GPL-3.0-or-later with the full
GPLv3 license, SPDX identifiers and package metadata.

## Foundation and architecture

Use Python 3.12+, GTK4, Libadwaita, PyGObject, Gio D-Bus, the kernel power supply
class, pyudev, argparse, pytest, Ruff, mypy and uv. Use a Fedora system Python
virtual environment with native bindings and locked development dependencies.
Separate pure typed domain models and capability policies, hardware adapters,
Fedora composition, shared monitoring services, CLI and GTK presentation. Define
hardware and platform contracts. Use native interfaces and keep dependencies
injectable. Defer SQLite, Polkit and dedicated systemd services until needed.

## Monitoring, compatibility and interfaces

Discover all present system batteries and exclude peripherals. Match by validated
native names. Prefer UPower for battery readings and external power, with sysfs
fallback. Expose percentage, charging state, current energy and power, full and
design capacity, and cycle count when available. Normalize units and keep charge
and energy distinct. Estimate health as full divided by design capacity in
compatible units and preserve estimates above 100%. Handle missing, inaccessible
and malformed observations explicitly. Use bounded read operations, structured
logging and source attribution. Diagnostics exclude serials, unique hardware IDs
and unrelated machine data.

Assess start and end capabilities independently as supported, unsupported,
unavailable, unknown or conflicting. Preserve kernel-reported limits, UPower
settings and activation, udev defaults and observation times. Use both end-threshold
test laptop observations as regressions. Sysfs reported end limits of
60% and later 100%, with no start attribute. Udev and UPower reported 75/80%.
UPower reported disabled thresholds and support mask 2 on the later inspection.
Explain configured versus observed differences and leave firmware enforcement
unknown. Investigate passively and record that the reason for the change is unknown.

Monitor UPower property and device signals and owner changes. Reconcile every
60 seconds and use a 15-second fallback when UPower is unavailable. Coalesce
refreshes, keep I/O off the GTK thread and clean up on shutdown. Deliver updates
within two seconds of receipt under normal conditions. Use adaptive GNOME
navigation and accessible controls, light and dark appearance, gettext-ready
English strings and explicit loading, missing and error states. The pages are
Dashboard, Protection and Settings. Dashboard contains expandable battery
measurements. Settings opens Hardware Diagnostics and holds session preferences. Provide `guardian status`,
`guardian battery info`, `guardian diagnose` and `guardian charge status` in a
headless CLI and launch the desktop with `guardian-gtk`.

## Identity and Fedora packaging

Provisional product identity is Guardian by Karbaal. Use `karbaal-guardian` for
the Python distribution and RPM, `karbaal_guardian` for imports, and
`io.github.karbaal.Guardian` for the application ID, desktop entry and AppStream
metadata. Centralize identifiers where practical. The generic PyPI name is
occupied and several existing battery projects have similar names. Recheck
registry and executable conflicts, branding and control of the Karbaal GitHub
namespace before final identity and publication. Missing public registry entries
leave availability provisional.

Use Fedora Python RPM macros, generated Python dependencies and explicit native
dependencies. Build a noarch binary RPM where feasible and a source RPM. Ship the
desktop entry, original icon, AppStream metadata, license and documentation.
Validate metadata, review package lint and verify source archives, dependencies,
CLI and application-menu launch. Test installation, upgrade and removal in clean
isolated Fedora environments. Keep generated artifacts outside Git. Support Fedora
45 initially. Add maintained Fedora releases only after successful build and
integration testing.

## Local public-release preparation

Prepare the README, contribution guide, security reporting policy, privacy-aware
bug and hardware templates, changelog, release notes and checklists. Prepare
least-privilege GitHub Actions for lint, type checks, pytest, mocked hardware,
GTK, metadata validation and RPM/SRPM builds and inspection. Document SemVer,
reviewed local tags and GitHub Releases. Prepare COPR automation from reviewed
revisions, clean builds on declared targets, repository setup, installation,
upgrades, removal, failure handling and rollback.

Document future official Fedora review and maintenance, Ubuntu and Debian
packages, and Arch AUR PKGBUILDs. Evaluate Flatpak's GNOME runtime, read-only
sysfs visibility, udev metadata, narrowly scoped UPower system-bus access, host
systemd and portals, and future authorized operations through a separately
installed host service. Public repositories, pushes, releases, package
publication, COPR actions and source or diagnostic uploads require explicit
authorization. Privileged host modification requires explicit authorization.

## Roadmap

- 0.1.0 delivers the read-only Fedora MVP.
- 0.2.0 prepares native packaging, CI, identity and COPR distribution.
- 0.3.0 targets the GTK redesign, preview profile editor, simulated manual
  charging overrides, and persistent notification preferences.
- 0.4.0 targets hardware-specific threshold and manual charging management.
- 0.5.0 targets optional background monitoring and protections.
- 1.0.0 targets a stable, validated Fedora product. Additional distributions follow separate validation.

## Protection profiles and charging overrides

The current GTK milestone is simulation-only. Provide editable Desk, Balanced,
Travel and Custom profiles, with local preview persistence, native editing
dialogs and separate charging controls on the Dashboard. Editor settings cover
notification enablement and threshold, a protective action, confirmation timeout
and explicit timeout authorization. Selecting a profile changes the simulated
notification policy and charge target without scheduling a power action.
Duplicating a profile clears its timeout opt-in. The separately saved real
low-battery notification setting is preserved.

Keep four kinds of state independent.

| State | Role |
|---|---|
| Saved profile and active selection | Durable user intent. Overrides never edit it. |
| Temporary charging override | A session request that takes precedence for charging only. The profile still supplies the notification and protective policy. |
| Observed hardware state | Fresh, source-attributed threshold and charging-behaviour readback. The app displays mismatches as unverified. |
| Effective policy | The selected profile plus any valid override, filtered through capabilities and authorization. A requested charging mode is shown as effective only after matching readback. |

Pause and resume are separate capabilities from a configurable end threshold.
For a future authorized Fedora implementation, first probe the driver for
`charge_behaviour` or another documented, verifiable inhibit interface. Require
supported inhibit and auto modes before exposing pause/resume. Do not use
forced discharge. A temporary 100% target requires separate end-threshold
support and a verified restoration path. Use a narrowly scoped Polkit-backed
mechanism only where needed. Re-read mode and relevant thresholds after each
operation. Surface access denial, missing devices, competing values and
mismatches. Never infer firmware enforcement from successful sysfs readback.

On cancellation, AC loss, reaching full (if chosen), or expiry (if chosen),
return to the currently selected profile. Pause also ends on AC loss. Simulation
discards overrides when the window closes. Before enabling real overrides,
define an ownership and recovery record for interrupted operations, with boot
identity, any applicable deadline and the last verified state. After restart,
resume or reboot, inspect actual state before offering reconciliation. Never
replay an override or report that the profile was restored based solely on a
saved record. A failed restoration remains visible and available for explicit
retry. Do not keep retrying automatically after a mismatched readback.

Low-battery events use a per-profile acknowledgment mode. Standard uses
a shell notification. Persistent and Strict use a nonmodal warning window
with an actionable notification. Strict gates dismissal only, so a user
can always choose a configured action without typing. The compositor controls
focus and stacking. Do not use global hooks, grabs or overlays. The foreground
app groups alerts by episode and cancels pending action on AC, uncertain power
telemetry, profile changes, acknowledgment, or snooze.

Later protective actions require separate authorization and an availability
check at dispatch. Default to notification only and cancel on timeout. Honor
automatic fallback only when explicitly enabled for an available action.
Runtime compatibility, user-session background monitoring, and live testing
require separate approval. Keep the existing restrictions on swap, GRUB, resume,
firmware configuration and privileged or disruptive host changes.

## Milestones and acceptance

Track relocation, foundation, architecture docs, core, sysfs and udev, Fedora
UPower, capability assessment, monitoring, CLI, GTK, integration verification,
desktop assets, Fedora RPM, lifecycle testing, contributor and release docs, CI,
COPR and future distribution docs, and final local release review. Combine
related changes into coherent Conventional Commits. Before committing, run
relevant tests, Ruff, mypy, diff checks, staged review and secret checks. Report
commit hashes, checks and remaining work. Preserve history and use local Git only.

Test domain validation, normalized units and health, fake sysfs and udev, mocked
UPower errors and events, all five states and both ASUS fixtures, reconnection
and cleanup, all four headless commands, GTK launch/navigation/live updates and
missing data. Verify read-only behavior, diagnostic privacy and package contents.
The definition of done includes a reproducible installation, live Fedora GNOME
launch, accurate sourced readings, all automated checks, local packaging and
lifecycle validation, synchronized docs, a clean Git tree and GPL licensing.
