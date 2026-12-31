"""Unit tests for shell-lint.sh script detection."""

import os
import shutil
import subprocess
from pathlib import Path

HOOK_SCRIPT = Path(__file__).resolve().parent.parent / "hooks" / "shell-lint.sh"
BASICS = ["bash", "env", "dirname", "basename", "head", "grep", "git"]


def _make_mock_bin(tmp_path):
    mock_bin = tmp_path / "bin"
    mock_bin.mkdir()
    for name in BASICS:
        path = shutil.which(name)
        assert path is not None, f"{name} must be available"
        os.symlink(path, mock_bin / name)
    return mock_bin


def test_shell_lint_detects_extensionless_shebang_script(tmp_path):
    script = tmp_path / "my-tool"
    script.write_text("#!/usr/bin/env bash\necho hello\n")

    mock_bin = _make_mock_bin(tmp_path)
    shfmt_log = tmp_path / "shfmt.log"
    shellcheck_log = tmp_path / "shellcheck.log"

    mock_shfmt = mock_bin / "shfmt"
    mock_shfmt.write_text(f'#!/bin/sh\nprintf "%s\\n" "$@" >> "{shfmt_log}"\n')
    mock_shfmt.chmod(0o755)

    mock_shellcheck = mock_bin / "shellcheck"
    mock_shellcheck.write_text(f'#!/bin/sh\nprintf "%s\\n" "$@" >> "{shellcheck_log}"\n')
    mock_shellcheck.chmod(0o755)

    res = subprocess.run(
        [str(HOOK_SCRIPT), str(script)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
        env={"PATH": str(mock_bin), "HOME": str(tmp_path)},
    )
    assert res.returncode == 0
    assert str(script) in shfmt_log.read_text()
    assert str(script) in shellcheck_log.read_text()


def test_shell_lint_skips_non_shell_extensionless_file(tmp_path):
    notes = tmp_path / "notes"
    notes.write_text("just plain text\n")

    mock_bin = _make_mock_bin(tmp_path)
    for name in ["shfmt", "shellcheck"]:
        tool = mock_bin / name
        tool.write_text('#!/bin/sh\necho "should not run" >&2\nexit 1\n')
        tool.chmod(0o755)

    res = subprocess.run(
        [str(HOOK_SCRIPT), str(notes)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
        env={"PATH": str(mock_bin), "HOME": str(tmp_path)},
    )
    assert res.returncode == 0
