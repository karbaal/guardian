# SPDX-License-Identifier: GPL-3.0-or-later
from datetime import UTC, datetime

import pytest

from karbaal_guardian.alerts import DEFAULT_LOW_BATTERY_THRESHOLD, LowBatteryAlerts
from karbaal_guardian.core import Battery, Report, Source
from karbaal_guardian.preferences import load_threshold, save_threshold


def report_at(percentage, *, state="Discharging", ac=False):
    readings = {"state": state}
    if percentage is not None:
        readings["percentage"] = percentage
    battery = Battery("BAT0", readings)
    return Report(datetime.now(UTC), {"BAT0": {Source.UPOWER: battery}}, ac, Source.UPOWER, {})


def test_alert_at_20_percent_and_once_per_episode():
    alerts = LowBatteryAlerts()
    threshold = DEFAULT_LOW_BATTERY_THRESHOLD
    assert threshold == 20
    assert alerts.update(report_at(21), threshold) == []
    assert alerts.update(report_at(20), threshold) == [("BAT0", 20)]
    assert alerts.update(report_at(20), threshold) == []
    assert alerts.update(report_at(None), threshold) == []
    assert alerts.update(report_at(19), threshold) == []
    assert alerts.update(report_at(21), threshold) == []
    assert alerts.update(report_at(20), threshold) == [("BAT0", 20)]


def test_ac_suppresses_alert_even_if_state_is_discharging():
    alerts = LowBatteryAlerts()
    assert alerts.update(report_at(21), 20) == []
    assert alerts.update(report_at(20, ac=True), 20) == []
    assert alerts.update(report_at(20), 20) == [("BAT0", 20)]
    assert alerts.update(report_at(19, ac=True), 20) == []
    assert alerts.update(report_at(19), 20) == [("BAT0", 19)]


@pytest.mark.parametrize("state", ["Charging", "Full", "Not charging", "Unknown"])
def test_alert_requires_discharging(state):
    assert LowBatteryAlerts().update(report_at(5, state=state), 20) == []


def test_configured_threshold_is_inclusive():
    alerts = LowBatteryAlerts()
    assert alerts.update(report_at(26), 25) == []
    assert alerts.update(report_at(25), 25) == [("BAT0", 25)]


def test_preferences_persist_and_recover(tmp_path):
    path = tmp_path / "guardian" / "preferences.json"
    assert load_threshold(path) == 20
    save_threshold(path, 27)
    assert load_threshold(path) == 27
    for invalid in ("{", "[]", '{"low_battery_threshold": true}', '{"low_battery_threshold": 101}'):
        path.write_text(invalid, encoding="utf-8")
        assert load_threshold(path) == 20
