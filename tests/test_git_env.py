"""Hooks must not leak the commit's git environment into the tools they run.

In a linked worktree, git exports GIT_DIR and GIT_INDEX_FILE to hooks. A tool or test
that then creates or clones a repository writes into the index of the real commit.
"""

import os
import subprocess
from pathlib import Path

import pytest

HOOKS = Path(__file__).resolve().parent.parent / "hooks"
LEAK = """#!/usr/bin/env bash
touch "$STUB_RAN"
cd "$(mktemp -d)" && git init -q . && echo x >leaked.txt && git add leaked.txt
"""


@pytest.mark.parametrize(
    ("hook", "tool"),
    [
        ("trivy.sh --mode=config", "trivy"),
        ("shell-tests.sh", "bats"),
        ("python-tests.sh", "pytest"),
        ("js-tests.sh", "npm"),
        ("ansible-lint.sh", "ansible-galaxy"),
    ],
)
def test_commit_in_worktree_contains_only_staged_files(tmp_path, hook, tool):
    stub = tmp_path / "bin" / tool
    stub.parent.mkdir()
    stub.write_text(LEAK)
    stub.chmod(0o755)
    if tool == "ansible-galaxy":
        for name in ("ansible-lint", "ansible-playbook"):
            (stub.parent / name).symlink_to(stub)
    git_hook = tmp_path / "git-hooks" / "pre-commit"
    git_hook.parent.mkdir()
    git_hook.write_text(f"#!/bin/sh\nexec {HOOKS}/{hook}\n")
    git_hook.chmod(0o755)

    # Start clean, because this test itself may run inside a commit hook
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env |= {
        "PATH": f"{stub.parent}:{env['PATH']}",
        "TMPDIR": str(tmp_path),
        "STUB_RAN": str(tmp_path / "stub-ran"),
        "GIT_CONFIG_GLOBAL": os.devnull,
    }
    if tool == "ansible-galaxy":
        env["CABUMTAIN_AUTO_INSTALL"] = "true"

    def git(*args, cwd):
        identity = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
        return subprocess.run(
            ["git", *identity, *args], cwd=cwd, env=env, check=True, capture_output=True, text=True
        ).stdout

    main, worktree = tmp_path / "main", tmp_path / "worktree"
    git("init", "-q", str(main), cwd=tmp_path)
    git("commit", "-q", "--allow-empty", "-m", "init", cwd=main)
    git("worktree", "add", "-q", str(worktree), cwd=main)
    git("config", "core.hooksPath", str(git_hook.parent), cwd=main)

    (worktree / "tests").mkdir()
    (worktree / "node_modules").mkdir()
    (worktree / "ansible").mkdir()
    (worktree / "ansible" / "requirements.yml").write_text("---\n")
    (worktree / "tests" / "a.bats").write_text('@test "a" { true; }\n')
    (worktree / "package.json").write_text('{"scripts": {"test": "stub"}}\n')
    git("add", "tests", "package.json", cwd=worktree)
    git("commit", "-q", "-m", "change", cwd=worktree)

    assert (tmp_path / "stub-ran").exists(), f"{hook} did not run {tool}"
    committed = git("ls-tree", "-r", "--name-only", "HEAD", cwd=worktree).split()
    assert committed == ["package.json", "tests/a.bats"]
