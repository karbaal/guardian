# SPDX-License-Identifier: GPL-3.0-or-later
from dataclasses import replace

import pytest

from karbaal_guardian.profile_store import ProfileConflict, load_profiles, save_profiles
from karbaal_guardian.protection import (
    ChargingMode,
    ChargingOverride,
    ChargingState,
    PowerAction,
    ProfileLibrary,
    ReturnCondition,
)


def test_preview_profiles_round_trip_and_restore(tmp_path):
    path = tmp_path / "simulation-profiles.json"
    defaults = load_profiles(path)
    edited = defaults.save(replace(defaults.active, name="Office", maximum=65))
    custom = replace(
        edited.active,
        id="weekend",
        name="Weekend",
        warning=18,
        notifications=False,
        action=PowerAction.HIBERNATE,
        timeout=45,
        automatic_fallback=True,
    )
    library = edited.save(custom).delete("balanced")
    save_profiles(path, library, expected=defaults)
    assert load_profiles(path) == library
    assert library.active == custom

    with pytest.raises(ProfileConflict):
        save_profiles(path, defaults, expected=defaults)
    restored = library.restore_defaults()
    assert restored.active == custom
    assert restored.profiles[:4] == defaults.profiles
    save_profiles(path, restored, expected=library)
    assert load_profiles(path) == restored
    remaining = restored.delete("weekend")
    assert remaining.active.id == "desk"


def test_invalid_profile_file_is_not_rewritten(tmp_path):
    path = tmp_path / "simulation-profiles.json"
    path.write_text('{"version": 2}')
    with pytest.raises(ValueError):
        load_profiles(path)
    with pytest.raises(ProfileConflict):
        save_profiles(path, ProfileLibrary(), expected=ProfileLibrary())
    assert path.read_text() == '{"version": 2}'


def test_overrides_are_transient_and_have_explicit_return_conditions():
    library = ProfileLibrary()
    desk, balanced, *_ = library.profiles
    full = ChargingOverride(ChargingMode.FULL, ReturnCondition.FULL)
    timer = ChargingOverride(ChargingMode.FULL, ReturnCondition.TIMER, deadline=100)
    paused = ChargingOverride(ChargingMode.PAUSED)
    assert ChargingState.effective(desk, full).maximum == 100
    assert ChargingState.effective(balanced, full).maximum == 100
    assert ChargingState.effective(balanced, None).maximum == 80
    assert ChargingState.effective(desk, paused).mode is ChargingMode.PAUSED
    assert not full.expired(ac=True, percentage=99, now=0)
    assert full.expired(ac=True, percentage=100, now=0)
    assert not timer.expired(ac=True, percentage=100, now=99)
    assert timer.expired(ac=True, percentage=50, now=100)
    assert paused.expired(ac=False, percentage=None, now=0)
    assert not paused.expired(ac=None, percentage=None, now=0)
    assert library.active.maximum == 60


def test_profile_file_without_mode_uses_persistent_acknowledgment(tmp_path):
    import json

    from karbaal_guardian.protection import AcknowledgmentMode

    path = tmp_path / "simulation-profiles.json"
    defaults = ProfileLibrary()
    save_profiles(path, defaults, expected=defaults)
    legacy = json.loads(path.read_text())
    for profile in legacy["profiles"]:
        del profile["acknowledgment"]
    path.write_text(json.dumps(legacy))
    assert load_profiles(path).active.acknowledgment is AcknowledgmentMode.PERSISTENT

    updated = defaults.save(replace(defaults.active, acknowledgment=AcknowledgmentMode.STRICT))
    save_profiles(path, updated, expected=defaults)
    assert load_profiles(path) == updated


def test_live_migration_preserves_warning_but_keeps_power_actions_off(tmp_path):
    from karbaal_guardian.preferences import save_acknowledgment, save_threshold
    from karbaal_guardian.profile_store import live_defaults
    from karbaal_guardian.protection import AcknowledgmentMode, PowerAction

    preferences = tmp_path / "preferences.json"
    save_threshold(preferences, 27)
    save_acknowledgment(preferences, AcknowledgmentMode.STRICT)
    live = tmp_path / "profiles.json"
    defaults = live_defaults(preferences)
    migrated = load_profiles(live, defaults=defaults)
    assert migrated.active.warning == 27
    assert migrated.active.acknowledgment is AcknowledgmentMode.STRICT
    assert migrated.active.action is PowerAction.NOTIFY
    assert not migrated.active.automatic_fallback
    save_profiles(live, migrated, expected=defaults, defaults=defaults)
    save_threshold(preferences, 31)
    assert load_profiles(live, defaults=live_defaults(preferences)) == migrated
