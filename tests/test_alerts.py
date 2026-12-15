# SPDX-License-Identifier: GPL-3.0-or-later
from dataclasses import replace
from datetime import UTC, datetime

import pytest

from karbaal_guardian.alerts import (
    DEFAULT_LOW_BATTERY_THRESHOLD,
    LowBatteryWarning,
    WarningPolicy,
)
from karbaal_guardian.core import Battery, Report, Source
from karbaal_guardian.preferences import (
    load_acknowledgment,
    load_threshold,
    save_acknowledgment,
    save_threshold,
)
from karbaal_guardian.protection import AcknowledgmentMode, PowerAction

POLICY = WarningPolicy("Desk", DEFAULT_LOW_BATTERY_THRESHOLD)


def report_at(percentage, *, state="Discharging", ac=False):
    readings = {"state": state}
    if percentage is not None:
        readings["percentage"] = percentage
    battery = Battery("BAT0", readings)
    return Report(datetime.now(UTC), {"BAT0": {Source.UPOWER: battery}}, ac, Source.UPOWER, {})


def test_one_warning_per_episode_with_missing_readings_and_state_flaps():
    warning = LowBatteryWarning()
    warning.update(report_at(21), POLICY, 0)
    assert not warning.active
    warning.update(report_at(20), POLICY, 1)
    assert warning.visible(1)
    warning.update(report_at(None), POLICY, 2)
    assert warning.visible(2)
    assert warning.percentage is None
    warning.acknowledge()
    warning.update(report_at(19, state="Charging"), POLICY, 3)
    warning.update(report_at(19), POLICY, 4)
    assert not warning.visible(4)
    warning.update(report_at(21, state="Unknown"), POLICY, 5)
    warning.update(report_at(20), POLICY, 6)
    assert warning.visible(6)


def test_ac_cancels_the_warning_snooze_and_action():
    warning = LowBatteryWarning()
    action = replace(POLICY, action=PowerAction.HIBERNATE, automatic=True)
    warning.update(report_at(20), action, 0)
    assert warning.deadline == 30
    warning.update(report_at(20, ac=True), action, 30)
    assert not warning.active
    assert not warning.take_action(30, automatic=True)
    warning.update(report_at(19), action, 31)
    warning.snooze(32, 300)
    assert not warning.visible(331)
    assert warning.visible(332)
    assert warning.deadline is None
    warning.update(report_at(19, ac=True), action, 333)
    assert warning.snoozed_until is None


@pytest.mark.parametrize("state", ["Charging", "Full", "Not charging", "Unknown"])
def test_alert_requires_discharging(state):
    warning = LowBatteryWarning()
    warning.update(report_at(5, state=state), POLICY, 0)
    assert not warning.active


def test_standard_never_arms_and_strict_manual_action_does_not_wait():
    warning = LowBatteryWarning()
    standard = replace(
        POLICY,
        acknowledgment=AcknowledgmentMode.STANDARD,
        action=PowerAction.HIBERNATE,
        automatic=True,
    )
    warning.update(report_at(20), standard, 0)
    assert warning.deadline is None
    assert not warning.take_action(100, automatic=True)
    warning.clear()
    strict = replace(standard, acknowledgment=AcknowledgmentMode.STRICT, automatic=False)
    warning.update(report_at(20), strict, 0)
    assert warning.take_action(0, automatic=False)
    assert not warning.take_action(0, automatic=False)


def test_pending_action_is_canceled_on_policy_change_or_telemetry_loss():
    warning = LowBatteryWarning()
    action = replace(POLICY, action=PowerAction.SUSPEND, automatic=True)
    warning.update(report_at(20), action, 0)
    warning.update(report_at(19), replace(action, timeout=40), 1)
    assert warning.deadline is None
    warning.clear()
    warning.update(report_at(20), action, 0)
    warning.update(report_at(19, ac=None), action, 1)
    assert warning.visible(31)
    warning.update(report_at(19), action, 32)
    assert not warning.take_action(32, automatic=True)
    warning.clear()
    warning.update(report_at(20), action, 0)
    assert not warning.take_action(29, automatic=True)
    assert warning.take_action(30, automatic=True)
    assert not warning.take_action(31, automatic=True)


def test_preferences_persist_and_recover(tmp_path):
    path = tmp_path / "guardian" / "preferences.json"
    assert load_threshold(path) == 20
    assert load_acknowledgment(path) is AcknowledgmentMode.PERSISTENT
    save_threshold(path, 27)
    save_acknowledgment(path, AcknowledgmentMode.STRICT)
    assert load_threshold(path) == 27
    save_threshold(path, 28)
    assert load_acknowledgment(path) is AcknowledgmentMode.STRICT
    for invalid in ("{", "[]", '{"low_battery_threshold": true}', '{"low_battery_threshold": 101}'):
        path.write_text(invalid, encoding="utf-8")
        assert load_threshold(path) == 20
        assert load_acknowledgment(path) is AcknowledgmentMode.PERSISTENT
