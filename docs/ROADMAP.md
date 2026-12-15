# Roadmap

| Target | Scope |
|---|---|
| 0.1.0 | Read-only monitoring, desktop, CLI and hardware compatibility |
| 0.2.0 | Native Fedora packages, desktop metadata, CI and COPR readiness |
| 0.3.0 | Three-page GTK redesign, persistent preferences and low-battery notifications |
| 0.4.0 | Hardware-specific threshold management |
| 0.5.0 | Optional background monitoring and protection policies |
| 1.0.0 | Validated stable Fedora release |

The GTK redesign is ready for desktop review. Later milestones will extend
Protection with a 60% charge-end target on supported hardware and a separate
20% software low-battery policy. The alert threshold already defaults to 20%.
Power actions will require confirmation, with timeout execution available
only by explicit opt-in. See the [approved plan](PLAN.md) and
[distribution roadmap](DISTRIBUTION.md).
