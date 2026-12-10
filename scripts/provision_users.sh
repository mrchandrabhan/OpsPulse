#!/usr/bin/env bash
# Bulk-onboard Linux users from a CSV (username,full_name,group,ssh_public_key).
# Idempotent: existing users are updated, not duplicated.  Use --dry-run to preview.
set -Eeuo pipefail

CSV="${1:?usage: $0 users.csv [--dry-run]}"
DRY_RUN=false; [[ "${2:-}" == "--dry-run" ]] && DRY_RUN=true
run() { if $DRY_RUN; then echo "DRY-RUN: $*"; else "$@"; fi; }

[[ $EUID -eq 0 ]] || $DRY_RUN || { echo "must run as root" >&2; exit 1; }

tail -n +2 "${CSV}" | while IFS=, read -r user name group key; do
  [[ "${user}" =~ ^[a-z_][a-z0-9_-]{0,31}$ ]] || { echo "skip invalid username '${user}'"; continue; }
  getent group "${group}" >/dev/null || run groupadd "${group}"
  if id "${user}" &>/dev/null; then
    run usermod -c "${name}" -aG "${group}" "${user}"
    echo "updated ${user}"
  else
    run useradd -m -s /bin/bash -c "${name}" -G "${group}" "${user}"
    run passwd -e "${user}"                 # force password change at first login
    echo "created ${user}"
  fi
  if [[ -n "${key}" ]]; then
    run install -d -m 700 -o "${user}" -g "${user}" "/home/${user}/.ssh"
    if ! $DRY_RUN; then
      grep -qxF "${key}" "/home/${user}/.ssh/authorized_keys" 2>/dev/null || echo "${key}" >> "/home/${user}/.ssh/authorized_keys"
      chown "${user}:${user}" "/home/${user}/.ssh/authorized_keys"; chmod 600 "/home/${user}/.ssh/authorized_keys"
    fi
  fi
done
