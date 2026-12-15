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
