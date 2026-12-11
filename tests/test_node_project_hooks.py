"""Tests for the ts-typecheck and js-tests hooks (npm project discovery and script runs)."""

import os
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
TS_TYPECHECK = REPO_ROOT / "hooks" / "ts-typecheck.sh"
JS_TESTS = REPO_ROOT / "hooks" / "js-tests.sh"


def _write_exe(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"#!/usr/bin/env bash\n{body}", encoding="utf-8")
    path.chmod(0o755)


def _mock_npm(bin_dir: Path, log_file: Path, exit_code: int = 0) -> None:
    # Logs cwd, args and whatever arrives on stdin (must be nothing: stdin is detached).
    _write_exe(
        bin_dir / "npm",
        f'stdin="$(cat)"\nprintf "%s|%s|%s\\n" "$PWD" "$*" "$stdin" >> "{log_file}"\n'
        f"exit {exit_code}\n",
    )


def _project(root: Path, package_json: str, with_node_modules: bool = True) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "package.json").write_text(package_json, encoding="utf-8")
    (root / "src").mkdir(exist_ok=True)
    (root / "src" / "a.ts").write_text("export const a = 1;\n", encoding="utf-8")
    (root / "src" / "b.ts").write_text("export const b = 2;\n", encoding="utf-8")
    if with_node_modules:
        (root / "node_modules").mkdir(exist_ok=True)
    return root


def _run(script: Path, files: list[str], cwd: Path, bin_dir: Path, **env: str):
    bin_dir.mkdir(parents=True, exist_ok=True)
    full_env = {"PATH": f"{bin_dir}:/usr/bin:/bin", "HOME": str(cwd)}
    full_env.update(env)
    return subprocess.run(
        ["bash", str(script), *files],
        cwd=cwd,
        input="should-not-be-read",
        capture_output=True,
        text=True,
        check=False,
        env=full_env,
    )


PKG = """{
  "name": "web",
  "scripts": {
    "typecheck": "astro check",
    "test": "vitest run"
  }
}
"""


@pytest.mark.parametrize("script", [TS_TYPECHECK, JS_TESTS])
def test_scripts_exist_and_are_executable(script):
    assert script.is_file()
    assert os.access(script, os.X_OK)


@pytest.mark.parametrize(
    ("script", "npm_script"), [(TS_TYPECHECK, "typecheck"), (JS_TESTS, "test")]
)
def test_runs_script_once_per_project_with_detached_stdin(tmp_path, script, npm_script):
    proj = _project(tmp_path / "apps" / "web", PKG)
    log = tmp_path / "npm.log"
    _mock_npm(tmp_path / "bin", log)

    result = _run(script, ["apps/web/src/a.ts", "apps/web/src/b.ts"], tmp_path, tmp_path / "bin")

    assert result.returncode == 0, result.stderr
    assert log.read_text(encoding="utf-8").splitlines() == [f"{proj}|run --silent {npm_script}|"]


@pytest.mark.parametrize("script", [TS_TYPECHECK, JS_TESTS])
def test_runs_each_project_separately(tmp_path, script):
    web = _project(tmp_path / "web", PKG)
    api = _project(tmp_path / "api", PKG)
    log = tmp_path / "npm.log"
    _mock_npm(tmp_path / "bin", log)

    result = _run(script, ["web/src/a.ts", "api/src/a.ts"], tmp_path, tmp_path / "bin")

    assert result.returncode == 0, result.stderr
    cwds = [line.split("|")[0] for line in log.read_text(encoding="utf-8").splitlines()]
    assert cwds == [str(web), str(api)]


@pytest.mark.parametrize("script", [TS_TYPECHECK, JS_TESTS])
def test_ignores_files_outside_npm_projects_and_vendored_paths(tmp_path, script):
    (tmp_path / "loose.ts").write_text("export {};\n", encoding="utf-8")
    _project(tmp_path / "web", PKG)
    vendored = tmp_path / "web" / "node_modules" / "dep" / "index.js"
    vendored.parent.mkdir(parents=True)
    (vendored.parent / "package.json").write_text(PKG, encoding="utf-8")
    vendored.write_text("module.exports = 1;\n", encoding="utf-8")
    log = tmp_path / "npm.log"
    _mock_npm(tmp_path / "bin", log)

    result = _run(script, ["loose.ts", "web/node_modules/dep/index.js"], tmp_path, tmp_path / "bin")

    assert result.returncode == 0, result.stderr
    assert not log.exists()


@pytest.mark.parametrize("script", [TS_TYPECHECK, JS_TESTS])
def test_propagates_script_failure(tmp_path, script):
    _project(tmp_path / "web", PKG)
    _mock_npm(tmp_path / "bin", tmp_path / "npm.log", exit_code=2)

    result = _run(script, ["web/src/a.ts"], tmp_path, tmp_path / "bin")

    assert result.returncode == 1


@pytest.mark.parametrize("script", [TS_TYPECHECK, JS_TESTS])
def test_missing_node_modules_fails_locally_with_hint(tmp_path, script):
    _project(tmp_path / "web", PKG, with_node_modules=False)
    log = tmp_path / "npm.log"
    _mock_npm(tmp_path / "bin", log)

    result = _run(script, ["web/src/a.ts"], tmp_path, tmp_path / "bin")

    assert result.returncode == 1
    assert "npm ci" in result.stderr
    assert not log.exists()


@pytest.mark.parametrize("script", [TS_TYPECHECK, JS_TESTS])
def test_missing_node_modules_skips_in_ci(tmp_path, script):
    _project(tmp_path / "web", PKG, with_node_modules=False)
    log = tmp_path / "npm.log"
    _mock_npm(tmp_path / "bin", log)

    result = _run(script, ["web/src/a.ts"], tmp_path, tmp_path / "bin", CI="true")

    assert result.returncode == 0, result.stderr
    assert "skipping" in result.stderr
    assert not log.exists()


def test_typecheck_falls_back_to_local_tsc(tmp_path):
    proj = _project(tmp_path / "web", '{"name": "web", "scripts": {"build": "vite build"}}\n')
    (proj / "tsconfig.json").write_text("{}\n", encoding="utf-8")
    log = tmp_path / "tsc.log"
    _write_exe(proj / "node_modules" / ".bin" / "tsc", f'echo "$PWD|$*" >> "{log}"\n')
    _mock_npm(tmp_path / "bin", tmp_path / "npm.log")

    result = _run(TS_TYPECHECK, ["web/src/a.ts"], tmp_path, tmp_path / "bin")

    assert result.returncode == 0, result.stderr
    assert log.read_text(encoding="utf-8").splitlines() == [f"{proj}|--noEmit"]
    assert not (tmp_path / "npm.log").exists()


def test_typecheck_tsconfig_without_local_tsc_fails(tmp_path):
    proj = _project(tmp_path / "web", '{"name": "web"}\n')
    (proj / "tsconfig.json").write_text("{}\n", encoding="utf-8")

    result = _run(TS_TYPECHECK, ["web/src/a.ts"], tmp_path, tmp_path / "bin")

    assert result.returncode == 1
    assert "npm install -D typescript" in result.stderr


def test_typecheck_noop_without_script_or_tsconfig(tmp_path):
    _project(tmp_path / "web", '{"name": "web"}\n')
    log = tmp_path / "npm.log"
    _mock_npm(tmp_path / "bin", log)

    result = _run(TS_TYPECHECK, ["web/src/a.ts"], tmp_path, tmp_path / "bin")

    assert result.returncode == 0, result.stderr
    assert not log.exists()


def test_js_tests_skips_npm_placeholder_script(tmp_path):
    _project(
        tmp_path / "web",
        '{"scripts": {"test": "echo \\"Error: no test specified\\" && exit 1"}}\n',
    )
    log = tmp_path / "npm.log"
    _mock_npm(tmp_path / "bin", log)

    result = _run(JS_TESTS, ["web/src/a.ts"], tmp_path, tmp_path / "bin")

    assert result.returncode == 0, result.stderr
    assert not log.exists()


def test_js_tests_reads_single_line_package_json_and_script_override(tmp_path):
    proj = _project(tmp_path / "web", '{"name":"web","scripts":{"test:unit":"vitest run"}}')
    log = tmp_path / "npm.log"
    _mock_npm(tmp_path / "bin", log)

    result = _run(
        JS_TESTS, ["web/src/a.ts"], tmp_path, tmp_path / "bin", JS_TESTS_SCRIPT="test:unit"
    )

    assert result.returncode == 0, result.stderr
    assert log.read_text(encoding="utf-8").splitlines() == [f"{proj}|run --silent test:unit|"]


def test_js_tests_does_not_match_dependency_named_like_script(tmp_path):
    _project(tmp_path / "web", '{"dependencies": {"test": "1.0.0"}, "scripts": {}}\n')
    log = tmp_path / "npm.log"
    _mock_npm(tmp_path / "bin", log)

    result = _run(JS_TESTS, ["web/src/a.ts"], tmp_path, tmp_path / "bin")

    assert result.returncode == 0, result.stderr
    assert not log.exists()
