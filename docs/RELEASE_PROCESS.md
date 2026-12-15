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

- [ ] Review the candidate revision, license, privacy-safe diagnostics, and the
  open risks in the [hardware matrix](HARDWARE_SUPPORT.md).
- [ ] Build and verify the RPM, SRPM, source archive, and SHA-256 manifest.
- [ ] Test install, upgrade from the installed baseline, preference
  preservation, desktop activation, service lifecycle, and removal.
- [ ] Confirm package-owned unit and Polkit files, matching checksums, and
  that user monitoring and automatic power actions start off.
- [ ] Prepare local GitHub notes and assets, including known limitations and
  separate readings from real and simulated verification.
- [ ] Review identity, contact, and distribution approval before any upload.
