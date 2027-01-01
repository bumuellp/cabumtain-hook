"""Unit tests for the systemd hook (systemd-lint.sh)."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

HOOK_SCRIPT = Path(__file__).resolve().parent.parent / "hooks" / "systemd-lint.sh"
SERVICE = "[Unit]\nDescription=x\n\n[Service]\nExecStart=/opt/not-installed-here/run\n"
TIMER = "[Unit]\nDescription=x\n\n[Timer]\nOnBootSec=5\n"

# In CI, a missing systemd has to be noticed.
needs_systemd = pytest.mark.skipif(
    shutil.which("systemd-analyze") is None and os.environ.get("CI") != "true",
    reason="systemd is not installed",
)


@pytest.fixture
def lint(tmp_path):
    def run(files, *args, **env):
        for name, content in files.items():
            (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
            (tmp_path / name).write_text(content)
        return subprocess.run(
            [str(HOOK_SCRIPT), *args, *files],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            check=False,
            env={**os.environ, **env},
        )

    return run


@needs_systemd
def test_accepts_programs_and_units_that_are_not_installed(lint):
    needs_others = SERVICE.replace("x\n", "x\nRequires=missing.service\n", 1)
    res = lint({"a.service": needs_others, "b@.service": SERVICE, "sub/c.timer": TIMER})
    assert res.returncode == 0, res.stderr
    assert res.stderr == ""


@needs_systemd
@pytest.mark.parametrize(
    ("unit", "expected"),
    [
        (SERVICE + "ProtectClok=yes\n", "ProtectClok"),
        (SERVICE + "Restart=sometimes\n", "sometimes"),
        (SERVICE + "ExecStart=/bin/true\n", "more than one ExecStart"),
        (SERVICE.replace("/opt", "opt"), "absolute path"),
    ],
)
def test_finds_mistakes(lint, unit, expected):
    res = lint({"good.service": SERVICE, "bad.service": unit})
    assert res.returncode == 1
    assert expected in res.stderr
    assert "good.service" not in res.stderr
    assert "is not executable" not in res.stderr


@needs_systemd
@pytest.mark.parametrize("name", ["b/a.service", "-.slice", "-a/b.service"])
def test_checks_every_file(lint, name):
    res = lint({"a/a.service": SERVICE, name: "[Unit]\nDescripton=x\n" + SERVICE})
    assert res.returncode == 1
    assert "Descripton" in res.stderr


@needs_systemd
def test_finds_misspelled_sections(lint):
    res = lint({"a.service": "[service]\nExecStart=/bin/true\n"})
    assert res.returncode == 1


def test_refuses_unknown_options(lint):
    res = lint({"a.service": SERVICE}, "--threshold", "20")
    assert res.returncode == 1
    assert "--threshold=NUMBER" in res.stderr


@needs_systemd
def test_finds_programs_that_cannot_be_started(lint, tmp_path):
    (tmp_path / "run").write_text("")
    res = lint({"a.service": f"[Service]\nExecStart={tmp_path}/run\n"})
    assert res.returncode == 1
    assert "Permission denied" in res.stderr


@needs_systemd
def test_ignores_other_files(lint):
    files = {
        "org.example.service": "[D-BUS Service]\nName=org.example\nExec=/usr/bin/x\n",
        "http.service": "<service-group><name>x</name></service-group>\n",
        "a.service.j2": "{{ broken }}\n",
    }
    res = lint(files, "--threshold=1")
    assert res.returncode == 0, res.stderr


@needs_systemd
def test_only_rates_services_with_a_threshold(lint):
    files = {"weak.service": SERVICE, "a.timer": TIMER}
    assert lint(files).returncode == 0
    res = lint(files, "--threshold=20")
    assert res.returncode == 1
    assert "'weak.service' is less protected than --threshold=20 allows" in res.stderr
    assert "Overall exposure level" in res.stderr
    assert lint(files, "--threshold=100").returncode == 0


@pytest.mark.parametrize(
    ("system", "ci", "code"),
    [("Linux", "false", 1), ("Darwin", "false", 0), ("Darwin", "true", 1)],
)
def test_is_only_skipped_where_systemd_cannot_exist(lint, tmp_path, system, ci, code):
    mock_bin = tmp_path / "bin"
    mock_bin.mkdir()
    for name in ("bash", "env", "dirname", "grep", "git"):
        (mock_bin / name).symlink_to(shutil.which(name))
    (mock_bin / "uname").write_text(f"#!/bin/sh\necho {system}\n")
    (mock_bin / "uname").chmod(0o755)
    res = lint({"a.service": SERVICE}, PATH=str(mock_bin), HOME=str(tmp_path), CI=ci)
    assert res.returncode == code
    assert "systemd" in res.stderr
