#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=hooks/utils.sh
. "$SCRIPT_DIR/utils.sh"

# The highest allowed exposure of a service, times ten like in systemd-analyze. Empty: not checked.
threshold=""
case "${1:-}" in
--threshold=*)
    threshold="${1#*=}"
    shift
    ;;
--*)
    log_error "systemd-lint doesn't know '$1', only --threshold=NUMBER"
    exit 1
    ;;
esac

units=()
services=()

# D-Bus and Avahi also use files that end with .service
is_unit() {
    ! grep -Eq '^(\[D-BUS Service\]|[[:space:]]*<)' "$1"
}

while IFS= read -r -d '' file_path; do
    [ -f "$file_path" ] || continue
    case "$file_path" in
    *.service | *.socket | *.timer | *.path | *.mount | *.automount | *.swap | *.target | *.slice | *.scope) ;;
    *) continue ;;
    esac
    case "$file_path" in
    -*) file_path="./$file_path" ;; # otherwise, tools would take the name for an option
    esac
    is_unit "$file_path" || continue
    units+=("$file_path")
    case "$file_path" in
    *.service) services+=("$file_path") ;;
    esac
done < <(get_target_files "$@")

[ "${#units[@]}" -eq 0 ] && exit 0

ANALYZE_CMD="$(find_tool systemd-analyze || true)"
if [ -z "$ANALYZE_CMD" ]; then
    if [ "${CI:-false}" != "true" ] && [ "$(uname -s)" != "Linux" ]; then
        log_warn "systemd-lint: systemd only exists on Linux, so only the CI checks the units."
        exit 0
    fi
    log_error "systemd-analyze is required to check systemd units. It is part of systemd"
    exit 1
fi

export LC_ALL=C SYSTEMD_COLORS=0
status=0

# The programs of a unit are on the server and not here, so this is no problem
missing_program=': Command .* is not executable: No such file or directory$'
# One by one, because of several units with the same file name, systemd only checks the first
for unit in "${units[@]}"; do
    output="$("$ANALYZE_CMD" verify --man=no --recursive-errors=no "$unit" 2>&1)" && continue
    problems="$(printf '%s\n' "$output" | grep -Ev "$missing_program" || true)"
    if [ -n "$problems" ] || [ -z "$output" ]; then
        log_error "'$unit' is invalid:"
        printf '%s\n' "$problems" >&2
        status=1
    fi
done

if [ -n "$threshold" ]; then
    for service in "${services[@]}"; do
        if ! output="$("$ANALYZE_CMD" security --no-pager --offline=true --threshold="$threshold" "$service" 2>&1)"; then
            log_error "'$service' is less protected than --threshold=$threshold allows:"
            # Only what could be better, and the result
            printf '%s\n' "$output" | grep -Ev '^(✓|\+)' >&2 || true
            status=1
        fi
    done
fi
exit "$status"
