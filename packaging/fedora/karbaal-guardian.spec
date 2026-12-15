Name:           karbaal-guardian
Version:        0.1.0
Release:        %{?guardian_release}%{!?guardian_release:1}%{?dist}
Summary:        Read-only battery monitoring for Fedora

License:        GPL-3.0-or-later
Source0:        %{name}-%{version}.tar.gz
BuildArch:      noarch

BuildRequires:  python3-devel
BuildRequires:  pyproject-rpm-macros
BuildRequires:  python3-pytest
BuildRequires:  desktop-file-utils
BuildRequires:  appstream
Requires:       python3-gobject
Requires:       python3-pyudev
Requires:       gtk4
Requires:       libadwaita
Requires:       hicolor-icon-theme
Requires:       upower

%global app_id io.github.karbaal.Guardian

%description
Guardian shows battery readings, capacity health estimates, and charge threshold
evidence from Linux power supply interfaces and UPower. Its GNOME desktop
interface and command line both run with ordinary user permissions.

%prep
%autosetup

%generate_buildrequires
%pyproject_buildrequires

%build
%pyproject_wheel

%install
%pyproject_install
%pyproject_save_files karbaal_guardian
desktop-file-install --dir=%{buildroot}%{_datadir}/applications data/%{app_id}.desktop
install -Dpm0644 data/%{app_id}.metainfo.xml \
    %{buildroot}%{_datadir}/metainfo/%{app_id}.metainfo.xml
install -Dpm0644 data/%{app_id}.svg \
    %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/%{app_id}.svg

%check
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 %pytest -q --ignore=tests/test_ui.py
desktop-file-validate %{buildroot}%{_datadir}/applications/%{app_id}.desktop
appstreamcli validate --no-net %{buildroot}%{_datadir}/metainfo/%{app_id}.metainfo.xml

%files -f %{pyproject_files}
%license LICENSE
%doc README.md
%{_bindir}/guardian
%{_bindir}/guardian-gtk
%{_datadir}/applications/%{app_id}.desktop
%{_datadir}/metainfo/%{app_id}.metainfo.xml
%{_datadir}/icons/hicolor/scalable/apps/%{app_id}.svg
