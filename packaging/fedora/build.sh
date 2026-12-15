#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
set -euo pipefail

output=${1:?Usage: build.sh ABSOLUTE_OUTPUT_DIRECTORY [GIT_REVISION] [RPM_RELEASE]}
revision=${2:-HEAD}
release=${3:-1}
[[ "$output" = /* && "$release" =~ ^[0-9]+$ ]]
version=$(git show "$revision:pyproject.toml" | python3 -c \
    'import sys,tomllib; print(tomllib.loads(sys.stdin.read())["project"]["version"])')
name=karbaal-guardian
mkdir -p "$output"/{SOURCES,SPECS}
git archive --format=tar --prefix="$name-$version/" "$revision" |
    gzip -n > "$output/SOURCES/$name-$version.tar.gz"
git show "$revision:packaging/fedora/$name.spec" > "$output/SPECS/$name.spec"
test "$(awk '$1 == "Version:" { print $2 }' "$output/SPECS/$name.spec")" = "$version"
rpmbuild -ba --define "_topdir $output" --define "guardian_release $release" \
    "$output/SPECS/$name.spec"
