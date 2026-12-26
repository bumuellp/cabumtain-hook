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

run_playbook_checks() {
    local requirements=() file
    mapfile -t requirements < <(requirements_files)
    if auto_install_enabled && command -v ansible-galaxy >/dev/null 2>&1; then
        for file in "${requirements[@]}"; do
            echo "=== Installing Ansible requirements from $file ==="
            ansible-galaxy install -r "$file"
        done
    fi

    local inventory_arg=()
    if [ -f "ansible/inventory.example.ini" ]; then
        inventory_arg=(-i ansible/inventory.example.ini)
    elif [ -f "ansible/inventory.ini" ]; then
        inventory_arg=(-i ansible/inventory.ini)
    fi

    if command -v ansible-playbook >/dev/null 2>&1; then
        echo "=== Running Ansible Syntax Validation ==="
        for playbook in ansible/*.yml ansible/*.yaml; do
            [ -f "$playbook" ] || continue
            case "$(basename "$playbook")" in
            requirements.yml | requirements.yaml | galaxy.yml | galaxy.yaml)
                continue
                ;;
            esac
            if ! ansible-playbook "${inventory_arg[@]}" "$playbook" --syntax-check >/dev/null; then
                if ! auto_install_enabled; then
                    for file in "${requirements[@]}"; do
                        log_error "If a collection or role is missing, run: ansible-galaxy install -r $file"
                    done
                fi
                exit 1
            fi
            echo "  [✓] Syntax valid: $playbook"
        done
    else
        echo "Notice: ansible-playbook not found. Skipping Ansible syntax check."
    fi

    if command -v ansible-lint >/dev/null 2>&1; then
        echo "=== Running ansible-lint ==="
        ansible-lint ansible/
    fi
}

run_collection_checks() {
    if command -v ansible-lint >/dev/null 2>&1; then
        echo "=== Running ansible-lint (collection) ==="
        ansible-lint
    else
        echo "Notice: ansible-lint not found. Skipping collection lint."
    fi
}

# ansible-galaxy clones git repositories
clear_git_env
if [ -d "ansible" ]; then
    run_playbook_checks
elif [ -f "galaxy.yml" ] || [ -f "galaxy.yaml" ]; then
    run_collection_checks
fi
