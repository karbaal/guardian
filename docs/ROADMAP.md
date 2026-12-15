# Roadmap

| Target | Scope |
|---|---|
| 0.1.0 | Read-only monitoring, desktop, CLI and hardware compatibility |
| 0.2.0 | Native Fedora packages, desktop metadata, CI and COPR readiness |
| 0.3.0 | Three-page GTK redesign, editable preview profiles, charging overrides in simulation, and configurable foreground low-battery warnings |
| 0.4.0 | Authorized Fedora threshold management and verified manual charging on supported hardware |
| 0.5.0 | Optional background monitoring and protection policies |
| 1.0.0 | Validated stable Fedora release |

The current GTK milestone includes a simulator for editable profiles and
manual charging controls. A separate Fedora milestone will verify which
hardware supports charge targets and which supports pause/resume. The
default software alert threshold remains 20%.
Power actions will require confirmation, with timeout execution available
only by explicit opt-in. See the [approved plan](PLAN.md) and
[distribution roadmap](DISTRIBUTION.md).
