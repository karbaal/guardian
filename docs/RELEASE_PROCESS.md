# Release process

Use Semantic Versioning and a matching annotated Git tag such as `v0.1.0`.
Before tagging, ensure project and RPM versions match, run tests and build
the reviewed source revision. Verify both RPMs, the license, source archive,
installed metadata and lifecycle. Review the changelog and draft concise
release notes that list supported Fedora releases and hardware limitations.
Review public artifacts for private data and verify the project identity
and private vulnerability reporting channel.

Local preparation is approved. Creating a public repository, pushing commits or
tags, uploading artifacts, publishing GitHub Releases and triggering public
COPR builds each require explicit distribution approval.

## Fedora test candidate checklist

- [x] Review the release 10 candidate revision, license, privacy-safe
  diagnostics, and the open risks in the [hardware matrix](HARDWARE_SUPPORT.md).
- [x] Build and verify the RPM, SRPM, source archive, and SHA-256 manifest.
- [x] Test install, upgrade from the installed baseline, preference
  preservation, desktop activation, service lifecycle, and removal.
- [x] Confirm package-owned unit and Polkit files, matching checksums, and
  that user monitoring and automatic power actions start off.
- [x] Prepare local release notes and assets with known limitations and
  identify which results came from simulation or live hardware.
- [ ] Review identity, contact, and distribution approval before any upload.

Release 10 is a local Fedora test candidate built from `8a9d8cc`. Its source
archive matches the archive reconstructed from Git and the file embedded in
the SRPM. Both RPMs carry valid digests and no distribution signature. RPM
lint reported zero errors and warnings about the local source URL, build
locale, and changelog release number. AppStream validation passed with
pedantic notices about the mixed-case ID and missing release history.
