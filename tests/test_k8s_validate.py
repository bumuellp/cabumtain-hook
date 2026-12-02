"""Unit tests for Kubernetes manifest validation hook (k8s-validate.sh)."""

import os
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
HOOK_SCRIPT = REPO_ROOT / "hooks" / "k8s-validate.sh"


def _write_exec(path: Path, body: str) -> None:
    path.write_text("#!/usr/bin/env bash\n" + body)
    path.chmod(0o755)


def test_hook_script_exists_and_executable():
    assert HOOK_SCRIPT.is_file()
    assert os.access(HOOK_SCRIPT, os.X_OK)


def test_skips_when_no_k8s_files_passed(tmp_path):
    res = subprocess.run(
        [str(HOOK_SCRIPT), "README.md"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0


def test_enables_helm_when_helm_charts_present(tmp_path):
    overlay = tmp_path / "k8s" / "overlays" / "production"
    overlay.mkdir(parents=True)
    app_kust = tmp_path / "k8s" / "apps" / "web" / "kustomization.yaml"
    app_kust.parent.mkdir(parents=True)
    app_kust.write_text("helmCharts:\n  - name: bum-app\n")

    mock_bin = tmp_path / "bin"
    mock_bin.mkdir()
    log = tmp_path / "calls.log"
    _write_exec(mock_bin / "kustomize", f'echo "kustomize $*" >> "{log}"\n')
    _write_exec(mock_bin / "helm", "exit 0\n")
    _write_exec(mock_bin / "kubeconform", "exit 0\n")
    _write_exec(mock_bin / "kube-score", "exit 0\n")

    res = subprocess.run(
        [str(HOOK_SCRIPT), "k8s/apps/web/kustomization.yaml"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
        env={
            "PATH": f"{mock_bin}:{os.environ.get('PATH', '')}",
            "HOME": str(tmp_path),
        },
    )
    assert res.returncode == 0, res.stderr
    assert log.read_text().splitlines() == [
        "kustomize build k8s/overlays/production --enable-helm",
        "kustomize build k8s/overlays/production --enable-helm",
    ]


def test_omits_enable_helm_when_no_helm_charts(tmp_path):
    overlay = tmp_path / "k8s" / "overlays" / "production"
    overlay.mkdir(parents=True)
    (overlay / "kustomization.yaml").write_text("resources: []\n")

    mock_bin = tmp_path / "bin"
    mock_bin.mkdir()
    log = tmp_path / "calls.log"
    _write_exec(mock_bin / "kustomize", f'echo "kustomize $*" >> "{log}"\n')
    _write_exec(mock_bin / "kubeconform", "exit 0\n")
    _write_exec(mock_bin / "kube-score", "exit 0\n")

    res = subprocess.run(
        [str(HOOK_SCRIPT), "k8s/overlays/production/kustomization.yaml"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
        env={
            "PATH": f"{mock_bin}:{os.environ.get('PATH', '')}",
            "HOME": str(tmp_path),
        },
    )
    assert res.returncode == 0, res.stderr
    assert log.read_text().splitlines() == [
        "kustomize build k8s/overlays/production",
        "kustomize build k8s/overlays/production",
    ]
