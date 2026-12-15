# Distribution roadmap

## Identity

Guardian by Karbaal uses the provisional desktop ID `io.github.karbaal.Guardian`
and RPM and Python distribution name `karbaal-guardian`. The unqualified Python
distribution name is occupied and similar names exist in the battery category.
Recheck public registries, Fedora package and executable ownership, branding and
control of the Karbaal GitHub namespace before public distribution.

## COPR preparation

Start with Fedora 45 x86_64 builds. Add release and architecture targets after a
clean successful build and installation, upgrade and removal tests. After public
distribution approval, configure COPR to build from a reviewed Git revision or
approved SRPM with the spec in `packaging/fedora`. Use a release-only trigger and
verify the successful RPM before announcing it. Keep prior known-good artifacts
for rollback, and pause automation during incident investigation.

Once a repository exists and has passed review, replace OWNER/PROJECT with
its verified coordinates.

```bash
sudo dnf copr enable OWNER/PROJECT
sudo dnf install karbaal-guardian
sudo dnf upgrade karbaal-guardian
sudo dnf remove karbaal-guardian
sudo dnf copr disable OWNER/PROJECT
```

[ Fedora COPR documentation ](https://docs.pagure.org/copr.copr/)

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
