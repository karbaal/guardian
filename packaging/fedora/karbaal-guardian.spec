Name:           karbaal-guardian
Version:        0.1.0
Release:        0.%{?guardian_release}%{!?guardian_release:1}.alpha.1%{?dist}
Summary:        Laptop battery monitoring and protection for Fedora

License:        GPL-3.0-or-later
URL:            https://github.com/karbaal/guardian
Source0:        %{name}-%{version}.tar.gz
BuildArch:      noarch

BuildRequires:  python3-devel
BuildRequires:  pyproject-rpm-macros
BuildRequires:  python3-pytest
BuildRequires:  desktop-file-utils
BuildRequires:  appstream
BuildRequires:  systemd-rpm-macros
%{?systemd_requires}
Requires:       python3-gobject
Requires:       python3-pyudev
Requires:       gtk4
Requires:       libadwaita
Requires:       hicolor-icon-theme
Requires:       upower
Requires:       polkit

%global app_id io.github.karbaal.Guardian

%description
Guardian shows battery readings, capacity health estimates, and charge threshold
evidence from Linux power supply interfaces and UPower. Its GNOME desktop
interface and command line both run with ordinary user permissions.
The Fedora package includes opt-in user monitoring and authenticated charging
controls for supported hardware.

%prep
%autosetup

%generate_buildrequires
%pyproject_buildrequires

%build
%pyproject_wheel

%install
%pyproject_install
%pyproject_save_files karbaal_guardian
# Git archives record the source commit in a PAX header that survives an SRPM rebuild.
%{python3} - "%{SOURCE0}" "%{version}" "%{release}" \
    "%{buildroot}%{python3_sitelib}/karbaal_guardian/_rpm_build.json" <<'PYTHON'
import json
import re
import sys
import tarfile
from pathlib import Path

source, version, release, output = sys.argv[1:]
with tarfile.open(source) as archive:
    commit = next(iter(archive)).pax_headers.get("comment", "")
if not re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}", commit):
    raise SystemExit("Guardian Source0 must be a Git archive of a commit")
metadata = {"version": version, "rpm_release": release, "commit": commit}
Path(output).write_text(json.dumps(metadata) + "\n", encoding="utf-8")
PYTHON
desktop-file-install --dir=%{buildroot}%{_datadir}/applications data/%{app_id}.desktop
install -Dpm0644 data/%{app_id}.metainfo.xml \
    %{buildroot}%{_datadir}/metainfo/%{app_id}.metainfo.xml
install -Dpm0644 data/%{app_id}.svg \
    %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/%{app_id}.svg

install -Dpm0644 -t %{buildroot}%{_mandir}/man1 packaging/fedora/man/*.1

install -Dpm0644 packaging/fedora/systemd/karbaal-guardian-charging.service \
    %{buildroot}%{_unitdir}/karbaal-guardian-charging.service
install -Dpm0644 packaging/fedora/systemd/karbaal-guardian-monitor.service \
    %{buildroot}%{_userunitdir}/karbaal-guardian-monitor.service
install -Dpm0644 packaging/fedora/systemd/%{app_id}.Charging.service \
    %{buildroot}%{_datadir}/dbus-1/system-services/%{app_id}.Charging.service
install -Dpm0644 packaging/fedora/systemd/%{app_id}.Charging.conf \
    %{buildroot}%{_datadir}/dbus-1/system.d/%{app_id}.Charging.conf
install -Dpm0644 packaging/fedora/systemd/%{app_id}.policy \
    %{buildroot}%{_datadir}/polkit-1/actions/%{app_id}.policy

%check
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 %pytest -q --ignore=tests/test_ui.py
desktop-file-validate %{buildroot}%{_datadir}/applications/%{app_id}.desktop
appstreamcli validate --no-net %{buildroot}%{_datadir}/metainfo/%{app_id}.metainfo.xml

%post
%systemd_post karbaal-guardian-charging.service
%systemd_user_post karbaal-guardian-monitor.service

%preun
%systemd_preun karbaal-guardian-charging.service
%systemd_user_preun karbaal-guardian-monitor.service

%postun
%systemd_postun_with_restart karbaal-guardian-charging.service
%systemd_user_postun_with_restart karbaal-guardian-monitor.service

%files -f %{pyproject_files}
%license LICENSE
%doc README.md
%{_bindir}/guardian
%{_bindir}/guardian-gtk
%{python3_sitelib}/karbaal_guardian/_rpm_build.json
%{_unitdir}/karbaal-guardian-charging.service
%{_userunitdir}/karbaal-guardian-monitor.service
%{_datadir}/dbus-1/system-services/%{app_id}.Charging.service
%{_datadir}/dbus-1/system.d/%{app_id}.Charging.conf
%{_datadir}/polkit-1/actions/%{app_id}.policy
%{_datadir}/applications/%{app_id}.desktop
%{_datadir}/metainfo/%{app_id}.metainfo.xml
%{_datadir}/icons/hicolor/scalable/apps/%{app_id}.svg
%{_mandir}/man1/guardian.1*
%{_mandir}/man1/guardian-gtk.1*

%changelog
* Wed Dec 16 2026 Karbaal - 0.1.0-0.1.alpha.1
- First public alpha with authenticated end limits and optional monitoring.

* Tue Dec 15 2026 Karbaal - 0.1.0-1
- Package the read-only Guardian desktop application and CLI.
