#!/usr/bin/env bash
# Quick Linux server health & security audit. Prints a report; exit code = number of warnings.
# shellcheck disable=SC2015,SC1091  # ok() always returns 0, so `A && ok || bad` is safe here
set -uo pipefail

warn=0
ok()   { printf '  [ OK ] %s\n' "$*"; }
bad()  { printf '  [WARN] %s\n' "$*"; warn=$((warn + 1)); }
hdr()  { printf '\n== %s ==\n' "$*"; }

hdr "System"
echo "  host: $(hostname)  kernel: $(uname -r)  uptime:$(uptime -p 2>/dev/null | sed 's/^up//')"
[[ -r /etc/os-release ]] && echo "  os:   $(. /etc/os-release && echo "${PRETTY_NAME}")"

hdr "Resources"
load=$(cut -d' ' -f1 /proc/loadavg); cores=$(nproc)
awk -v l="$load" -v c="$cores" 'BEGIN{exit !(l < c)}' && ok "load ${load} on ${cores} cores" || bad "load ${load} exceeds ${cores} cores"
mem=$(awk '/MemTotal/{t=$2}/MemAvailable/{a=$2}END{printf "%d", (1-a/t)*100}' /proc/meminfo)
(( mem < 90 )) && ok "memory used ${mem}%" || bad "memory used ${mem}%"
while read -r use mount; do
  pct=${use%\%}
  (( pct < 85 )) && ok "disk ${mount} ${use}" || bad "disk ${mount} ${use}"
done < <(df -P -x tmpfs -x devtmpfs -x overlay 2>/dev/null | awk 'NR>1{print $5, $6}')

hdr "Security"
if [[ -r /etc/ssh/sshd_config ]]; then
  grep -Eqi '^\s*PermitRootLogin\s+no' /etc/ssh/sshd_config && ok "root SSH login disabled" || bad "root SSH login not explicitly disabled"
  grep -Eqi '^\s*PasswordAuthentication\s+no' /etc/ssh/sshd_config && ok "SSH password auth disabled" || bad "SSH password auth enabled"
fi
if command -v ufw >/dev/null; then
  ufw status 2>/dev/null | grep -q 'Status: active' && ok "ufw firewall active" || bad "ufw firewall inactive"
fi
systemctl is-active --quiet fail2ban 2>/dev/null && ok "fail2ban running" || bad "fail2ban not running"
uid0=$(awk -F: '$3==0{print $1}' /etc/passwd | grep -vx root || true)
[[ -z "${uid0}" ]] && ok "only root has UID 0" || bad "extra UID 0 accounts: ${uid0}"
empty=$(awk -F: '$2==""{print $1}' /etc/shadow 2>/dev/null || true)
[[ -z "${empty}" ]] && ok "no accounts with empty passwords" || bad "empty-password accounts: ${empty}"
if command -v apt-get >/dev/null; then
  upg=$(apt-get -s upgrade 2>/dev/null | grep -c '^Inst' || true)
  (( upg == 0 )) && ok "no pending package upgrades" || bad "${upg} package upgrades pending"
fi

hdr "Services"
failed=$(systemctl --failed --no-legend 2>/dev/null | wc -l)
(( failed == 0 )) && ok "no failed systemd units" || bad "${failed} failed systemd unit(s)"

printf '\nAudit finished with %d warning(s).\n' "${warn}"
exit "${warn}"
