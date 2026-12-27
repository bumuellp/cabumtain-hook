#!/usr/bin/env bash
# ==============================================================================
# Git Pre-Commit Hook: Ansible Playbook & Collection Syntax / Static Analysis
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "${BASH_SOURCE[0]%/*}" && pwd)"
# shellcheck source=hooks/utils.sh
. "$SCRIPT_DIR/utils.sh"

# Lists the collections and roles that the playbooks need, in the usual places for Ansible projects.
requirements_files() {
    local file
    for file in {,ansible/}{,collections/,roles/}requirements.{yml,yaml}; do
        if [ -f "$file" ]; then
            printf '%s\n' "$file"
        fi
    done
}

require_ansible_lint() {
    require_tool ansible-lint "ansible-lint is required. Install via: mise use -g pipx:ansible-lint"
}

run_playbook_checks() {
    local playbook_cmd galaxy_cmd lint_cmd requirements=() file
    playbook_cmd="$(require_tool ansible-playbook 'ansible-playbook is required. Install via: mise use -g pipx:ansible-core')"
    lint_cmd="$(require_ansible_lint)"

    mapfile -t requirements < <(requirements_files)
    if auto_install_enabled && [ "${#requirements[@]}" -gt 0 ]; then
        galaxy_cmd="$(require_tool ansible-galaxy 'ansible-galaxy is required to install the Ansible requirements.')"
        for file in "${requirements[@]}"; do
            echo "=== Installing Ansible requirements from $file ==="
            "$galaxy_cmd" install -r "$file"
        done
    fi

    local inventory_arg=()
    if [ -f "ansible/inventory.example.ini" ]; then
        inventory_arg=(-i ansible/inventory.example.ini)
    elif [ -f "ansible/inventory.ini" ]; then
        inventory_arg=(-i ansible/inventory.ini)
    fi

    echo "=== Running Ansible Syntax Validation ==="
    for playbook in ansible/*.yml ansible/*.yaml; do
        [ -f "$playbook" ] || continue
        case "$(basename "$playbook")" in
        requirements.yml | requirements.yaml | galaxy.yml | galaxy.yaml)
            continue
            ;;
        esac
        if ! "$playbook_cmd" "${inventory_arg[@]}" "$playbook" --syntax-check >/dev/null; then
            if ! auto_install_enabled; then
                for file in "${requirements[@]}"; do
                    log_error "If a collection or role is missing, run: ansible-galaxy install -r $file"
                done
            fi
            exit 1
        fi
        echo "  [✓] Syntax valid: $playbook"
    done

    echo "=== Running ansible-lint ==="
    "$lint_cmd" ansible/
}

run_collection_checks() {
    local lint_cmd
    lint_cmd="$(require_ansible_lint)"
    echo "=== Running ansible-lint (collection) ==="
    "$lint_cmd"
}

# ansible-galaxy clones git repositories
clear_git_env
if [ -d "ansible" ]; then
    run_playbook_checks
elif [ -f "galaxy.yml" ] || [ -f "galaxy.yaml" ]; then
    run_collection_checks
fi
