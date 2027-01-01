# cabumtain-hook

Modular, production-grade Git and `pre-commit` hooks for linting, secrets scanning, security audits, formatting, commit message standardization, tag immutability protection, and local integration testing with `act`.

---

## 📦 Available Hooks Catalog

| Hook ID | Stage | Description | Required Tools |
| :--- | :--- | :--- | :--- |
| **`commit-msg`** | `commit-msg` | Validates Conventional Commit header (`feat`, `fix`, `docs`, etc. max 72 chars), with `!` for breaking changes like `feat!:`. | POSIX shell |
| **`secret-scan`** | `commit` | TruffleHog credential & secrets scanner (offline local / verified CI). | `trufflehog` |
| **`shell-lint`** | `commit` | Autoformats with `shfmt` and lints with `shellcheck`. | `shfmt`, `shellcheck` |
| **`shell-tests`** | `commit` | Runs Bats (`.bats`) shell unit tests if `tests/` or `test/` contains `.bats` files. | `bats` (auto-bootstrapped) |
| **`yaml-xml-lint`** | `commit` | Lints YAML with `yamllint` (ignores SOPS `.enc.yml`) and parses XML. | `yamllint`, `python3` |
| **`python-tests`** | `commit` | Runs Python unit tests (`pytest` via `uv` or `.venv`) if `tests/` exists. | `uv` / `pytest` / `python3` |
| **`ansible-lint`** | `commit` | Validates Ansible playbook syntax and runs `ansible-lint`. In CI, it first installs the collections and roles from `requirements.yml`. | `ansible-lint`, `ansible-playbook` |
| **`k8s-validate`** | `commit` | Kubernetes manifest validation using Kustomize, Kubeconform, and Kube-score. | `kustomize`, `kubeconform`, `kube-score` |
| **`trivy-config`** | `commit` | Scans Dockerfiles, Kubernetes manifests, and IaC for security misconfigurations. | `trivy` |
| **`trivy-fs`** | `commit` | Scans filesystem dependencies, lockfiles, and code for CVEs, secrets, and licenses. | `trivy` |
| **`trivy-security`** | `commit` | Legacy alias for `trivy-config`. | `trivy` |
| **`tag-immutability-guard`** | `pre-push` | Prevents mutating or deleting existing remote SemVer release tags (`v*.*.*`). | `git`, bash |
| **`act-integration-test`** | `pre-push`, `manual` | Runs local GitHub Actions workflow integration tests with `act` before push. | `act` (or `gh act`), Docker |
| **`tofu-fmt`** | `commit` | Formats OpenTofu & Terraform files using `tofu fmt` (or `terraform fmt`). | `tofu` / `terraform` |
| **`packer-lint`** | `commit` | Formats Packer files with `packer fmt` and checks the syntax of each changed template folder with `packer validate -syntax-only`. | `packer` |
| **`systemd-lint`** | `commit` | Finds mistakes in systemd units with `systemd-analyze verify`, and with `--threshold` also services with too little protection. | `systemd-analyze` (systemd 250 or newer) |
| **`js-lint`** | `commit` | Lints JavaScript & TypeScript files and the script blocks of Svelte, Astro & Vue components using Oxlint (auto-enables `--type-aware` if `oxlint-tsgolint` is installed). | `oxlint` |
| **`ts-typecheck`** | `commit` | Runs the npm `typecheck` script (e.g. `astro check`, `tsc --noEmit`) or falls back to local `tsc --noEmit` for each npm project with changed files. Override the script name with `TS_TYPECHECK_SCRIPT`. | `npm`, project `node_modules` |
| **`js-tests`** | `commit` | Runs the npm `test` script (e.g. `vitest run`) for each npm project with changed files; stdin is detached so watch-mode runners exit. Override with `JS_TESTS_SCRIPT`. | `npm`, project `node_modules` |
| **`aislop`** | `commit` | Scans staged changes for AI-generated slop and placeholders (`aislop scan --staged`). | `aislop` (or `npx`) |
| **`pre-commit-all`** | `commit` | Sequential runner executing all modular checks. | POSIX shell |


---

## 🚀 Integration in Your Repositories

### Recommended `.pre-commit-config.yaml` Setup

```yaml
---
repos:
  # Standard auto-fixers
  - repo: https://github.com/pre-commit/pre-commit-hooks
    rev: v5.0.0
    hooks:
      - id: trailing-whitespace
      - id: end-of-file-fixer
      - id: check-yaml
      - id: mixed-line-ending
        args: [--fix=lf]

  # Cabumtain shared hooks (pin to immutable release tag)
  - repo: https://github.com/bumuellp/cabumtain-hook
    rev: v1.4.0
    hooks:
      - id: commit-msg
      - id: secret-scan
      - id: shell-lint
      - id: yaml-xml-lint
      - id: python-tests
      - id: trivy-config
      - id: trivy-fs
      # Pre-Push Guards:
      - id: tag-immutability-guard
      - id: act-integration-test
        # Optional custom workflow or job arguments:
        # args: [-W, .github/workflows/integration-tests.yml]
```

### Node.js Projects (`js-lint`, `ts-typecheck`, `js-tests`)

`ts-typecheck` and `js-tests` find the npm project (nearest `package.json`) of each changed file and run its scripts there, so monorepos with several projects work. They need installed dependencies: locally a missing `node_modules` fails with an `npm ci` hint; in CI (`CI=true`) it is skipped, because the shared `pre-commit` action does not install npm dependencies. Run these checks in CI with the reusable `node-ci.yml` workflow from [`lights-camera-bum-action`](https://github.com/bumuellp/lights-camera-bum-action).

```yaml
      - id: js-lint
      - id: ts-typecheck   # npm run typecheck, e.g. "astro check" or "tsc --noEmit"
      - id: js-tests       # npm run test, e.g. "vitest run"
```

`js-lint` also lints the script blocks of `.svelte`, `.astro` and `.vue` components (since v1.10.1). Oxlint applies its type-aware rules (`--type-aware`) to plain JS/TS files only (`.js`, `.ts`, `.tsx`, `.mts`, …); component scripts get the other rules. To keep linting plain JS/TS files only, override the pattern:

```yaml
      - id: js-lint
        files: \.(js|jsx|mjs|cjs|ts|tsx|mts|cts)$
```

### Ansible Projects (`ansible-lint`)

List the collections and roles that your playbooks need in Ansible's standard [`requirements.yml`](https://docs.ansible.com/ansible/latest/collections_guide/collections_installing.html#install-multiple-collections-with-a-requirements-file). Any source that `ansible-galaxy` supports works, for example Ansible Galaxy or a git repository:

```yaml
---
collections:
  - name: community.general
    version: ">=10.0.0"
  - name: https://github.com/example/my-collection.git
    type: git
    version: v1.2.0
roles:
  - name: geerlingguy.docker
```

The hook looks for `requirements.yml` in the repository root and in `ansible/`, and in the subfolders `collections/` and `roles/` of both. In CI (`CI=true`) or with `CABUMTAIN_AUTO_INSTALL=true`, it installs them before the checks. Otherwise it changes nothing on your machine and only prints the install command when a syntax check fails.

### Packer Projects (`packer-lint`)

`packer-lint` needs no plugins, credentials or variable values, so it runs before each commit. It finds broken syntax, unknown blocks and duplicate definitions, but no misspelled variables or wrong plugin settings. For those, run the full check in CI:

```bash
packer init . && packer validate .
```

### Systemd Units (`systemd-lint`)

systemd ignores unknown settings and wrong values, so a typo can switch off a protection without an error. `systemd-lint` finds that. It doesn't complain about programs that are not installed on your computer.

With `--threshold`, it also rates services with `systemd-analyze security --offline=true` and fails if one is less protected than allowed. The number is the exposure times ten, so `20` allows up to 2.0 of 10. Services differ a lot, so use the hook twice and choose the services with `files`:

```yaml
      - id: systemd-lint
      - id: systemd-lint
        name: Protection of my-app
        args: [--threshold=20]
        files: ^deploy/my-app\.service$
```

- **Templates** such as `.service.j2` or `.timer.tftpl` and units inside other files are not checked, because they are only complete once they are filled in. Run `systemd-analyze verify` on the result, for example in the test that creates them.
- **Without systemd,** for example on macOS, the hook only prints a warning. In CI it fails.

### Missing Tools

In CI (`CI=true`) or with `CABUMTAIN_AUTO_INSTALL=true`, the hooks install missing tools with [mise](https://mise.jdx.dev), in the versions from this repository's [`mise.toml`](mise.toml). Otherwise `ansible-lint`, `packer-lint`, `shell-lint` and `tofu-fmt` fail when a tool is missing and print the install command. A skipped check would look like a passed one, because `pre-commit` hides the output of hooks that pass.

### Installation

Enable `pre-commit`, `commit-msg`, and `pre-push` stages in your local repository clone:
```bash
pre-commit install --hook-type pre-commit --hook-type commit-msg --hook-type pre-push
```

---

## 🧪 Testing

This repository includes a `pytest` suite (`uv run pytest tests -q`), verifying:
- Git ref push parsing and SemVer tag immutability logic.
- Conventional Commit message formats, ignored prefixes, and length restrictions.
- `act` invocation, Docker daemon detection, workflow discovery, and CI recursion prevention.
- Hook manifest validity and script executable permissions.

Run tests locally:
```bash
uv run pytest tests/
```
