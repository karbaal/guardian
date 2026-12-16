# Fedora packaging

Fedora 45 is the initial build and verification target. Build in a disposable
Fedora 45 container or clean buildroot. Install RPM tooling, Fedora Python RPM
macros, systemd RPM macros, Python development packages, pytest, setuptools, wheel, desktop-file-utils
and AppStream. See the [CI workflow](../.github/workflows/check.yml) for the build
environment package list.

From a checkout, run `packaging/fedora/build.sh /tmp/guardian-rpm HEAD 1`.
The script archives the selected commit and builds the binary RPM and SRPM.
The RPM embeds its product version, complete RPM release and source archive
commit in the Python package. Guardian retains its own build identity when an
upgrade replaces files on disk. Diagnostics also query the current RPM, and the
charging service reports the build it loaded at startup.
Use a higher RPM release for a local upgrade fixture. Inspect dependencies with
`rpm -qpR`, contents with `rpm -qpl` and lint using the repository’s RPM lint configuration.

Run `packaging/fedora/test-lifecycle.sh OLD_RPM NEW_RPM` inside a disposable
Fedora test environment. It uses DNF for dependency resolution and checks
installation, upgrade, CLI and desktop entry points, metadata and removal.
It also starts the packaged user daemon on a private session bus and checks
its status, singleton behavior and rejection of an expired warning response.
The Fedora package ships the charging D-Bus service and authorization policy
alongside the opt-in user unit.

[Fedora Packaging Guidelines](https://docs.fedoraproject.org/en-US/packaging-guidelines/)

Use `rpmlint -r packaging/fedora/karbaal-guardian.rpmlintrc RPM SRPM`.
The configuration handles Libadwaita's explicit dependency because Guardian
loads it through GObject introspection. A local Source0 archive is expected
during release preparation. Set the verified upstream source URL at publication.

## Local milestone updates

After verifying an implementation milestone, build a local RPM from the
verified commit with a release greater than the installed release. Test it
in a disposable Fedora environment and request approval before changing the
system package. Check for a queued Fedora offline transaction before starting
a live DNF transaction. A live upgrade can invalidate the offline queue.

Preserve the user's XDG preferences. After upgrading, close the running
Guardian instances and launch Guardian from its installed desktop entry.
Verify the installed RPM and confirm that the launcher started a fresh
process using the packaged executable.

## First public alpha

The Git tag is `v0.1.0-alpha.1`. Python uses `0.1.0a1`. RPM uses version
`0.1.0` and release `0.1.alpha.1.fc45`, which sorts before the final release.
The third build argument is the RPM build counter. Use 1 for the public build.
Private development RPMs with release 1 through 13 sort higher. Avoid an
in-place downgrade on those installations.

## COPR build for v0.1.0-alpha.1

Use a full checkout and a new directory. Run the following from the repository root.

```bash
packaging/fedora/copr/prepare.sh "$PWD/dist/copr-alpha"
```

This checks the tag against the reviewed commit and compares the entire
decompressed GitHub tar stream against a matching local Git archive.
A packaging-only patch changes the source URL, unpack directory, commit
check, changelog and RPM release. Application code, tests and license come
from the tag. Release `0.2.alpha.1.fc45` sorts above the original GitHub
alpha's `0.1.alpha.1.fc45`.

Copy only the resulting SOURCES and SPECS directories into a disposable
Fedora 45 builder at /tmp/guardian, together with the repository's lint
configuration at /tmp/karbaal-guardian.rpmlintrc. Install the build tools
listed in CI, including glibc-langpack-en for the locale rpmlint uses.

```bash
cd /tmp/guardian
rpmbuild -ba --define "_topdir $PWD" --define "_buildhost build.guardian.invalid" SPECS/*.spec
rpmlint -r /tmp/karbaal-guardian.rpmlintrc RPMS/noarch/*.rpm SRPMS/*.rpm
rpm -K --nosignature RPMS/noarch/*.rpm SRPMS/*.rpm
```

The last command checks unsigned local digests. Verify public signatures
separately. Compare the extracted SRPM spec and archive to the prepared inputs.

In disposable Fedora 45, run the lifecycle script with the original GitHub
RPM and the candidate binary. An optional third argument selects the DNF
repository ID for the upgrade transaction. In that mode, supply the downloaded
public binary as the second argument for version verification.
