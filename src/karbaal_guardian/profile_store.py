# SPDX-License-Identifier: GPL-3.0-or-later
"""Versioned storage shared by independent live and simulation profile libraries."""

import fcntl
import json
from dataclasses import asdict, replace
from pathlib import Path

from .preferences import load_acknowledgment, load_threshold, write_json
from .protection import PROFILE_ICONS, AcknowledgmentMode, PowerAction, Profile, ProfileLibrary


def _integer(value: object, minimum: int, maximum: int) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError("Invalid profile number")
    return value


def _flag(value: object) -> bool:
    if type(value) is not bool:
        raise ValueError("Invalid profile switch")
    return value


def _profile(raw: dict) -> Profile:
    name = raw["name"]
    description = raw["description"]
    profile_id = raw["id"]
    icon = raw["icon"]
    if (
        not isinstance(profile_id, str)
        or not profile_id
        or not isinstance(name, str)
        or not name.strip()
        or not isinstance(description, str)
        or icon not in PROFILE_ICONS
    ):
        raise ValueError("Invalid profile identity")
    action = PowerAction(raw["action"])
    return Profile(
        profile_id,
        name,
        description,
        icon,
        _integer(raw["maximum"], 1, 100),
        _integer(raw["warning"], 1, 100),
        _flag(raw["notifications"]),
        action,
        _integer(raw["timeout"], 5, 600),
        _flag(raw["automatic_fallback"]) and action is not PowerAction.NOTIFY,
        AcknowledgmentMode(raw.get("acknowledgment", AcknowledgmentMode.PERSISTENT)),
    )


def live_defaults(preferences: Path) -> ProfileLibrary:
    defaults = ProfileLibrary()
    return defaults.save(
        replace(
            defaults.active,
            warning=load_threshold(preferences),
            acknowledgment=load_acknowledgment(preferences),
        )
    )


def load_profiles(path: Path, *, defaults: ProfileLibrary | None = None) -> ProfileLibrary:
    try:
        stored = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return defaults or ProfileLibrary()
    try:
        if type(stored["version"]) is not int or stored["version"] != 1:
            raise ValueError("Unsupported profile format")
        profiles = tuple(_profile(raw) for raw in stored["profiles"])
        ids = {profile.id for profile in profiles}
        if len(ids) != len(profiles) or stored["active"] not in ids:
            raise ValueError("Invalid profile selection")
        return ProfileLibrary(profiles, stored["active"])
    except (TypeError, KeyError) as error:
        raise ValueError("Invalid profile format") from error


class ProfileConflict(OSError):
    """The profile library changed in another process."""


def save_profiles(
    path: Path,
    library: ProfileLibrary,
    *,
    expected: ProfileLibrary,
    defaults: ProfileLibrary | None = None,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_suffix(".lock").open("a", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            current = load_profiles(path, defaults=defaults)
        except ValueError as error:
            raise ProfileConflict from error
        if current != expected:
            raise ProfileConflict
        write_json(
            path,
            {
                "version": 1,
                "active": library.active_id,
                "profiles": [asdict(profile) for profile in library.profiles],
            },
            durable=True,
        )
