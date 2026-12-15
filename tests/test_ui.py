# SPDX-License-Identifier: GPL-3.0-or-later
from datetime import UTC, datetime
from time import monotonic, sleep

import pytest

from karbaal_guardian.core import Report


def test_window_updates_and_exposes_pages():
    pytest.importorskip("gi")
    from karbaal_guardian.ui import Gtk, GuardianApplication

    Gtk.init_check()
    from gi.repository import Gdk, GLib

    if Gdk.Display.get_default() is None:
        pytest.skip("Display unavailable")

    class Fixture:
        def snapshot(self):
            return Report(datetime.now(UTC), {}, True, None, {})

    app = GuardianApplication(Fixture())
    app.register()
    app.activate()
    window = app.get_active_window()
    try:
        assert set(window.pages) == {"dashboard", "battery", "compatibility", "settings"}
        for name in window.pages:
            window.stack.set_visible_child_name(name)
            assert window.stack.get_visible_child_name() == name
        deadline = monotonic() + 2
        while window.report is None and monotonic() < deadline:
            GLib.MainContext.default().iteration(False)
            sleep(0.01)
        assert window.report is not None
        assert window.report.external_power is True
    finally:
        window.close()
        app.quit()
