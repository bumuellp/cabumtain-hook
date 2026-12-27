#!/usr/bin/env bash
# ==============================================================================
# Shared utility functions for cabumtain-hook scripts
# ==============================================================================

log_info() {
    echo "INFO: $*"
}

log_warn() {
    echo "WARN: $*" >&2
}

log_error() {
    echo "ERROR: $*" >&2
}

# Hooks install missing tools and dependencies only in CI, or locally when asked to.
auto_install_enabled() {
    [ "${CI:-false}" = "true" ] || [ "${CABUMTAIN_AUTO_INSTALL:-false}" = "true" ]
}

_mise_spec_for_tool() {
    local name="$1"
    local repo_root
    repo_root="$(cd "${BASH_SOURCE[0]%/*}/.." && pwd)"
    local mise_file="${repo_root}/mise.toml"
    [ -f "$mise_file" ] || return 1

    local key="$name"
    case "$name" in
    tofu) key="opentofu" ;;
    yamllint | pytest | ansible-lint) key="pipx:${name}" ;;
    ansible-playbook | ansible-galaxy) key="pipx:ansible-core" ;;
    esac

    local ver
    ver="$(awk -F'=' -v k="$key" '
        $0 ~ "^[[:space:]]*\"?" k "\"?[[:space:]]*=" {
            v = $2
            gsub(/^[[:space:]"]+|[[:space:]"]+$/, "", v)
            print v
            exit
        }
    ' "$mise_file")"
    [ -n "$ver" ] || return 1
    printf '%s@%s' "$key" "$ver"
}

find_tool() {
    local name="$1"
    if command -v "$name" >/dev/null 2>&1; then
        echo "$name"
        return 0
    elif [ -x "$HOME/.local/bin/$name" ]; then
        echo "$HOME/.local/bin/$name"
        return 0
    elif auto_install_enabled; then
        if command -v mise >/dev/null 2>&1; then
            local spec bin_path
            if spec="$(_mise_spec_for_tool "$name")"; then
                if [[ "$spec" == pipx:* ]] && ! command -v uv >/dev/null 2>&1; then
                    local uv_spec
                    if uv_spec="$(_mise_spec_for_tool uv)"; then
                        mise use --global --yes "$uv_spec" >/dev/null 2>&1 || true
                    fi
                fi
                mise use --global --yes "$spec" >/dev/null 2>&1 || true
                bin_path="$(mise which "$name" 2>/dev/null || true)"
                if [ -n "$bin_path" ] && [ -x "$bin_path" ]; then
                    echo "$bin_path"
                    return 0
                fi
            fi
        fi
    fi
    return 1
}

require_tool() {
    local name="$1"
    local desc="${2:-$name is required}"
    local tool
    if tool="$(find_tool "$name")"; then
        echo "$tool"
        return 0
    else
        echo "ERROR: $desc" >&2
        exit 1
    fi
}

# Git tells hooks which repository and index they run for. Tools that create or clone
# repositories would then write into the index of the commit in progress, so call this
# before running them. Staged files can no longer be listed reliably afterwards.
clear_git_env() {
    unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_PREFIX
}

get_target_files() {
    if [ "$#" -gt 0 ]; then
        printf '%s\0' "$@"
    else
        git diff --cached -z --name-only --diff-filter=ACMR 2>/dev/null || true
    fi
}

# Walk up from a file's directory to the nearest directory containing one of
# the given marker files. Prints "." when no marker is found.
# Usage: find_project_root <file> <marker>...
find_project_root() {
    local file_path="$1"
    shift
    local dir marker
    dir="$(dirname "$file_path")"
    while [ "$dir" != "." ] && [ "$dir" != "/" ] && [ -n "$dir" ]; do
        for marker in "$@"; do
            if [ -f "$dir/$marker" ]; then
                printf '%s\n' "$dir"
                return 0
            fi
        done
        dir="$(dirname "$dir")"
    done
    printf '%s\n' "."
}

is_vendored_path() {
    case "$1" in
    node_modules/* | */node_modules/* | dist/* | */dist/* | build/* | */build/* | coverage/* | */coverage/*)
        return 0
        ;;
    esac
    return 1
}

# Print the unique npm project roots (directories with package.json) that own
# the given files (or the staged files when no arguments are given), one per line.
collect_node_project_roots() {
    local file_path proj
    local -A seen=()
    while IFS= read -r -d '' file_path; do
        [ -z "$file_path" ] && continue
        is_vendored_path "$file_path" && continue
        proj="$(find_project_root "$file_path" package.json)"
        [ -f "$proj/package.json" ] || continue
        if [ -z "${seen[$proj]+x}" ]; then
            seen["$proj"]=1
            printf '%s\n' "$proj"
        fi
    done < <(get_target_files "$@")
}

# Print the command of a package.json script; returns 1 when the script is absent.
# Usage: package_json_script <package.json> <script-name>
package_json_script() {
    local pkg="$1" name="$2" scripts value
    scripts="$(tr -d '\n' <"$pkg" | grep -o '"scripts"[[:space:]]*:[[:space:]]*{[^}]*}' || true)"
    [ -n "$scripts" ] || return 1
    value="$(printf '%s' "$scripts" | grep -oE "\"${name}\"[[:space:]]*:[[:space:]]*\"([^\"\\\\]|\\\\.)*\"" | head -n1 || true)"
    [ -n "$value" ] || return 1
    value="${value#*:}"
    value="${value#"${value%%[![:space:]]*}"}"
    value="${value#\"}"
    printf '%s\n' "${value%\"}"
}

# Verify dependencies are installed for an npm project. Locally a missing
# node_modules is an error; in CI it is skipped because dedicated Node CI
# workflows install dependencies and run these checks.
# Returns 0 when ready, 1 to skip (CI), exits 1 locally.
require_node_modules() {
    local proj="$1" hook="$2"
    [ -d "$proj/node_modules" ] && return 0
    if [ "${CI:-false}" = "true" ]; then
        log_warn "$hook: no node_modules in '$proj'; skipping (Node CI workflow runs this check)."
        return 1
    fi
    log_error "$hook: dependencies are not installed in '$proj'. Run: (cd '$proj' && npm ci)"
    exit 1
}
