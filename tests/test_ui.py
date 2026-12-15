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
        assert not hasattr(window, "simulated_preview")
        for name in window.pages:
            window.stack.set_visible_child_name(name)
            assert window.stack.get_visible_child_name() == name
        deadline = monotonic() + 2
        while window.report is None and monotonic() < deadline:
            GLib.MainContext.default().iteration(False)
            sleep(0.01)
        assert window.report is not None
        assert window.report.external_power is True
        charging = window.charging_controls
        assert charging.observed is None
        assert not charging.pause.get_sensitive()
        assert not charging.full.get_sensitive()
        assert not charging.resume.get_sensitive()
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
        assert not first.health_card.get_visible()
        assert not first.power_card.get_visible()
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
        monitor.warning_pending = True
        monitor._changed()
        deadline = monotonic() + 2
        while len(updates) < 3 and monotonic() < deadline:
            GLib.MainContext.default().iteration(False)
            sleep(0.01)
        assert len(updates) == 3
        assert monitor.timer
        monitor.warning_pending = False
        monitor.set_paused(True)
        assert monitor.timer == 0
    finally:
        monitor.close()
    assert monitor.refresh() is False


def test_simulation_and_native_notifications(tmp_path, monkeypatch):
    pytest.importorskip("gi")
    from karbaal_guardian.ui import Adw, Gtk, GuardianApplication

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
        developer_mode = window.simulated_preview.get_ancestor(Adw.PreferencesGroup)
        assert developer_mode.get_title() == "Developer Mode"
        assert notifications == []
        window.simulated_charge.set_value(20)
        assert [identifier for identifier, _ in notifications] == [
            "simulation-low-battery",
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

    def activate_response(widget, label):
        if isinstance(widget, Gtk.Button) and widget.get_label() == label:
            widget.emit("clicked")
            return True
        child = widget.get_first_child()
        while child is not None:
            if activate_response(child, label):
                return True
            child = child.get_next_sibling()
        return False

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
        assert summary.health_card.value.get_label() == "92%"
        assert summary.power_card.value.get_label() == "7.4 W"
        assert summary.detail_rows["cycles"][1].get_label() == "120"
        assert not summary.detail_rows["full_Ah"][0].get_visible()

        summary.details.set_expanded(True)
        window.simulated_state.set_selected(1)
        window.simulated_ac.set_active(True)
        assert summary.details.get_expanded()
        assert summary.status.get_label() == "Charging"
        assert summary.power_card.label.get_label() == "Charging power"
        assert summary.power_card.value.get_label() == "23.8 W"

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
        theme = Gtk.IconTheme.get_for_display(Gdk.Display.get_default())
        assert theme.has_icon("guardian-laptop-symbolic")
        assert theme.has_icon("guardian-travel-bag-symbolic")
        for card, limits in zip(picker.cards[:3], [(60, 20), (80, 20), (100, 15)], strict=True):
            card.set_active(True)
            assert (picker.selected.maximum, window.threshold) == limits
            assert sum(item.get_active() for item in picker.cards) == 1

        def activate_profile_action(name, profile=None):
            index = picker.library.profiles.index(profile or picker.selected)
            menu_button = picker.cards[index].get_parent().get_last_child()
            assert isinstance(menu_button, Gtk.MenuButton)
            assert menu_button.activate_action(f"profile.{name}", None)

        activate_profile_action("edit", picker.library.profiles[0])
        editor = picker.editor
        editor.name.set_text("Desk Review")
        editor.save.emit("clicked")
        wait_for(lambda: picker.editor is None)
        assert picker.selected.id == "travel"
        assert picker.library.profiles[0].name == "Desk Review"

        picker.cards[3].set_active(True)
        activate_profile_action("edit")
        editor = picker.editor
        wait_for(lambda: editor.get_content().get_mapped())
        editor.maximum.set_value(72)
        editor.warning.set_value(24)
        editor.save.emit("clicked")
        wait_for(lambda: picker.editor is None)
        assert picker.selected.maximum == 72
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

        from karbaal_guardian.protection import ChargingMode, PowerAction, ReturnCondition

        controls = window.charging_controls
        window.simulated_preview.set_selected(DashboardPreview.CHARGING)
        original = picker.selected
        controls.pause.emit("clicked")
        assert controls.observed.mode is ChargingMode.PAUSED
        assert "paused" in controls.status.get_subtitle()
        wait_for(lambda: summary.status.get_label() == "Not charging")
        controls.resume.emit("clicked")
        assert controls.observed.mode is ChargingMode.PROFILE
        controls.full.emit("clicked")
        full_confirmation = window.get_visible_dialog()
        assert activate_response(full_confirmation, "Start Preview")
        wait_for(lambda: window.get_visible_dialog() is None)
        assert controls.observed.maximum == 100
        assert picker.selected == original
        window.simulated_charge.set_value(100)
        assert controls.observed.maximum == 72

        window.simulated_charge.set_value(42)
        controls.start_full(ReturnCondition.TIMER, 1)
        assert controls.timer
        assert controls.observed.mode is ChargingMode.FULL
        window._fail_simulated_readback(None)
        window.simulated_ac.set_active(False)
        assert controls.observed.mode is ChargingMode.FULL
        assert controls.readback_failed
        controls.resume.emit("clicked")
        assert controls.observed.mode is ChargingMode.PROFILE
        assert not controls.timer
        window.simulated_ac.set_active(True)
        window.simulated_pause.set_active(False)
        assert not controls.pause.get_sensitive()
        assert controls.full.get_sensitive()

        picker._new(None)
        editor = picker.editor
        editor.name.set_text("Weekend")
        editor.icon.set_selected(4)
        editor.action.set_selected(1)
        editor.fallback.set_active(True)
        editor.timeout.set_value(45)
        editor.save.emit("clicked")
        wait_for(lambda: picker.editor is None)
        assert picker.selected.name == "Weekend"
        assert picker.selected.action is PowerAction.HIBERNATE
        assert picker.selected.automatic_fallback
        activate_profile_action("duplicate")
        assert picker.selected.name == "Copy of Weekend"
        assert not picker.selected.automatic_fallback
        duplicate_id = picker.selected.id
        activate_profile_action("delete")
        confirmation = window.get_visible_dialog()
        assert confirmation.get_heading() == "Delete this profile?"
        assert activate_response(confirmation, "Delete")
        wait_for(lambda: window.get_visible_dialog() is None)
        assert duplicate_id not in {profile.id for profile in picker.library.profiles}
        activate_profile_action("restore")
        restoration = window.get_visible_dialog()
        assert activate_response(restoration, "Restore Defaults")
        wait_for(lambda: window.get_visible_dialog() is None)
        assert [profile.id for profile in picker.library.profiles[:4]] == [
            "desk",
            "balanced",
            "travel",
            "custom",
        ]
        assert picker.library.profiles[3].maximum == 60
        assert picker.library.profiles[-1].name == "Weekend"
        picker.cards[-1].set_active(True)

        window.simulated_preview.set_selected(DashboardPreview.UNAVAILABLE)
        assert window.dashboard_empty.get_visible()
        assert window.dashboard_message.get_label() == "Battery readings unavailable"
        assert window.summaries == {}
        assert window.protection_link.get_title() == "Weekend"
        assert window.protection_link.get_subtitle() == (
            "Active simulated profile · Waiting for battery readings"
        )

        assert not window.bottom_switcher.get_reveal()
        narrow_window = GuardianWindow(app)
        narrow_window.set_default_size(360, 620)
        narrow_window.present()
        assert narrow_window.profile_picker.selected.name == "Weekend"
        assert narrow_window.charging_controls.observed.mode is ChargingMode.PROFILE
        wait_for(lambda: narrow_window.get_mapped() and narrow_window.bottom_switcher.get_reveal())
        assert 0 < narrow_window.get_width() <= 400
        narrow_window.protection_link.activate()
        assert narrow_window.stack.get_visible_child_name() == "protection"
        narrow_picker = narrow_window.profile_picker
        active_card = narrow_picker.cards[-1]
        wait_for(lambda: active_card.get_mapped())
        assert narrow_window.get_width() <= 400
        assert active_card.grab_focus()
        assert active_card.get_parent().has_css_class("active")
        assert window.charging_controls.pause.get_parent() == window.charging_controls.quick_actions
        assert (
            window.charging_controls.resume.get_parent() == window.charging_controls.quick_actions
        )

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


def test_settings_opens_native_about_dialog(tmp_path, monkeypatch):
    pytest.importorskip("gi")
    from karbaal_guardian import ui
    from karbaal_guardian.build_info import BuildInfo

    ui.Gtk.init_check()
    if ui.Gdk.Display.get_default() is None:
        pytest.skip("Display unavailable")

    commit = "a" * 40
    build = BuildInfo("2.0", "13.fc45", commit)
    monkeypatch.setattr(ui, "running_build", lambda: build)
    monkeypatch.setattr(ui, "operating_system", lambda: "Test Fedora")
    monkeypatch.setattr(ui, "version_diagnostics", lambda running: running.summary())
    app = ui.GuardianApplication(simulation=True, preference_file=tmp_path / "preferences.json")
    app.set_application_id("io.github.karbaal.Guardian.AboutTest")
    app.register()
    app.activate()
    window = app.get_active_window()
    try:
        window.stack.set_visible_child_name("settings")

        def find_about(widget):
            if isinstance(widget, ui.Adw.ButtonRow) and widget.get_title() == "About Guardian":
                return widget
            child = widget.get_first_child()
            while child is not None:
                if match := find_about(child):
                    return match
                child = child.get_next_sibling()
            return None

        row = find_about(window.pages["settings"])
        assert row is not None
        row.emit("activated")
        about = window.get_visible_dialog()
        assert isinstance(about, ui.Adw.AboutDialog)
        assert about.get_application_name() == "Guardian"
        assert about.get_application_icon() == ui.APPLICATION_ID
        assert about.get_version() == "2.0"
        assert about.get_developer_name() == "Karbaal"
        assert about.get_license_type() == ui.Gtk.License.GPL_3_0
        assert "13.fc45" in about.get_comments() and commit in about.get_comments()
        assert "Test Fedora" in about.get_comments()
        assert about.get_debug_info() == build.summary()
        about.close()
    finally:
        window.close()
        app.quit()


def test_live_profile_selection_applies_and_verifies_limit(tmp_path):
    pytest.importorskip("gi")
    from karbaal_guardian.charge_bus import ChargeBusError
    from karbaal_guardian.ui import Gio, Gtk, GuardianApplication

    Gtk.init_check()
    from gi.repository import Gdk

    if Gdk.Display.get_default() is None:
        pytest.skip("Display unavailable")

    class Fixture:
        def snapshot(self):
            return Report(datetime.now(UTC), {}, True, None, {})

    app = GuardianApplication(Fixture(), preference_file=tmp_path / "preferences.json")
    app.set_application_id("io.github.karbaal.Guardian.UiChargeTest")
    app.register()
    app.activate()
    window = app.get_active_window()
    controls = window.charging_controls
    operations = []
    pending_reads = []
    defer_reads = False
    readback = {"limit": "Supported", "end": 60, "override": ""}

    def call(method, args, complete):
        if method == "GetStatus":
            if defer_reads:
                pending_reads.append(complete)
            else:
                complete((dict(readback),), None)
        else:
            operations.append((method, args.unpack(), complete))

    def select(profile_id):
        library = window.profile_picker.library
        index = next(i for i, profile in enumerate(library.profiles) if profile.id == profile_id)
        window.profile_picker.cards[index].set_active(True)

    def requested_limit(maximum):
        method, args, complete = operations.pop()
        assert (method, args) == ("Apply", (maximum,))
        return complete

    try:
        controls.live_call = call
        window._show_diagnostics(None)
        select("travel")
        assert window.profile_picker.selected.id == "travel"
        assert "Charging change pending" in controls.status.get_subtitle()
        assert "Driver reports 60%" in controls.status.get_subtitle()
        complete = requested_limit(100)
        assert "Waiting for charging authorization" in controls.message.get_title()

        select("balanced")
        assert window.profile_picker.selected.id == "travel"
        assert not operations

        for code, hint in (
            (ChargeBusError.REQUIRED, "Administrator authentication is required"),
            (ChargeBusError.CANCELLED, "Authentication was canceled"),
            (ChargeBusError.NO_AGENT, "The authentication agent is unavailable"),
            (ChargeBusError.DENIED, "Charging authorization was denied"),
        ):
            error = Gio.DBusError.new_for_dbus_error(code.dbus_name, "technical detail")
            complete(None, error)
            assert hint in controls.message.get_title()
            assert "Selected limit applied" not in controls.status.get_subtitle()
            assert "GDBus" not in controls.message.get_title()
            assert code.dbus_name in window.charging_diagnostic_row.get_subtitle()
            assert "technical detail" in window.charging_diagnostic_row.get_subtitle()
            assert "Selected limit awaiting authorization" in controls.status.get_subtitle()
            assert "Driver reports 60%" in controls.status.get_subtitle()
            assert controls.apply.get_label() == "Authorize and Apply"
            controls.apply.emit("clicked")
            complete = requested_limit(100)
            assert "Waiting for charging authorization" in controls.message.get_title()

        for code, hint in (
            (ChargeBusError.UNSUPPORTED_SESSION, "System policy blocks charging changes"),
            (ChargeBusError.FAILED, "The charging operation failed"),
        ):
            complete(None, Gio.DBusError.new_for_dbus_error(code.dbus_name, "test"))
            assert hint in controls.message.get_title()
            assert "Selected limit applied" not in controls.status.get_subtitle()
            assert controls.apply.get_label() == "Apply Charge Limit"
            controls.apply.emit("clicked")
            complete = requested_limit(100)

        complete((), None)
        assert "Selected limit failed" in controls.status.get_subtitle()
        assert "driver did not confirm" in controls.message.get_title()
        controls.apply.emit("clicked")
        complete = requested_limit(100)
        defer_reads = True
        controls.refresh_live()
        complete((), None)
        assert "Charging change pending" in controls.status.get_subtitle()
        assert "Verifying" in controls.message.get_title()
        stale = pending_reads.pop()
        stale((dict(readback, end=100),), None)
        assert "Charging change pending" in controls.status.get_subtitle()
        readback["end"] = 100
        pending_reads.pop()((dict(readback),), None)
        assert "Selected limit applied" in controls.status.get_subtitle()
        assert "Driver reports 100%" in controls.status.get_subtitle()
        defer_reads = False

        for profile_id, maximum in (("balanced", 80), ("desk", 60)):
            select(profile_id)
            assert window.profile_picker.selected.id == profile_id
            assert "Charging change pending" in controls.status.get_subtitle()
            complete = requested_limit(maximum)
            readback["end"] = maximum
            complete((), None)
            assert "Selected limit applied" in controls.status.get_subtitle()
            assert f"Driver reports {maximum}%" in controls.status.get_subtitle()

        select("custom")
        assert window.profile_picker.selected.id == "custom"
        assert "Selected limit applied" in controls.status.get_subtitle()
        assert not operations
        window.alert_threshold.set_value(24)
        window.profile_picker._duplicate(None, None, window.profile_picker.selected)
        assert window.profile_picker.selected.id == "custom"
        assert not operations

        readback["limit"] = "Conflicting"
        select("travel")
        assert "Selected limit failed" in controls.status.get_subtitle()
        assert "Another service manages charging" in controls.message.get_title()
        assert not operations
    finally:
        window.close()
        app.quit()


def test_profile_activation_does_not_skip_apply_using_stale_preflight_readback():
    pytest.importorskip("gi")
    from karbaal_guardian.protection import BUILT_INS_BY_ID
    from karbaal_guardian.ui import Gtk

    Gtk.init_check()
    from gi.repository import Gdk

    from karbaal_guardian.charging_controls import ChargingControls

    if Gdk.Display.get_default() is None:
        pytest.skip("Display unavailable")

    calls = []

    def queue(method, args, complete):
        calls.append((method, args.unpack() if args else None, complete))

    controls = ChargingControls(BUILT_INS_BY_ID["desk"], simulation=False, live_call=queue)
    try:
        assert not calls
        controls.refresh_live()
        controls.set_profile(BUILT_INS_BY_ID["balanced"])
        method, _, stale = calls.pop()
        assert method == "GetStatus"
        stale(({"limit": "Supported", "end": 80, "override": ""},), None)
        assert controls.live_busy
        method, _, fresh = calls.pop()
        assert method == "GetStatus"
        fresh(({"limit": "Supported", "end": 60, "override": ""},), None)
        method, args, _ = calls.pop()
        assert (method, args) == ("Apply", (80,))
        assert "Charging change pending" in controls.status.get_subtitle()
    finally:
        controls.close()
