#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Run in a disposable Fedora test environment.
set -euo pipefail

old_rpm=${1:?Pass the older RPM}
new_rpm=${2:?Pass the newer RPM}
# Optional repository ID for testing the actual DNF upgrade path.
repo=${3:-}
name=karbaal-guardian
app=io.github.karbaal.Guardian
test "$(rpm -qp --qf '%{VERSION}-%{RELEASE}' "$old_rpm")" != \
     "$(rpm -qp --qf '%{VERSION}-%{RELEASE}' "$new_rpm")"
config=$(mktemp -d)
export XDG_CONFIG_HOME="$config"
trap 'rm -rf "$config"' EXIT
dnf -y install "$old_rpm"
env -u DISPLAY -u WAYLAND_DISPLAY guardian status --help
python3 -I - <<'PREFERENCES'
from dataclasses import replace
from karbaal_guardian.preferences import preference_path, save_threshold
from karbaal_guardian.profile_store import load_profiles, save_profiles
from karbaal_guardian.protection import AcknowledgmentMode
preferences = preference_path()
save_threshold(preferences, 27)
path = preferences.with_name("profiles.json")
original = load_profiles(path)
profile = replace(
    original.active, name="RPM lifecycle fixture", warning=27,
    acknowledgment=AcknowledgmentMode.STRICT,
)
save_profiles(path, original.save(profile), expected=original)
PREFERENCES
sha256sum "$config"/karbaal-guardian/{preferences,profiles}.json > "$config/user-data.sha256"
if [[ -n "$repo" ]]; then
    dnf -y --repo="$repo" upgrade "$name"
else
    dnf -y upgrade "$new_rpm"
fi
test "$(rpm -q --qf '%{VERSION}-%{RELEASE}' "$name")" = \
     "$(rpm -qp --qf '%{VERSION}-%{RELEASE}' "$new_rpm")"
rpm -V "$name"
version_release=$(rpm -q --qf '%{VERSION}-%{RELEASE}' "$name")
version=$(guardian --version)
[[ "$version" = "Guardian $version_release ("*")" ]]
# Containers without battery telemetry may return 1 after printing the report.
check_cli() {
    local output
    output=$(guardian "$@" || test "$?" = 1)
    grep -q '^Observed at ' <<< "$output"
}
check_cli status
check_cli battery info
check_cli charge status
diagnostics=$(guardian diagnose || test "$?" = 1)
grep -Fx "Running Guardian: ${version#Guardian }" <<< "$diagnostics"
grep -Fx "Installed Guardian RPM: ${version#Guardian }" <<< "$diagnostics"
sha256sum --check "$config/user-data.sha256"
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
sha256sum --check "$config/user-data.sha256"
for path in "${installed_files[@]}"; do
    test ! -f "$path"
done
