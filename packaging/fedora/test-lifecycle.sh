#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Run in a disposable Fedora test environment.
set -euo pipefail

old_rpm=${1:?Pass the older RPM}
new_rpm=${2:?Pass the newer RPM}
name=karbaal-guardian
app=io.github.karbaal.Guardian
test "$(rpm -qp --qf '%{VERSION}-%{RELEASE}' "$old_rpm")" != \
     "$(rpm -qp --qf '%{VERSION}-%{RELEASE}' "$new_rpm")"
dnf -y install "$old_rpm"
env -u DISPLAY -u WAYLAND_DISPLAY guardian status --help
dnf -y upgrade "$new_rpm"
test "$(rpm -q --qf '%{VERSION}-%{RELEASE}' "$name")" = \
     "$(rpm -qp --qf '%{VERSION}-%{RELEASE}' "$new_rpm")"
rpm -V "$name"
desktop-file-validate "/usr/share/applications/$app.desktop"
appstreamcli validate --no-net "/usr/share/metainfo/$app.metainfo.xml"
test -f "/usr/share/icons/hicolor/scalable/apps/$app.svg"
GSK_RENDERER=cairo GTK_A11Y=none xvfb-run -a dbus-run-session -- bash -ec '
    G_DEBUG=fatal-criticals gio launch "/usr/share/applications/$1.desktop"
    gdbus wait --session --timeout=5 "$1"
    object_path="/${1//./\/}"
    gdbus call --session --dest "$1" --object-path "$object_path" \
        --method org.gtk.Actions.Activate quit "[]" "{}"
' -- "$app"
GSK_RENDERER=cairo GTK_A11Y=none xvfb-run -a dbus-run-session -- bash -ec '
    G_DEBUG=fatal-criticals timeout 3 guardian-gtk || test "$?" = 124
'
mapfile -t installed_files < <(rpm -ql "$name")
dnf -y remove "$name"
! rpm -q "$name"
! command -v guardian
! command -v guardian-gtk
for path in "${installed_files[@]}"; do
    test ! -f "$path"
done
