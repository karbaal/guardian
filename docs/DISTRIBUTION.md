# Distribution roadmap

## Identity

Guardian by Karbaal uses the desktop ID `io.github.karbaal.Guardian` and
distribution name `karbaal-guardian`. The [GitHub project](https://github.com/karbaal/guardian)
hosts the [first alpha](https://github.com/karbaal/guardian/releases/tag/v0.1.0-alpha.1).
Download the Fedora RPM, SRPM and SHA256SUMS there. The alpha is unsigned.
COPR and official distribution repositories remain future work.

## COPR preparation

Start with Fedora 45 x86_64 builds. Add release and architecture targets after a
clean successful build and installation, upgrade and removal tests. After public
distribution approval, configure COPR to build from a reviewed Git revision or
approved SRPM with the spec in `packaging/fedora`. Use a release-only trigger and
verify the successful RPM before announcing it. Keep prior known-good artifacts
for rollback, and pause automation during incident investigation.

[Fedora COPR documentation](https://docs.pagure.org/copr.copr/)

## Future channels

- Official Fedora packages require package review, eligible sources and
  dependencies, an active maintainer and ongoing supported-branch verification.
- Flatpak can use the GNOME runtime and selected read-only sysfs paths. Test
  battery path visibility and udev database access in the actual sandbox.
  Evaluate narrowly scoped system D-Bus access to UPower, portal-based
  background behavior and whether host systemd integration is needed. A future
  privileged host service would need separate installation and authorization.
  [Flatpak sandbox permissions](https://docs.flatpak.org/en/latest/sandbox-permissions.html)
- Debian and Ubuntu require Debian packaging and validation against their
  dependencies and supported versions of UPower and Libadwaita.
- Arch AUR requires a reviewed PKGBUILD with source checksums, dependencies
  and rolling-release tests.

### First test build settings

| Setting | Prepared value |
|---|---|
| Project | `guardian` under the authenticated COPR owner |
| Package | `karbaal-guardian` |
| Chroot | `fedora-45-x86_64` only |
| Build source | Reviewed SRPM from `v0.1.0-alpha.1` |
| RPM spec | Tagged spec with the [COPR patch](../packaging/fedora/copr/alpha.1.patch) |
| Source and dependencies | Source archive inside the SRPM and Fedora's standard repositories |
| Triggers | Manual submission. Keep SCM webhooks and auto-rebuild disabled for the first test build |
| Publication gate | Verify a signed package and installation from the public repository |

The [COPR preparation guide](PACKAGING.md#copr-build-for-v010-alpha1)
describes the public archive and release counter. Follow the
[publication gate](RELEASE_PROCESS.md#copr-publication-gate) before
announcing support.
