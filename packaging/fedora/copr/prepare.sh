#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Prepare only the reviewed alpha. No credentials or remote builds are needed.
set -euo pipefail

output=${1:?Usage: prepare.sh ABSOLUTE_NEW_DIRECTORY}
[[ "$output" = /* && ! -e "$output" ]]
tag=v0.1.0-alpha.1
commit=33104e5d7ae13b7062430ce8d05a9718330ed973
test "$(git rev-parse --verify "$tag^{commit}")" = "$commit"
mkdir -p "$output"/{SOURCES,SPECS}
archive="$output/SOURCES/guardian-$commit.tar.gz"
spec=karbaal-guardian.spec
url="https://github.com/karbaal/guardian/archive/$commit/guardian-$commit.tar.gz"
curl --fail --location --silent --show-error --retry 3 --proto '=https' "$url" -o "$archive"
git archive --format=tar --prefix="guardian-$commit/" "$commit" > "$output/expected.tar"
gzip -dc "$archive" | cmp - "$output/expected.tar"
rm "$output/expected.tar"
git show "$commit:packaging/fedora/$spec" > "$output/SPECS/$spec"
(cd "$output/SPECS" && GIT_CEILING_DIRECTORIES="$output" git apply --no-index -p0 -) \
    < "$(dirname "$0")/alpha.1.patch"
