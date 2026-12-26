"""Unit tests for the Ansible syntax and lint hook (ansible-lint.sh)."""

import os
import subprocess
from pathlib import Path

import pytest

HOOK_SCRIPT = Path(__file__).resolve().parent.parent / "hooks" / "ansible-lint.sh"
LOCATIONS = [
    "requirements.yml",
    "collections/requirements.yml",
    "roles/requirements.yml",
    "ansible/requirements.yml",
    "ansible/requirements.yaml",
    "ansible/collections/requirements.yml",
    "ansible/roles/requirements.yml",
]


def _run(tmp_path, *requirements, playbook_exit=0, galaxy_exit=0, **env):
    """Run the hook with fake Ansible tools; returns the result and the tool calls."""
    for name in ("ansible/site.yml", *requirements):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("---\n")

    log = tmp_path / "calls.log"
    log.touch()
    mock_bin = tmp_path / "bin"
    mock_bin.mkdir()
    exits = {"ansible-galaxy": galaxy_exit, "ansible-playbook": playbook_exit, "ansible-lint": 0}
    for tool, code in exits.items():
        (mock_bin / tool).write_text(
            f'#!/usr/bin/env bash\necho "{tool} $*" >> "{log}"\nexit {code}\n'
        )
        (mock_bin / tool).chmod(0o755)

    res = subprocess.run(
        [str(HOOK_SCRIPT)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
        env={"PATH": f"{mock_bin}:{os.environ['PATH']}", "HOME": str(tmp_path), **env},
    )
    return res, log.read_text().splitlines()


@pytest.mark.parametrize("variable", ["CI", "CABUMTAIN_AUTO_INSTALL"])
@pytest.mark.parametrize("location", LOCATIONS)
def test_installs_requirements_before_the_checks(tmp_path, location, variable):
    res, calls = _run(tmp_path, location, **{variable: "true"})
    assert res.returncode == 0, res.stderr
    assert calls == [
        f"ansible-galaxy install -r {location}",
        "ansible-playbook ansible/site.yml --syntax-check",
        "ansible-lint ansible/",
    ]


def test_works_without_requirements(tmp_path):
    res, calls = _run(tmp_path, CI="true")
    assert res.returncode == 0, res.stderr
    assert not any(call.startswith("ansible-galaxy") for call in calls)


def test_stops_when_the_installation_fails(tmp_path):
    res, calls = _run(tmp_path, "ansible/requirements.yml", galaxy_exit=1, CI="true")
    assert res.returncode != 0
    assert calls == ["ansible-galaxy install -r ansible/requirements.yml"]


def test_does_not_install_locally(tmp_path):
    res, calls = _run(tmp_path, "ansible/requirements.yml")
    assert res.returncode == 0, res.stderr
    assert not any(call.startswith("ansible-galaxy") for call in calls)
    assert "ansible-galaxy" not in res.stderr


def test_prints_the_install_command_when_a_local_check_fails(tmp_path):
    res, _ = _run(tmp_path, "ansible/requirements.yml", playbook_exit=1)
    assert res.returncode == 1
    assert "ansible-galaxy install -r ansible/requirements.yml" in res.stderr
