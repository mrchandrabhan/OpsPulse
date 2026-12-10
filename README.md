<div align="center">

# OpsPulse

**Self-hosted IT asset inventory & infrastructure monitoring platform, built and operated the way a real ops team would.**

[![CI](https://github.com/mrchandrabhan/opspulse/actions/workflows/ci.yml/badge.svg)](https://github.com/mrchandrabhan/opspulse/actions/workflows/ci.yml)
[![CD](https://github.com/mrchandrabhan/opspulse/actions/workflows/cd.yml/badge.svg)](https://github.com/mrchandrabhan/opspulse/actions/workflows/cd.yml)
![Python](https://img.shields.io/badge/python-3.12-blue)
![Terraform](https://img.shields.io/badge/IaC-Terraform-7B42BC)
![Ansible](https://img.shields.io/badge/config-Ansible-EE0000)
![Kubernetes](https://img.shields.io/badge/k8s-ready-326CE5)
![License](https://img.shields.io/badge/license-MIT-green)

**[Live demo](https://opspulse-demo.onrender.com)** · **[API docs](https://opspulse-demo.onrender.com/docs)** · **[Project site](https://mrchandrabhan.github.io/opspulse/)** · **[Architecture](docs/ARCHITECTURE.md)** · **[Runbooks](docs/runbooks/)**

<img src="docs/images/dashboard.png" alt="OpsPulse dashboard" width="900">

</div>

> **Live demo** runs on Render's free tier: the first visit after 15 idle minutes takes ~30–50 s to wake up.
> The full production stack (Terraform + Ansible on AWS) deploys via the CD pipeline described below.

## What it does

OpsPulse tracks an organisation's IT assets (servers, workstations, network gear, VMs), continuously
health-checks the services running on them, **opens incidents automatically when something goes down**
and resolves them on recovery. The dashboard is fully interactive: add URLs to monitor, run checks on demand,
acknowledge incidents, see 24 h uptime and latency history, and search or edit the inventory. Everything is exported as Prometheus metrics, graphed in Grafana and alerted on
through Alertmanager.

The app is the small part. The point of the project is everything around it: **provisioning, hardening,
deploying, monitoring, backing up, and documenting** a production service end to end.

## Skills demonstrated

| Area | What's in this repo |
|---|---|
| **Linux administration** | Ubuntu server build, systemd, cron, logrotate, swap, NTP, sysctl tuning, users & groups ([`system_audit.sh`](scripts/system_audit.sh), [`provision_users.sh`](scripts/provision_users.sh)) |
| **Security hardening** | Key-only SSH, no root login, UFW default-deny, fail2ban, auto security updates, IMDSv2, encrypted disks, least-privilege IAM, Trivy CVE scanning |
| **Windows / Active Directory** | PowerShell bulk AD onboarding with OUs, groups & audit log ([`New-ADUsersFromCsv.ps1`](scripts/windows/New-ADUsersFromCsv.ps1)), remote server health reports over WinRM |
| **Scripting & automation** | Bash (strict mode, traps, retries, idempotency), PowerShell (`-WhatIf`), Python |
| **Networking** | VPC/subnets/route tables/IGW, security groups, Nginx reverse proxy, rate limiting, internal-only Docker networks, K8s NetworkPolicy |
| **Cloud (AWS)** | EC2, VPC, EIP, IAM roles, S3 (versioning, encryption, lifecycle → Glacier), CloudWatch auto-recovery, SSM |
| **Infrastructure as Code** | Terraform with S3 remote state + locking and input validation ([`infra/terraform`](infra/terraform)); CloudFormation bootstrap for the OIDC role ([`infra/bootstrap`](infra/bootstrap)) |
| **Configuration management** | Ansible roles: `common`, `hardening`, `docker`, `deploy`, with Vault-encrypted secrets ([`infra/ansible`](infra/ansible)) |
| **Containers** | Multi-stage, non-root Dockerfile with HEALTHCHECK; 7-service Docker Compose stack with resource limits and log rotation |
| **Kubernetes** | Deployment, StatefulSet, Service, Ingress, HPA, PodDisruptionBudget, NetworkPolicy, restricted Pod Security, Kustomize ([`k8s`](k8s)) |
| **CI/CD** | GitHub Actions: lint → test → ShellCheck → PSScriptAnalyzer → terraform validate → ansible-lint → kubeconform → build → smoke test → Trivy → push to GHCR → **Terraform apply → Ansible deploy → live smoke test**, AWS auth via OIDC, one-click destroy |
| **Monitoring & alerting** | Prometheus, Alertmanager routing, Grafana dashboards-as-code, node-exporter, custom app metrics, liveness/readiness probes |
| **Databases** | PostgreSQL, SQLAlchemy ORM, automated backups with checksums, tested restore procedure |
| **ITSM / Information systems** | Asset inventory (CMDB-style), incident lifecycle, runbooks, onboarding/offboarding SOP, RPO/RTO, post-incident reviews |

## Architecture

```mermaid
flowchart LR
    user([Browser]) --> nginx[Nginx] --> app[OpsPulse API]
    nginx --> grafana[Grafana]
    app --> db[(PostgreSQL)]
    prom[Prometheus] --> app & node[node-exporter]
    prom --> am[Alertmanager] --> chat([Slack/Teams])
    grafana --> prom
    cron[[nightly backup]] --> db --> s3[(S3)]
    gh[GitHub Actions] --> ghcr[(GHCR)] --> app
    tf[Terraform + Ansible] -.-> nginx
```

Full diagram and security controls: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Quick start

```bash
# Local dev (no Docker needed)
make install && make dev            # → http://localhost:8000  (API docs at /docs)
make test                           # pytest with coverage

# Full stack: app + Postgres + Nginx + Prometheus + Alertmanager + Grafana
cp .env.example .env                # set real secrets
make up                             # → http://localhost  and  http://localhost/grafana/
```

### Continuous deployment to AWS

Every green push to `main` runs **Terraform → Ansible → live smoke test** from GitHub Actions, authenticated to AWS
with **OIDC (no stored keys)**, secrets pulled from **SSM Parameter Store**, and SSH opened only to the runner for the duration of the deploy.
A manual *Destroy* workflow tears everything down. Setup: **[docs/AWS_AUTODEPLOY.md](docs/AWS_AUTODEPLOY.md)**.

Other options (free Render demo, Kubernetes): **[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)**.

## API

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| GET | `/healthz` · `/readyz` | – | Liveness / readiness (DB) probes |
| GET | `/metrics` | – | Prometheus metrics (blocked at Nginx) |
| GET | `/api/summary` | – | KPI counts for dashboards |
| GET | `/api/assets?q=&asset_type=` | – | Search / filter inventory |
| POST · PUT · DELETE | `/api/assets[/{id}]` | key | Manage inventory |
| PATCH | `/api/assets/{id}/status` | key | Set active / maintenance / retired |
| GET · POST · DELETE | `/api/services[/{id}]` | POST/DELETE need key | Monitored endpoints with 24 h uptime and latency history |
| POST | `/api/services/{id}/check` · `/api/checks/run` | – | Run health checks on demand |
| GET | `/api/services/{id}/history` | – | Raw check results |
| GET | `/api/incidents?open_only=true` | – | Incident history |
| POST | `/api/incidents/{id}/ack` | key | Acknowledge (on-call takes ownership) |

**Demo mode** (`OPSPULSE_DEMO_MODE=true`, used for the public live demo) lets visitors write without a key, caps
the number of assets/services, and **blocks SSRF**: monitoring URLs that resolve to private, loopback or
link-local addresses (such as the cloud metadata endpoint `169.254.169.254`) are rejected.

```bash
curl -X POST localhost:8000/api/assets -H "X-API-Key: change-me" -H 'Content-Type: application/json' \
  -d '{"hostname":"web-02","asset_type":"server","os":"Ubuntu 24.04","owner":"Platform"}'
```

## Repository layout

```
app/                    FastAPI service, health checker, metrics, dashboard
tests/                  pytest suite
scripts/                backup/restore, smoke test, Linux audit, user provisioning
scripts/windows/        PowerShell: AD onboarding, server health report
nginx/                  reverse proxy config
monitoring/             Prometheus rules, Alertmanager routes, Grafana dashboards-as-code
infra/bootstrap/        CloudFormation: GitHub OIDC role + Terraform state bucket
infra/terraform/        AWS VPC, EC2, IAM, S3, CloudWatch
infra/ansible/          roles: common, hardening, docker, deploy
k8s/                    Kustomize manifests
docs/                   architecture, deployment guide, runbooks
.github/workflows/      CI, CD (Terraform + Ansible to AWS), destroy, GitHub Pages
```

## Operations docs

- [Runbook: service down](docs/runbooks/service-down.md)
- [Runbook: backup & restore / DR (RPO 24h, RTO 30m)](docs/runbooks/backup-restore.md)
- [Runbook: user onboarding & offboarding](docs/runbooks/onboarding-offboarding.md)

## Roadmap

- [ ] HTTPS via Let's Encrypt (certbot sidecar)
- [ ] Loki + Promtail for centralised logs
- [ ] SSO (OIDC) instead of API keys
- [ ] Helm chart and Argo CD GitOps
- [ ] Agent that auto-registers hosts into the inventory

## License

MIT
