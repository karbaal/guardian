# SPDX-License-Identifier: GPL-3.0-or-later
"""Build identity for the running process and the RPM currently on disk."""

import json
import re
import tomllib
from dataclasses import dataclass
from functools import cache
from gettext import gettext as _
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from platform import freedesktop_os_release
from subprocess import SubprocessError, run

DISTRIBUTION = "karbaal-guardian"
BUILD_FILE = "_rpm_build.json"


@dataclass(frozen=True)
class BuildInfo:
    version: str
    rpm_release: str = ""
    commit: str = ""

    def summary(self) -> str:
        result = self.version or _("unknown version")
        if self.rpm_release:
            result += f"-{self.rpm_release}"
        if self.commit:
            result += f" ({self.commit})"
        return result


def _rpm_build(path: Path) -> BuildInfo | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        build = BuildInfo(data["version"], data["rpm_release"], data["commit"])
        if all(isinstance(value, str) and value for value in vars(build).values()) and re.fullmatch(
            r"[a-f0-9]{40}|[a-f0-9]{64}", build.commit
        ):
            return build
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return None


@cache
def running_build() -> BuildInfo:
    module = Path(__file__).resolve()
    if build := _rpm_build(module.with_name(BUILD_FILE)):
        return build
    if module.parent.parent.name == "src":
        try:
            with (module.parents[2] / "pyproject.toml").open("rb") as stream:
                project = tomllib.load(stream)["project"]
            if project["name"] == DISTRIBUTION:
                return BuildInfo(project["version"])
        except (OSError, ValueError, KeyError):
            pass
    try:
        return BuildInfo(version(DISTRIBUTION))
    except PackageNotFoundError:
        return BuildInfo("")


def installed_rpm() -> BuildInfo | None:
    try:
        result = run(
            [
                "/usr/bin/rpm",
                "-q",
                "--qf",
                "%{VERSION}\\n%{RELEASE}\\n[%{FILENAMES}\\n]",
                DISTRIBUTION,
            ],
            capture_output=True,
            text=True,
            check=True,
            timeout=2,
        )
        product, release, *files = result.stdout.splitlines()
    except (OSError, SubprocessError, ValueError):
        return None
    for filename in files:
        if filename.endswith(f"/karbaal_guardian/{BUILD_FILE}"):
            build = _rpm_build(Path(filename))
            if build and (build.version, build.rpm_release) == (product, release):
                return build
    return BuildInfo(product, release)


def operating_system() -> str:
    try:
        release = freedesktop_os_release()
        return release.get("PRETTY_NAME") or release.get("NAME", _("Unavailable"))
    except OSError:
        return _("Unavailable")


def version_diagnostics(running: BuildInfo) -> str:
    installed = installed_rpm()
    return "\n".join(
        (
            _("Running Guardian: %s") % running.summary(),
            _("Installed Guardian RPM: %s")
            % (installed.summary() if installed else _("Unavailable")),
            _("Operating system: %s") % operating_system(),
        )
    )
