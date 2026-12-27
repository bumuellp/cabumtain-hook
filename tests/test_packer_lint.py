"""Unit tests for the Packer hook (packer-lint.sh)."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

HOOK_SCRIPT = Path(__file__).resolve().parent.parent / "hooks" / "packer-lint.sh"
VARIABLE = 'variable "a" {\n  type = string\n}\n'

# In CI the hook installs Packer itself.
needs_packer = pytest.mark.skipif(
    shutil.which("packer") is None and os.environ.get("CI") != "true",
    reason="packer is not installed",
)


def _run(cwd, *files, **env):
    return subprocess.run(
        [str(HOOK_SCRIPT), *files],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, **env},
    )


@pytest.fixture
def packer_calls(tmp_path):
    """Replace Packer with a script that records its arguments, and return a runner."""
    mock_bin = tmp_path / "bin"
    mock_bin.mkdir()
    log = tmp_path / "calls.log"
    packer = mock_bin / "packer"
    packer.write_text(f'#!/bin/sh\necho "$@" >>"{log}"\n')
    packer.chmod(0o755)

    def run(*files):
        for name in files:
            (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
            (tmp_path / name).write_text("")
        res = _run(tmp_path, *files, PATH=f"{mock_bin}:{os.environ['PATH']}")
        assert res.returncode == 0, res.stderr
        return log.read_text().splitlines() if log.exists() else []

    return run


def test_checks_each_folder_once(packer_calls):
    assert packer_calls("one/a.pkr.hcl", "one/b.pkr.hcl", "two/c.pkr.hcl") == [
        "fmt one/a.pkr.hcl one/b.pkr.hcl two/c.pkr.hcl",
        "validate -syntax-only one",
        "validate -syntax-only two",
    ]


def test_only_formats_variable_files(packer_calls):
    assert packer_calls("dev.pkrvars.hcl") == ["fmt dev.pkrvars.hcl"]


def test_only_validates_json_templates(packer_calls):
    assert packer_calls("a.pkr.json") == ["validate -syntax-only ."]


def test_ignores_other_files(packer_calls):
    assert packer_calls("main.tf", "config.hcl", "data.json") == []


@needs_packer
def test_formats_templates(tmp_path):
    template = tmp_path / "a.pkr.hcl"
    template.write_text('variable   "a"   {\n  type = string\n}\n')
    res = _run(tmp_path, "a.pkr.hcl")
    assert res.returncode == 0, res.stderr
    assert template.read_text() == VARIABLE


@needs_packer
def test_accepts_plugins_that_are_not_installed(tmp_path):
    (tmp_path / "a.pkr.hcl").write_text(
        'source "hcloud" "a" {\n  image = var.a\n}\n\nbuild {\n  sources = ["source.hcloud.a"]\n}\n'
    )
    (tmp_path / "b.pkr.hcl").write_text(VARIABLE)
    res = _run(tmp_path, "a.pkr.hcl", "b.pkr.hcl")
    assert res.returncode == 0, res.stderr


@needs_packer
def test_reports_every_invalid_folder(tmp_path):
    for name in ("one", "two"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "a.pkr.hcl").write_text("biuld {\n}\n")
    res = _run(tmp_path, "one/a.pkr.hcl", "two/a.pkr.hcl")
    assert res.returncode == 1
    assert "'one' are invalid" in res.stderr
    assert "'two' are invalid" in res.stderr
    assert "Unsupported block type" in res.stderr


@needs_packer
def test_finds_conflicts_with_unchanged_files(tmp_path):
    (tmp_path / "a.pkr.hcl").write_text(VARIABLE)
    (tmp_path / "b.pkr.hcl").write_text(VARIABLE)
    res = _run(tmp_path, "a.pkr.hcl")
    assert res.returncode == 1
    assert "Duplicate variable" in res.stderr
