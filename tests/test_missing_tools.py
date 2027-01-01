"""A hook must fail when its tool is missing, because a skipped check looks like a passed one."""

import shutil
import subprocess
from pathlib import Path

import pytest

HOOKS = Path(__file__).resolve().parent.parent / "hooks"
BASICS = ["bash", "env", "dirname", "basename", "head", "grep", "awk", "git"]


@pytest.mark.parametrize(
    ("command", "available", "missing"),
    [
        (["shell-lint.sh", "a.sh"], ["shellcheck"], "shfmt"),
        (["shell-lint.sh", "a.sh"], ["shfmt"], "shellcheck"),
        (["tofu-fmt.sh", "main.tf"], [], "tofu"),
        (["packer-lint.sh", "image.pkr.hcl"], [], "packer"),
        (["ansible-lint.sh"], ["ansible-lint"], "ansible-playbook"),
        (["ansible-lint.sh"], ["ansible-playbook"], "ansible-lint"),
    ],
)
def test_fails_when_a_tool_is_missing(tmp_path, command, available, missing):
    (tmp_path / "ansible").mkdir()
    (tmp_path / "ansible" / "site.yml").write_text("---\n")
    (tmp_path / "a.sh").write_text("#!/bin/sh\n")
    (tmp_path / "main.tf").write_text("")
    (tmp_path / "image.pkr.hcl").write_text("")
    res = _run(tmp_path, command, available)
    assert res.returncode == 1
    assert f"ERROR: {missing}" in res.stderr
    assert "Install via: mise use -g" in res.stderr


def test_fails_in_a_collection_without_ansible_lint(tmp_path):
    (tmp_path / "galaxy.yml").write_text("---\n")
    res = _run(tmp_path, ["ansible-lint.sh"], [])
    assert res.returncode == 1
    assert "ERROR: ansible-lint" in res.stderr


@pytest.mark.parametrize(
    "hook", ["shell-lint.sh", "tofu-fmt.sh", "packer-lint.sh", "ansible-lint.sh", "systemd-lint.sh"]
)
def test_needs_no_tools_when_there_is_nothing_to_check(tmp_path, hook):
    assert _run(tmp_path, [hook], []).returncode == 0


def _run(tmp_path, command, available):
    """Run a hook with a PATH that contains only basic commands and the available tools."""
    mock_bin = tmp_path / "bin"
    mock_bin.mkdir()
    for name in BASICS:
        (mock_bin / name).symlink_to(shutil.which(name))
    for name in available:
        (mock_bin / name).symlink_to(shutil.which("true"))
    return subprocess.run(
        [str(HOOKS / command[0]), *command[1:]],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
        env={"PATH": str(mock_bin), "HOME": str(tmp_path)},
    )
