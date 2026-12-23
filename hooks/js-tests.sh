#!/usr/bin/env bash
# ==============================================================================
# Git Pre-Commit Hook: JavaScript & TypeScript Unit Tests
# ==============================================================================
# For every npm project owning a changed file, runs the package.json script
# named by JS_TESTS_SCRIPT (default: "test"). Stdin is detached so watch-mode
# runners such as Vitest execute once and exit. The npm placeholder script
# ("no test specified") is treated as absent.
set -euo pipefail

SCRIPT_DIR="$(cd "${BASH_SOURCE[0]%/*}" && pwd)"
# shellcheck source=hooks/utils.sh
. "$SCRIPT_DIR/utils.sh"

SCRIPT_NAME="${JS_TESTS_SCRIPT:-test}"

mapfile -t project_roots < <(collect_node_project_roots "$@")
[ "${#project_roots[@]}" -eq 0 ] && exit 0
clear_git_env

status=0
for proj in "${project_roots[@]}"; do
    script_cmd="$(package_json_script "$proj/package.json" "$SCRIPT_NAME" || true)"
    [ -z "$script_cmd" ] && continue
    case "$script_cmd" in
    *"no test specified"*) continue ;;
    esac

    require_node_modules "$proj" js-tests || continue
    npm_cmd="$(require_tool npm "npm is required to run the '$SCRIPT_NAME' script. Install Node.js (e.g. mise use -g node)")"
    echo "=== Running JS/TS Tests (npm run $SCRIPT_NAME) in ${proj} ==="
    if ! (cd "$proj" && "$npm_cmd" run --silent "$SCRIPT_NAME" </dev/null); then
        status=1
    fi
done

exit "$status"
