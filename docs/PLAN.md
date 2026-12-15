# Guardian approved implementation and distribution plan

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
Dashboard, Battery Information, Hardware Compatibility and Settings. Settings
covers session-only display and refresh preferences. Provide `guardian status`,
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
- 0.3.0 targets persistent preferences and notifications.
- 0.4.0 targets hardware-specific threshold management.
- 0.5.0 targets optional background monitoring and protections.
- 1.0.0 targets a stable, validated Fedora product. Additional distributions follow separate validation.

Future policies cover configurable minimum and maximum thresholds, a personal
20% to 60% profile, configurable low-battery notifications, user confirmation
before protective actions and a safe fallback when confirmation is absent.
The ASUS hardware reports end-only support. A 20% hardware start limit cannot
be guaranteed. Keep policy, capability checks, preferences, notification,
confirmation, authorization, execution and verification independent. Design for
suspend recovery and coordination with existing power services. Consider GSettings
for desktop preferences, versioned user policy configuration and SQLite for
history. Defer all protection actions, threshold or firmware writes, hibernation,
swapfile, GRUB, resume changes, privileged services and additional distro
implementation.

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
