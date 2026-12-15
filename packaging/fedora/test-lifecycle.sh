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
for path in \
    /usr/lib/systemd/system/karbaal-guardian-charging.service \
    /usr/lib/systemd/user/karbaal-guardian-monitor.service \
    "/usr/share/dbus-1/system-services/$app.Charging.service" \
    "/usr/share/dbus-1/system.d/$app.Charging.conf" \
    "/usr/share/polkit-1/actions/$app.policy"; do
    test -f "$path"
done
test ! -L /etc/systemd/user/graphical-session.target.wants/karbaal-guardian-monitor.service
# Exercise the packaged user daemon on a private session bus, independently of GTK.
dbus-run-session -- bash -es -- "$app" <<'MONITOR_TEST'
    config=$(mktemp -d)
    export XDG_CONFIG_HOME="$config"
    python3 -I -m karbaal_guardian.background &
    monitor=$!
    trap 'kill "$monitor" 2>/dev/null || true; wait "$monitor" 2>/dev/null || true; rm -rf "$config"' EXIT
    bus="$1.Monitor"
    object_path="/${bus//./\/}"
    gdbus wait --session --timeout=10 "$bus"
    gdbus call --session --dest "$bus" --object-path "$object_path" --method "$bus.GetStatus"
    if gdbus call --session --dest "$bus" --object-path "$object_path" --method "$bus.Respond" stale snooze ""; then
        exit 1
    fi
    # A second daemon must yield the bus name while the first can still respond.
    timeout 6 python3 -I -m karbaal_guardian.background
    kill -0 "$monitor"
    kill "$monitor"
    wait "$monitor"
MONITOR_TEST
desktop-file-validate "/usr/share/applications/$app.desktop"
appstreamcli validate --no-net "/usr/share/metainfo/$app.metainfo.xml"
test -f "/usr/share/icons/hicolor/scalable/apps/$app.svg"
GSK_RENDERER=cairo GTK_A11Y=none xvfb-run -a dbus-run-session -- bash -ec '
    G_DEBUG=fatal-criticals gio launch "/usr/share/applications/$1.desktop"
    gdbus wait --session --timeout=5 "$1"
    G_DEBUG=fatal-criticals guardian-gtk --show-warning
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
