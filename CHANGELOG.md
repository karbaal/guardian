# Changelog

## 0.1.0-alpha.1

- Apply charge limits when selecting a protection profile and verify the
  driver readback before showing the limit as applied.
- Show when a selected charge limit is unapplied and explain charging
  authorization failures. Keep technical errors in Hardware Diagnostics.
- Add authenticated Fedora charge-limit application and driver readback.
  Supported charging overrides retain a verified restoration target.
- Add an opt-in graphical-session monitor with live profiles, countdowns,
  and capability-gated logind power actions. Automatic actions start disabled.

- Refine the Dashboard with a larger battery graphic, compact measurement cards,
  prominent profile status and direct charging controls. Move profile operations
  into contextual menus and group simulator controls under Developer Mode.
- Add Standard, Persistent, and Strict low-battery acknowledgment modes with
  a dedicated warning window and simulated protective-action countdown.
- Add a persistent simulator profile library, native profile editor, and
  temporary charging overrides with simulated readback.
- Preview four protection profiles and seven Dashboard battery states without
  applying hardware settings or scheduling a power action.
- Redesign the desktop with Dashboard, Protection and Settings navigation,
  a visual battery summary, and on-demand hardware diagnostics.
- Add configurable GNOME low-battery alerts and a source-only battery simulator.
- Add Fedora battery monitoring, source-specific threshold diagnostics and health estimation.
- Add a native GNOME desktop application and four headless CLI commands.
- Prepare desktop metadata, RPM packaging, local lifecycle checks and Fedora CI.
