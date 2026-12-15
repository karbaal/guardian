# SPDX-License-Identifier: GPL-3.0-or-later
from dataclasses import replace
from time import monotonic as wall_clock
from time import sleep

import pytest

from karbaal_guardian.protection import AcknowledgmentMode, PowerAction


def test_acknowledgment_modes_and_simulated_power_actions(tmp_path, monkeypatch):
    pytest.importorskip("gi")
    from karbaal_guardian.ui import Gtk, GuardianApplication

    Gtk.init_check()
    from gi.repository import Gdk, GLib

    if Gdk.Display.get_default() is None:
        pytest.skip("Display unavailable")

    clock = [0.0]
    monkeypatch.setattr("karbaal_guardian.warning.monotonic", lambda: clock[0])
    app = GuardianApplication(simulation=True, preference_file=tmp_path / "preferences.json")
    app.set_application_id("io.github.karbaal.Guardian.WarningTest")
    notifications = []
    withdrawn = []
    actions = []
    monkeypatch.setattr(
        app, "send_notification", lambda identifier, _: notifications.append(identifier)
    )
    monkeypatch.setattr(app, "withdraw_notification", withdrawn.append)
    app.register()
    app.activate()
    window = app.get_active_window()
    controller = window.warning
    controller.simulate_action = lambda action, automatic: actions.append((action, automatic))
    profile = window.profile_picker.selected

    def choose(mode, *, action=PowerAction.NOTIFY, automatic=False):
        config = replace(profile, acknowledgment=mode, action=action, automatic_fallback=automatic)
        assert window.profile_picker._update(window.profile_picker.library.save(config))
        window._preview_warning(None)

    def settle(predicate):
        deadline = wall_clock() + 2
        while not predicate() and wall_clock() < deadline:
            GLib.MainContext.default().iteration(False)
            sleep(0.01)
        assert predicate()

    try:
        choose(AcknowledgmentMode.STANDARD)
        assert controller.window is None
        assert notifications == ["simulation-low-battery"]
        window.simulated_charge.set_value(19)
        assert len(notifications) == 1

        choose(AcknowledgmentMode.PERSISTENT)
        warning = controller.window
        settle(lambda: warning.get_mapped())
        assert not warning.get_modal()
        assert warning.reading.get_label() == "20%"
        assert warning.threshold.get_label() == "Warning threshold: 20%"
        assert warning.profile.get_label() == "Profile: Desk Mode"
        warning.close()
        assert controller.window is warning
        clock[0] = 100
        assert controller.window is warning
        window.simulated_charge.set_value(18)
        assert controller.window is warning
        assert warning.reading.get_label() == "18%"
        warning.continue_button.emit("activated")
        assert controller.window is None
        window.simulated_charge.set_value(17)
        assert controller.window is None

        choose(AcknowledgmentMode.STRICT, action=PowerAction.HIBERNATE, automatic=True)
        warning = controller.window
        assert warning.action.get_subtitle() == "Hibernate in 30 seconds"
        assert not warning.continue_button.get_sensitive()
        warning.phrase.set_text("continue")
        warning.continue_button.emit("activated")
        assert controller.window is warning
        warning.cancel.emit("activated")
        assert controller.state.deadline is None
        assert controller.window is warning
        assert warning.execute.get_title() == "Hibernate Now"
        warning.execute.emit("activated")
        assert actions == [(PowerAction.HIBERNATE, False)]
        assert controller.window is None

        choose(AcknowledgmentMode.STRICT, action=PowerAction.HIBERNATE, automatic=True)
        warning = controller.window
        warning.phrase.set_text("CONTINUE")
        assert warning.snooze.get_sensitive()
        warning.snooze.emit("activated")
        assert controller.window is None
        assert controller.state.deadline is None
        controller._stop_timer()
        clock[0] += 300
        controller._tick()
        assert controller.window is not None
        assert not controller.window.continue_button.get_sensitive()
        assert actions == [(PowerAction.HIBERNATE, False)]

        choose(AcknowledgmentMode.PERSISTENT, action=PowerAction.SUSPEND, automatic=True)
        clock[0] += 30
        window.simulated_ac.set_active(True)
        assert controller.window is None
        controller.execute(automatic=True)
        assert actions == [(PowerAction.HIBERNATE, False)]
        assert not controller.timer
        assert withdrawn[-1] == "simulation-low-battery"

        choose(AcknowledgmentMode.PERSISTENT, action=PowerAction.SUSPEND, automatic=True)
        clock[0] += 30
        controller._stop_timer()
        controller._tick()
        assert actions == [(PowerAction.HIBERNATE, False), (PowerAction.SUSPEND, True)]
        assert controller.window is None
        assert not (tmp_path / "preferences.json").exists()
    finally:
        window.close()
        app.quit()
