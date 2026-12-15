# SPDX-License-Identifier: GPL-3.0-or-later
import json
from subprocess import CompletedProcess

import pytest

import karbaal_guardian
from karbaal_guardian import build_info, cli


def test_package_imports():
    assert karbaal_guardian.__doc__


def test_version_exits_before_monitoring(monkeypatch, capsys):
    build = build_info.BuildInfo("2.0", "14.fc45", "a" * 40)
    monkeypatch.setattr(cli, "running_build", lambda: build)
    monkeypatch.setattr(cli, "Fedora", lambda: pytest.fail("Battery monitoring started"))
    with pytest.raises(SystemExit) as exit_info:
        cli.main(["--version"])
    assert exit_info.value.code == 0
    assert capsys.readouterr().out == f"Guardian 2.0-14.fc45 ({'a' * 40})\n"


def test_running_build_survives_an_installed_upgrade(monkeypatch, tmp_path):
    package = tmp_path / "karbaal_guardian"
    package.mkdir()
    metadata = package / build_info.BUILD_FILE
    monkeypatch.setattr(build_info, "__file__", str(package / "build_info.py"))

    def install(release, commit):
        metadata.write_text(
            json.dumps({"version": "2.0", "rpm_release": release, "commit": commit})
        )
        monkeypatch.setattr(
            build_info,
            "run",
            lambda *args, **kwargs: CompletedProcess(
                args, 0, stdout=f"2.0\n{release}\n{metadata}\n"
            ),
        )

    build_info.running_build.cache_clear()
    try:
        install("13.fc45", "a" * 40)
        running = build_info.running_build()
        install("14.fc45", "b" * 40)
        assert build_info.running_build() == running
        diagnostics = build_info.version_diagnostics(running)
        assert f"Running Guardian: 2.0-13.fc45 ({'a' * 40})" in diagnostics
        assert f"Installed Guardian RPM: 2.0-14.fc45 ({'b' * 40})" in diagnostics
    finally:
        build_info.running_build.cache_clear()
