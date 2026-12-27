#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=hooks/utils.sh
. "$SCRIPT_DIR/utils.sh"

hcl_files=()
template_dirs=()
declare -A seen_dirs=()

# Packer reads all templates of a folder together, so the folder is checked, not the single file.
add_template_dir() {
    local dir
    dir="$(dirname "$1")"
    [ -n "${seen_dirs[$dir]+x}" ] && return 0
    seen_dirs["$dir"]=1
    template_dirs+=("$dir")
}

while IFS= read -r -d '' file_path; do
    [ -f "$file_path" ] || continue
    case "$file_path" in
    *.pkr.hcl | *.pkrvars.hcl) hcl_files+=("$file_path") ;;
    esac
    case "$file_path" in
    *.pkr.hcl | *.pkr.json) add_template_dir "$file_path" ;;
    esac
done < <(get_target_files "$@")

[ "${#hcl_files[@]}" -eq 0 ] && [ "${#template_dirs[@]}" -eq 0 ] && exit 0

PACKER_CMD="$(find_tool packer || true)"
if [ -z "$PACKER_CMD" ]; then
    log_error "packer is required to check Packer templates. Install via: mise use -g packer"
    exit 1
fi

# No version check or usage report to HashiCorp
export CHECKPOINT_DISABLE=1

if [ "${#hcl_files[@]}" -gt 0 ]; then
    "$PACKER_CMD" fmt "${hcl_files[@]}"
fi

status=0
for dir in "${template_dirs[@]}"; do
    if ! output="$("$PACKER_CMD" validate -syntax-only "$dir" 2>&1)"; then
        log_error "Packer templates in '$dir' are invalid:"
        printf '%s\n' "$output" >&2
        status=1
    fi
done
exit "$status"
