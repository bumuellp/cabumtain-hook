#!/usr/bin/env bash
# ==============================================================================
# Git Pre-Commit Hook: TypeScript Type Check
# ==============================================================================
# For every npm project owning a changed file, runs the package.json script
# named by TS_TYPECHECK_SCRIPT (default: "typecheck", e.g. "astro check" or
# "tsc --noEmit"). Without that script, falls back to the project's local
# tsc when a tsconfig.json exists.
set -euo pipefail

SCRIPT_DIR="$(cd "${BASH_SOURCE[0]%/*}" && pwd)"
# shellcheck source=hooks/utils.sh
. "$SCRIPT_DIR/utils.sh"

SCRIPT_NAME="${TS_TYPECHECK_SCRIPT:-typecheck}"

mapfile -t project_roots < <(collect_node_project_roots "$@")
[ "${#project_roots[@]}" -eq 0 ] && exit 0

status=0
for proj in "${project_roots[@]}"; do
    if package_json_script "$proj/package.json" "$SCRIPT_NAME" >/dev/null; then
        require_node_modules "$proj" ts-typecheck || continue
        npm_cmd="$(require_tool npm "npm is required to run the '$SCRIPT_NAME' script. Install Node.js (e.g. mise use -g node)")"
        echo "=== Running TypeScript Type Check (npm run $SCRIPT_NAME) in ${proj} ==="
        if ! (cd "$proj" && "$npm_cmd" run --silent "$SCRIPT_NAME" </dev/null); then
            status=1
        fi
    elif [ -f "$proj/tsconfig.json" ]; then
        require_node_modules "$proj" ts-typecheck || continue
        if [ ! -x "$proj/node_modules/.bin/tsc" ]; then
            log_error "ts-typecheck: '$proj' has a tsconfig.json but neither a '$SCRIPT_NAME' script nor a local tsc. Run: npm install -D typescript"
            status=1
            continue
        fi
        echo "=== Running TypeScript Type Check (tsc --noEmit) in ${proj} ==="
        if ! (cd "$proj" && node_modules/.bin/tsc --noEmit </dev/null); then
            status=1
        fi
    fi
done

exit "$status"
