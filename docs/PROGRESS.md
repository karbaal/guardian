# Progress

- [x] Verify empty destination and relocate the existing Git metadata to `~/Projects/guardian`.
- [x] Record the approved plan.
- [x] Foundation, license and locked development tools.
- [x] Product and architecture documentation.
- [x] Domain, Linux adapters, Fedora and UPower.
- [x] Capability policy and ASUS regressions.
- [x] Shared live monitoring and headless CLI.
- [x] GTK application and live Fedora verification.
- [x] Desktop entry, icon and AppStream metadata.
- [x] Fedora RPM spec, RPM and SRPM builds.
- [x] Isolated RPM installation, upgrade and removal.
- [x] Contributor, security and release preparation.
- [x] GitHub CI, COPR and future distribution documentation.
- [x] Final local readiness review.

## Local verification

- The development wheel installed in a fresh system-Python virtual environment.
  The four CLI commands ran headlessly against the Fedora 45 laptop. The native
  desktop launched on GNOME.
- The 15-test suite passed on GNOME and under Xvfb in the rootless Fedora build
  environment. Ruff and mypy passed.
- The rootless Fedora build produced two noarch RPMs and source RPMs from
  commit `ac35132`. Both release builds used identical source archives.
  Artifacts and checksums are in the ignored `dist/fedora/` directory.
- A separate rootless Fedora container resolved the runtime dependencies,
  installed release 1, upgraded to release 2, verified package contents,
  launched the desktop entry and direct desktop executable, and removed the
  package. Desktop entry and AppStream validation passed.
- RPM lint reported zero errors with its documented Libadwaita filter.
  Remaining warnings covered the local Source0, build container locale and
  the synthetic upgrade release number. AppStream reported pedantic items
  for the provisional mixed-case ID and missing public release history.

Public readiness still depends on identity verification, a confirmed private
security contact and distribution approval. GitHub Actions and COPR are
prepared locally. Fedora 45 x86_64 is the verified environment.

## Low-battery notifications

- [x] Configurable 20% default, per-episode deduplication, and AC suppression.
- [x] Native GNOME notification delivery and Protection test button.
- [x] Labeled development simulator with in-memory battery data and preferences.
- [x] Automated policy, preference, and GTK integration coverage.

## GTK interface redesign

- [x] Dashboard, Protection and Settings navigation with a narrow bottom bar.
- [x] Battery indicator, charge, state, health, power and alert status on the
  Dashboard. Detailed measurements and diagnostic sources are expandable.
- [x] Preserve read-only monitoring, notifications, diagnostics and the four CLI
  commands. Present future protection controls as unavailable.
- [x] Verify simulated 100%, 60%, 20% and 5% readings, charging and discharging,
  unavailable readings, wide light and narrow dark layouts on Fedora GNOME.
- [x] Run all 25 tests on the GNOME display, smoke-test all CLI commands, and
  verify Ruff formatting, Ruff lint, mypy and staged whitespace checks.
- [x] Build local RPM release 3 from `5654dfe`, verify the isolated
  install, upgrade, launch and removal lifecycle, and run all four GTK tests
  against the installed package in Xvfb.
- [x] Upgrade the approved local Fedora installation, verify the GNOME
  launcher starts the packaged redesign, and confirm preference preservation.
- [x] User approval of the GTK redesign before implementing protection actions
  or charge threshold management.

## Protection profile preview

- [x] Add selectable Desk, Balanced, Travel, and Custom profile cards with
  visible thresholds. Keep preview selections in memory.
- [x] Verify charging, simulated verified limit, discharging, low, critical,
  full, and unavailable Dashboard states with distinct labels and icons.
- [x] Check the wide light and narrow dark layouts on Fedora GNOME. Run the
  full test suite, Ruff formatting and lint checks, and mypy.
- [x] Build local RPM release 4 from `c9f65ac`, upgrade from release 3 in
  a rootless Fedora container, and verify the desktop launcher and packaged
  GTK tests. Smoke-test all four CLI commands on Fedora.
- [ ] User review of the profile cards and simulated Dashboard states.

## Editable profiles and manual charging simulation

- [x] Add an isolated, persistent simulator library with a native editor,
  profile selection, duplication, deletion, and restoration of built-in defaults.
- [x] Add simulated Dashboard pause, resume, temporary full charging, return
  conditions, and requested versus observed mode handling.
- [x] Verify profile persistence, AC and target completion, missing capability,
  mismatched readback, and manual recovery.
- [x] Check Fedora hardware capabilities without writing settings. Update the
  implementation plan and roadmap with authorization and recovery boundaries.
- [x] Verify all 28 tests on Fedora GNOME. Build release 5 from `0f71ae4`
  and verify the upgrade, packaged GTK tests, and launcher in rootless Fedora.
- [ ] User review before any real charging or power-action backend is enabled.

## Low-battery acknowledgment

- [x] Add Standard, Persistent, and Strict acknowledgment to live defaults and
  simulator profiles. Migrate older preferences and profiles to Persistent.
- [x] Verify one warning per episode, explicit dismissals, snooze, AC
  cancellation, simulated countdown and explicit action without phrase entry.
- [x] Verify the warning window is nonmodal on GNOME Wayland.
- [x] Run all 31 tests on Fedora GNOME. Build release 6 from `bc89492`,
  verify all five packaged GTK tests and the launcher in rootless Fedora,
  and smoke-test all CLI commands.
- [ ] Authorize and validate live power-action integration separately.


## GTK interface refinement

- [x] Verify the larger battery indicator, state icons, measurement cards,
  profile status, and direct charging controls in the Fedora GNOME preview.
- [x] Verify contextual profile operations, active card indicators, keyboard
  focus, wide light and 360-pixel dark layouts, and simulator-only Developer Mode.
- [x] Run all 31 tests on Fedora GNOME and smoke-test all CLI commands.
  Build release 7 from `cdeaca1`, exercise five packaged GTK tests, and
  verify the desktop launcher after an isolated RPM upgrade.


## Real protection on Fedora

- [x] Perform a read-only hibernation assessment and produce a local
  compatibility report. This installation currently lacks active persistent
  swap for hibernation.
- [x] Add live profile storage and migrate the prior warning preferences.
- [x] Add authenticated Fedora end-limit writes and readback, charging behavior
  capability checks, and bounded override restoration. Exercise synthetic
  writes, rounding, conflicts, failed recovery, and a rebooted override.
- [x] Add an opt-in graphical-session monitor and capability-gated logind power
  actions. Exercise the 20% and 60-second scenario, explicit opt-in, permission
  failure, inhibitors, AC recheck, and duplicate dispatch prevention with
  synthetic readings and a fake dispatcher.
- [x] Build local RPM/SRPM release 9 from `e784391`. Verify the isolated
  Fedora upgrade, monitor startup and singleton behavior, stale response
  rejection, desktop launcher and warning entry point, installed GTK tests,
  and package removal. RPM lint reported zero errors.
- [x] Pass 52 repository tests, packaged GTK tests, Ruff formatting and lint,
  mypy, and all four live CLI smoke checks. PyGObject emitted Python 3.15
  deprecation warnings during the GTK suites.
- [x] Run a notification-only transient unit in the Fedora graphical session
  with no Guardian window. The monitor registered on D-Bus, collected live
  readings, and released its name at stop. No local RPM installation was used.
- [x] Run the headless service loop against a synthetic 20% battery and a
  fake logind backend. It dispatched exactly one mocked hibernate at 60.4
  seconds with no GTK process.
- [x] Verify that the installed monitor continues collecting telemetry while
  GNOME is locked and that GNOME accepts a synthetic Guardian notification
  while the lock screen is active.
- [ ] Confirm the visible notification presentation on the lock screen.
- [x] Upgrade the approved local Fedora installation to RPM release 9, verify
  the package, and relaunch the upgraded application from the installed
  desktop entry.
- [x] Apply an approved end limit through Guardian’s authorized charging
  service and independently confirm the driver’s sysfs readback. The
  previously configured, inactive UPower and udev values remain separate.
- [x] Observe charging behavior above the limit with confirmed external
  power.
- [ ] Verify threshold persistence across separately approved reboot and
  sleep events.
- [ ] Verify the 20% and 60-second hibernate workflow on the host after
  persistent swap, resume configuration, and dispatch authorization are
  separately approved and verified. Ask again immediately before hibernating.

## Fedora stabilization

- [x] Observe above-limit behavior with confirmed external power. During a
  two-minute sample on the end-only ASUS test model, the kernel reported idle
  or intermittent discharge, no charging, and no gain in reported energy.
  This verifies the observed state above the limit for that AC session.
- [x] Review boot, swap, storage, encryption and resume prerequisites. Prepare
  an approval-gated host proposal outside Git. Real resume remains blocked.
- [x] Harden charging recovery, source attribution and stale warning
  dispatch. Add regression tests for transient recovery, malformed state,
  source disagreement, restart behavior and safe preference migration.
- [x] Observe the charger transition from disconnected to connected. The
  kernel retained the 60% end limit. Above the limit it reported discharging
  initially, then not charging.
- [ ] Verify a real temporary-full override and automatic restoration. The
  installed Polkit action denied the request from the remote GNOME session
  before any write. Retry from an active local session.
- [x] Build local RPM/SRPM release 10 from `8a9d8cc`. Verify clean install,
  upgrade from release 9, byte-for-byte synthetic profile and preference
  preservation, packaged GTK and launcher, daemon lifecycle and removal.
  RPM lint reported zero errors. Local RPM, SRPM, source archive, release notes
  and checksums are staged together outside Git.
- [x] Pass 58 repository tests, five installed GTK tests, Ruff and mypy.
  A headless stabilized service issued one mocked hibernate at 60.7 seconds.
  A transient native Fedora unit continued collecting through a service
  restart and released its session bus name on stop.
- [x] Install the approved RPM release 10. Verify the installed files,
  launcher, unchanged preferences and profiles, four GTK tests against the
  installed Python package, and all four headless CLI commands.
- [x] Exercise the installed user monitor without a window. Verify live
  telemetry, stale-response rejection, singleton startup, automatic
  recovery after a forced process exit, and D-Bus name release on stop.
  Leave the monitor disabled and the active profile notification-only.
- [x] Verify the tested source archive against Git and the SRPM, check both
  RPM digests and the asset manifest, and revalidate desktop and AppStream
  metadata. Keep package warnings and distribution gates recorded.
- [x] Inspect the running kernel's initramfs and recheck logind from the
  graphical user manager. The private hibernation proposal includes the
  missing early resume components and the recovery path.

## Charging authorization and profile feedback

- [x] Check the installed GTK process's system bus identity directly with
  Polkit. A remote GNOME session is denied before an authentication challenge.
  The packaged action continues to require one-shot administrator
  authentication from an active local session.
- [x] Distinguish denial, cancellation, missing agent and authorization
  service errors. Keep diagnostics separate from the charging controls and
  show the selected target beside the driver readback on both live pages.
- [x] Pass 64 repository tests, six packaged GTK tests, Ruff and mypy. Verify
  RPM release 11 from `3509a8f` through an isolated upgrade from release 10,
  launcher and service checks, preference preservation and removal. Verify
  the RPM and SRPM digests and run RPM lint with zero errors.
- [x] Install the approved release 11 and relaunch from the installed desktop
  entry. Verify an Apply click in the installed GTK application directs the
  user to a local session and shows the selected 100% limit as unapplied at
  the unchanged 60% driver readback. Confirm the technical error is available
  in Hardware Diagnostics and the saved profiles match their pre-upgrade
  checksums.
- [ ] Verify the GNOME prompt and authenticated apply and restore round trip
  from the installed application in an active local session. The available
  GNOME session is remote and Polkit reports no authentication challenge there.

## Live profile activation

- [x] Apply an explicit profile selection through the existing charge service
  when the fresh driver reading differs. Wait for authorization and new
  readback before showing an applied limit. Report denied requests, unavailable
  control, and failed verification beside the observed hardware state.
- [x] Review related controls. Keep the current selection when copying or
  creating a live profile, explain charge-limit changes on relevant edits,
  restore notification inputs after a rejected save, and verify pause,
  temporary full charge, and restoration from fresh service status.
- [x] Pass 65 repository tests, seven packaged GTK tests, Ruff and mypy.
  Build RPM/SRPM release 12 from `36bae33`. Verify digests, the isolated
  upgrade, preference preservation, launcher, daemon lifecycle and removal.
- [x] Exercise the release 12 GTK code from the RPM with temporary
  preferences and the laptop's running charge service. The remote session
  was denied for Balanced and Travel, and Desk verified the existing 60%
  limit without a write. While on AC above the limit, the battery reported
  idle or discharge and its measured energy did not increase.
- [x] Install the approved release 12, verify package files, preserve saved
  preferences, and close the previous GTK process. Launch a new process
  from the installed desktop entry and run all four installed CLI commands.
- [x] Exercise the installed GTK application with disposable preferences
  and real AC telemetry. Selecting Balanced and Travel invoked the charger
  authorization path and displayed denial from the remote session. Desk
  verified the existing 60% driver limit. The regular desktop instance
  also displayed a live Travel denial and the unchanged limit.
- [ ] Observe the complete Desk, Balanced and Travel sequence initiated by
  the user in the installed application.
- [ ] Verify authorized limit changes and resulting AC charge behavior in
  an active local GNOME session.

## Application identity and charging authorization

- [x] Verify installed release 12 files, charging D-Bus activation and status,
  and the registered Polkit action and its active-local administrator policy.
  The available GNOME user session is active, remote and seatless. The GTK
  launcher process runs in a user-manager scope. Polkit refused its request
  without a challenge. An independent interactive Polkit check against the
  same GTK process was also denied. GNOME Shell logs showed authentication
  agent activity for a separate system authentication request.
- [x] Add a native About dialog and CLI version reporting. Embed RPM build
  metadata from the source archive and report running and installed builds
  independently in diagnostics.
- [x] Check profile limit requests without interaction and let users request
  system authentication explicitly. Surface session, agent, cancellation,
  policy and hardware errors while retaining the driver-reported limit.
- [x] Pass 76 repository tests, Ruff and mypy. Build and verify RPM/SRPM
  release 13 from `f902e65`. Pass 24 tests against the extracted RPM and the
  isolated Fedora upgrade, preference preservation, desktop entry, daemon
  and removal checks. Confirm an extracted release 13 process identifies
  release 12 as the installed host package.
- [x] Verify the manual host upgrade to release 13 with RPM file verification
  and matching preference checksums. Close the prior instance and launch the
  installed desktop entry. Confirm the product version in the live About dialog
  and the full release and build commit through `guardian --version`. The
  charging service reports the same build.
- [x] Observe the installed release reporting an unsupported remote session
  when a profile requests a different threshold. The driver remained at 60%
  on AC. The battery reported idle or brief discharge during observation.
- [ ] Authenticate through GNOME and verify a hardware threshold change and
  restoration using the installed application.

## Profile authorization investigation after release 13

- [x] Verify installed RPM files, desktop launcher, D-Bus activation, service,
  registered action and journal. The local GNOME launch used ApplyNonInteractive.
  Polkit returned a challenge and the client never requested interaction.
  The recorded policy-blocked response came from a separate remote request.
- [x] Reproduce the wrong method in two GTK tests. Switch selection and retries
  to Apply. Cover denied and cancelled requests and independent driver readback.
- [x] Check the corrected GTK controls against the installed service. The bus
  resolved the unique sender to the GTK process and UID. Travel requested
  Apply(100). The installed seatless policy denied interaction immediately.
  GTK showed failure and the driver remained at 60%. A separate probe compared
  both actions on one connection. GNOME Users reached an administrator
  challenge and Polkit logged the cancelled interactive attempt.
- [ ] Verify the Guardian dialog, cancellation, authenticated Travel readback
  at 100%, charging on AC, and authenticated Desk restoration to 60% before
  releasing another RPM.
- [x] Change the source action's allow_any from denial to fresh administrator
  authentication, matching the GNOME Users comparison for seatless callers.
  Test all three defaults. All 77 tests, Ruff and source mypy pass.

## Threshold-based pause investigation

- [x] Confirm the approved action is registered with administrator authentication
  for active and seatless callers. Observe the GNOME Shell authentication helper
  and a Guardian action in the Polkit journal.
- [x] Establish a live charging baseline on AC with Travel at 100%. Stored
  energy and charge percentage increased.
  The first supervised request for 60% timed out during authorization. No
  threshold was changed. The driver still reported 100% and charging.
- [x] Guard against treating an end-only device as native inhibit hardware.
  Pass 78 tests, Ruff formatting and lint checks, and source mypy.
- [ ] Verify immediate interruption and Resume in one supervised cycle.
  Characterize effective limits and hysteresis, then validate recovery on
  unplug, restart, reboot and failed restoration before enabling a fallback.

## Supervised charging service verification

- [x] With AC connected and charge above 80%, verify the initial 60% limit.
  Use the installed release 13 service with the updated Polkit policy.
  Authenticate each Apply request and independently confirm kernel readback
  at 100%, 80% and finally 60%. Confirm the service reports 60% with no
  override active.
- [x] Observe charging and increasing stored energy at 100%, then a transition
  to not charging at 80%. Stored energy remained level over 15 seconds at
  each lower limit. This exercise used the service directly and left saved
  profiles unchanged.
- [x] Pass 78 tests, Ruff formatting and lint checks, and source mypy.
- [ ] Verify profile selection and cancellation through the GTK application.
  Native pause remains unsupported. Automatic override restoration and
  behavior near the threshold still need separate tests.

## First public alpha

- [x] Verify organization access and private reporting. Review public history,
  remove personal metadata and package only tracked source.
- [x] Verify the GPLv3 text and GPL-3.0-or-later declarations. Capture the GTK
  dashboard and protection pages with isolated synthetic preferences.
- [x] Build both Fedora 45 RPMs from annotated tag `v0.1.0-alpha.1`
  (commit `33104e5`). Verify the source archive against Git, rebuild the
  SRPM and compare the packaged Python files and embedded build identity.
- [x] Pass 78 tests from source and 78 against extracted RPM files including
  the installed policy. Pass Ruff formatting, lint and mypy. RPM lint reports
  zero errors and ten locale and local source warnings.
- [x] Exercise installation, upgrade to a higher build counter, preference
  retention, launcher, user daemon and removal in isolated Fedora 45.
  Verify both RPM digests and uploaded asset checksums.

## Fedora COPR preparation

- [x] Confirm that COPR lists fedora-45-x86_64. Verify the public archive
  against the exact Git tree and commit of the first alpha.
- [x] Build the downstream RPM and SRPM locally. Verify GPL-3.0-or-later,
  source payload, digests and RPM lint with zero errors and zero warnings.
- [x] Pass 78 tests, Ruff and mypy. Test the local upgrade from the GitHub
  alpha in isolated Fedora 45, including all CLI commands, desktop launch,
  preferences, background daemon lifecycle and package removal.
- [ ] Verify public COPR metadata, signing, installation, upgrade and removal.
