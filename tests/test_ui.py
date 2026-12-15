# SPDX-License-Identifier: GPL-3.0-or-later
from datetime import UTC, datetime
from time import monotonic, sleep

import pytest

from karbaal_guardian.core import Battery, Report, Source


def test_window_updates_and_exposes_pages(tmp_path):
    pytest.importorskip("gi")
    from karbaal_guardian.ui import Gtk, GuardianApplication

    Gtk.init_check()
    from gi.repository import Gdk, GLib

    if Gdk.Display.get_default() is None:
        pytest.skip("Display unavailable")

    class Fixture:
        def snapshot(self):
            return Report(datetime.now(UTC), {}, True, None, {})

    path = tmp_path / "preferences.json"
    app = GuardianApplication(Fixture(), preference_file=path)
    app.set_application_id("io.github.karbaal.Guardian.UiTest")
    app.register()
    app.activate()
    window = app.get_active_window()
    try:
        assert set(window.pages) == {"dashboard", "protection", "settings"}
        for name in window.pages:
            window.stack.set_visible_child_name(name)
            assert window.stack.get_visible_child_name() == name
        deadline = monotonic() + 2
        while window.report is None and monotonic() < deadline:
            GLib.MainContext.default().iteration(False)
            sleep(0.01)
        assert window.report is not None
        assert window.report.external_power is True
        window.alert_threshold.set_value(28)
        from karbaal_guardian.preferences import load_threshold

        assert load_threshold(path) == 28
        for card in window.profile_picker.cards:
            card.set_active(True)
            assert load_threshold(path) == 28
        batteries = {
            "BAT0": {Source.SYSFS: Battery("BAT0", {"percentage": 60})},
            "BAT1": {Source.SYSFS: Battery("BAT1", {"state": "Unknown"})},
        }
        window.render(Report(datetime.now(UTC), batteries, False, Source.SYSFS, {}))
        first = window.summaries["BAT0"]
        second = window.summaries["BAT1"]
        assert first.get_title() == "BAT0"
        assert first.percentage.get_label() == "60%"
        assert not first.health_row.get_visible()
        assert not first.power_row.get_visible()
        assert not first.details.get_visible()
        assert second.get_title() == "BAT1"
        assert not second.percentage.get_visible()
        assert not second.battery_graphic.get_visible()
        assert second.status.get_label() == "Battery unavailable"
        window.render(
            Report(
                datetime.now(UTC),
                {
                    "BAT0": {
                        Source.SYSFS: Battery("BAT0", {"percentage": 60, "state": "Not charging"})
                    }
                },
                True,
                Source.SYSFS,
                {},
            )
        )
        assert window.summaries["BAT0"].status.get_label() == "Not charging"
    finally:
        window.close()
        app.quit()


def test_live_monitor_coalesces_events_and_stops():
    pytest.importorskip("gi")
    from gi.repository import GLib

    from karbaal_guardian.live import LiveMonitor

    class Fixture:
        def snapshot(self):
            return Report(datetime.now(UTC), {}, True, None, {})

    updates = []
    monitor = LiveMonitor(Fixture(), updates.append)
    try:
        monitor.refresh()
        monitor._changed()
        monitor._changed()
        deadline = monotonic() + 2
        while len(updates) < 2 and monotonic() < deadline:
            GLib.MainContext.default().iteration(False)
            sleep(0.01)
        assert len(updates) == 2
        assert monitor.timer
        monitor.set_paused(True)
        monitor._changed()
        assert monitor.timer == 0
        assert not monitor.running
    finally:
        monitor.close()
    assert monitor.refresh() is False


def test_simulation_and_native_notifications(tmp_path, monkeypatch):
    pytest.importorskip("gi")
    from karbaal_guardian.ui import Gtk, GuardianApplication

    Gtk.init_check()
    from gi.repository import Gdk, Gio

    if Gdk.Display.get_default() is None:
        pytest.skip("Display unavailable")

    def unexpected_hardware_access(*_args):
        pytest.fail("Simulation accessed the hardware monitor")

    monkeypatch.setattr("karbaal_guardian.ui.Fedora", unexpected_hardware_access)
    monkeypatch.setattr("karbaal_guardian.ui.LiveMonitor", unexpected_hardware_access)
    path = tmp_path / "preferences.json"
    path.write_text('{"low_battery_threshold": 70}')
    app = GuardianApplication(simulation=True, preference_file=path)
    notifications = []
    monkeypatch.setattr(app, "send_notification", lambda *args: notifications.append(args))
    app.register()
    app.activate()
    window = app.get_active_window()
    try:
        assert window.alert_threshold.get_value() == 20
        assert window.report.external_power_source == "Simulated"
        assert notifications == []
        window.simulated_charge.set_value(20)
        assert [identifier for identifier, _ in notifications] == [
            "simulation-low-battery-Simulated battery",
        ]
        assert isinstance(notifications[0][1], Gio.Notification)
        window.simulated_charge.set_value(19)
        window.simulated_ac.set_active(True)
        window.simulated_charge.set_value(18)
        assert len(notifications) == 1
        window.simulated_state.set_selected(1)
        window.simulated_ac.set_active(False)
        assert len(notifications) == 1
        window.simulated_state.set_selected(0)
        assert len(notifications) == 2
        window.alert_threshold.set_value(24)
        window.test_notification.emit("activated")
        assert notifications[-1][0] == "simulation-test-battery-alert"
        assert path.read_text() == '{"low_battery_threshold": 70}'
    finally:
        window.close()
        app.quit()


def test_dashboard_preview_and_responsive_navigation(tmp_path, monkeypatch):
    pytest.importorskip("gi")
    from karbaal_guardian.ui import Adw, DashboardPreview, Gtk, GuardianApplication, GuardianWindow

    Gtk.init_check()
    from gi.repository import Gdk, GLib

    if Gdk.Display.get_default() is None:
        pytest.skip("Display unavailable")

    app = GuardianApplication(simulation=True, preference_file=tmp_path / "preferences.json")
    app.set_application_id("io.github.karbaal.Guardian.DashboardTest")
    monkeypatch.setattr(app, "send_notification", lambda *_: None)
    app.register()
    app.activate()
    window = app.get_active_window()
    manager = app.get_style_manager()
    narrow_window = None

    def wait_for(predicate):
        deadline = monotonic() + 2
        while not predicate() and monotonic() < deadline:
            GLib.MainContext.default().iteration(False)
            sleep(0.01)
        assert predicate()

    try:
        wait_for(lambda: window.get_mapped() and window.get_width() >= 600)
        summary = window.summaries["Simulated battery"]
        assert not summary.details.get_expanded()
        assert summary.indicator.get_accessible_role() == Gtk.AccessibleRole.PROGRESS_BAR
        assert window.protection_link.grab_focus()
        for level, label in (
            (100, "Discharging"),
            (60, "Discharging"),
            (20, "Low battery"),
            (5, "Critical battery"),
        ):
            window.simulated_charge.set_value(level)
            assert summary.percentage.get_label() == f"{level}%"
            assert summary.indicator.get_fraction() == pytest.approx(level / 100)
            assert summary.status.get_label() == label
        assert summary.indicator.has_css_class("guardian-battery-critical")
        assert summary.health.get_label() == "92%"
        assert summary.power.get_label() == "7.4 W"
        assert summary.detail_rows["cycles"][1].get_label() == "120"
        assert not summary.detail_rows["full_Ah"][0].get_visible()

        summary.details.set_expanded(True)
        window.simulated_state.set_selected(1)
        window.simulated_ac.set_active(True)
        assert summary.details.get_expanded()
        assert summary.status.get_label() == "Charging"
        assert summary.power_row.get_title() == "Charging power"
        assert summary.power.get_label() == "23.8 W"

        window._show_diagnostics(None)
        assert window.diagnostics is not None
        sources = window.diagnostic_sources["Simulated battery"]
        assert not sources.get_expanded()
        sources.set_expanded(True)
        window.simulated_charge.set_value(60)
        assert window.diagnostic_sources["Simulated battery"].get_expanded()
        window.diagnostics.force_close()
        wait_for(lambda: window.diagnostics is None)

        picker = window.profile_picker
        assert not picker.custom.get_visible()
        theme = Gtk.IconTheme.get_for_display(Gdk.Display.get_default())
        assert theme.has_icon("guardian-laptop-symbolic")
        assert theme.has_icon("guardian-travel-bag-symbolic")
        for card, limits in zip(picker.cards[:3], [(60, 20), (80, 20), (100, 15)], strict=True):
            card.set_active(True)
            assert (picker.selected.maximum, window.threshold) == limits
            assert sum(item.get_active() for item in picker.cards) == 1
        picker.cards[3].set_active(True)
        assert picker.custom.get_visible()
        picker.maximum.set_value(72)
        picker.warning.set_value(24)
        assert picker.custom_label.get_label() == "72% max · 24% warning"
        assert window.threshold == 24
        assert not (tmp_path / "preferences.json").exists()

        expected = {
            DashboardPreview.CHARGING: ("Charging", "battery-good-charging-symbolic"),
            DashboardPreview.VERIFIED_LIMIT: (
                "Charge limit reached · Verified in simulation",
                "object-select-symbolic",
            ),
            DashboardPreview.DISCHARGING: ("Discharging", "battery-good-symbolic"),
            DashboardPreview.LOW: ("Low battery", "battery-low-symbolic"),
            DashboardPreview.CRITICAL: ("Critical battery", "battery-action-symbolic"),
            DashboardPreview.FULL: ("Fully charged", "battery-full-charged-symbolic"),
        }
        for scenario, (label, icon) in expected.items():
            window.simulated_preview.set_selected(scenario)
            assert summary.status.get_label() == label
            assert summary.status_icon.get_icon_name() == icon
            if scenario is DashboardPreview.VERIFIED_LIMIT:
                assert summary.percentage.get_label() == "72%"
                window.simulated_ac.set_active(False)
                assert summary.status.get_label() == "Not charging"

        window.simulated_preview.set_selected(DashboardPreview.UNAVAILABLE)
        assert window.dashboard_empty.get_visible()
        assert window.dashboard_message.get_label() == "Battery readings unavailable"
        assert window.summaries == {}
        assert window.protection_link.get_subtitle() == "Waiting for battery readings"

        assert not window.bottom_switcher.get_reveal()
        narrow_window = GuardianWindow(app)
        narrow_window.set_default_size(360, 620)
        narrow_window.present()
        wait_for(lambda: narrow_window.get_mapped() and narrow_window.bottom_switcher.get_reveal())
        assert 0 < narrow_window.get_width() <= 400
        narrow_window.protection_link.activate()
        assert narrow_window.stack.get_visible_child_name() == "protection"

        for scheme, dark in (
            (Adw.ColorScheme.FORCE_LIGHT, False),
            (Adw.ColorScheme.FORCE_DARK, True),
        ):
            manager.set_color_scheme(scheme)
            wait_for(lambda dark=dark: manager.get_dark() == dark)
    finally:
        manager.set_color_scheme(Adw.ColorScheme.DEFAULT)
        if narrow_window is not None:
            narrow_window.close()
        window.close()
        app.quit()
