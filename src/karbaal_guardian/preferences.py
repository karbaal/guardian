# SPDX-License-Identifier: GPL-3.0-or-later
"""User preferences stored independently of hardware configuration."""

import json
import logging
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from .alerts import DEFAULT_LOW_BATTERY_THRESHOLD
from .protection import AcknowledgmentMode

LOG = logging.getLogger(__name__)


def preference_path() -> Path:
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    if not config.is_absolute():
        config = Path.home() / ".config"
    return config / "karbaal-guardian" / "preferences.json"


def load_threshold(path: Path) -> int:
    try:
        stored = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(stored, dict):
            value = stored.get("low_battery_threshold")
            if type(value) is int and 1 <= value <= 100:
                return value
        LOG.warning("invalid_notification_preferences")
    except FileNotFoundError:
        pass
    except (OSError, ValueError):
        LOG.warning("notification_preferences_unreadable", exc_info=True)
    return DEFAULT_LOW_BATTERY_THRESHOLD


def _settings(path: Path) -> dict:
    try:
        stored = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}
    return stored if isinstance(stored, dict) else {}


def load_acknowledgment(path: Path) -> AcknowledgmentMode:
    try:
        return AcknowledgmentMode(
            _settings(path).get("acknowledgment", AcknowledgmentMode.PERSISTENT)
        )
    except (OSError, ValueError):
        return AcknowledgmentMode.PERSISTENT


def save_acknowledgment(path: Path, mode: AcknowledgmentMode) -> None:
    write_json(path, {**_settings(path), "acknowledgment": mode})


def save_threshold(path: Path, value: int) -> None:
    write_json(path, {**_settings(path), "low_battery_threshold": value})


def write_json(path: Path, payload: dict, *, durable: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False)
    temporary = Path(handle.name)
    try:
        with handle:
            json.dump(payload, handle)
            handle.write("\n")
            if durable:
                handle.flush()
                os.fsync(handle.fileno())
        temporary.replace(path)
        if durable:
            directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
    finally:
        temporary.unlink(missing_ok=True)
