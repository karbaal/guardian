# Roadmap

| Target | Scope |
|---|---|
| 0.1.0 | Read-only monitoring, desktop, CLI and hardware compatibility |
| 0.2.0 | Native Fedora packages, desktop metadata, CI and COPR readiness |
| 0.3.0 | Three-page GTK redesign, editable preview profiles, charging overrides in simulation, and configurable foreground low-battery warnings |
| 0.4.0 | Authorized Fedora threshold management and verified manual charging on supported hardware |
| 0.5.0 | Optional background monitoring and protection policies |
| 1.0.0 | Validated stable Fedora release |

The current local Fedora build includes charging controls and opt-in
graphical-session protection. See the [verification checklist](PROGRESS.md)
for hardware and packaging results. Hardware-specific charge behavior,
hibernate and resume support, and release readiness require validation on the
target system. The [distribution roadmap](DISTRIBUTION.md) covers publication.

## Completion roadmap

1. Stabilize the charging and warning services. Preserve driver readback and
   source attribution, recover authorized overrides through short telemetry
   interruptions, and reject stale power dispatch and malformed recovery state.
2. Finish the Fedora candidate. Verify a clean install, upgrade from the
   installed revision, package-owned files, preference preservation, daemon
   lifecycle, launcher and removal in disposable Fedora.
3. Collect hardware evidence separately. Observe battery state above the real
   limit on AC and after reconnection. Run a temporary-full round trip only
   with approval. Keep reboot, sleep, hibernate, and unattended activation
   gated by their applicable approvals.
4. Stage release files and checksums locally. Maintain the capability matrix
   and distinguish automated, isolated and physical checks. Keep release and
   COPR publication under explicit owner control.
