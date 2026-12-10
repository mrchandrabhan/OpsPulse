# Runbook: User onboarding & offboarding

## Onboarding
**Windows / Active Directory** (run on a domain-joined admin host with RSAT):
```powershell
.\scripts\windows\New-ADUsersFromCsv.ps1 -CsvPath .\new_hires.csv -Domain corp.local -WhatIf   # preview
.\scripts\windows\New-ADUsersFromCsv.ps1 -CsvPath .\new_hires.csv -Domain corp.local           # apply
```
Creates the account in `OU=<Department>,OU=Staff`, adds it to `GRP-<Department>`, sets a random
temporary password that must be changed at first logon, and writes an audit log.

**Linux servers:**
```bash
sudo ./scripts/provision_users.sh users.csv --dry-run   # preview
sudo ./scripts/provision_users.sh users.csv
```
Creates/updates users, adds groups, installs SSH keys, forces a password change. Idempotent.

**Asset assignment:** register the laptop in OpsPulse:
```bash
curl -X POST https://<host>/api/assets -H "X-API-Key: $KEY" -H 'Content-Type: application/json' \
  -d '{"hostname":"lt-eng-0107","asset_type":"workstation","os":"Windows 11 Pro","owner":"Priya Sharma","location":"HQ Floor 2"}'
```

## Offboarding checklist (same day as departure)
- [ ] Disable AD account: `Disable-ADAccount -Identity <sam>`; move to `OU=Disabled`
- [ ] Remove from all groups except Domain Users
- [ ] Linux: `sudo usermod -L -e 1 <user>` and remove `~/.ssh/authorized_keys`
- [ ] Revoke VPN, SaaS (SSO), and MFA tokens
- [ ] Mark the assigned asset `status: maintenance` in OpsPulse until wiped and reissued
- [ ] Archive mailbox/home directory per retention policy; delete account after 30 days
