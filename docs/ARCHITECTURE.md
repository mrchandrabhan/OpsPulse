# Architecture

```mermaid
flowchart LR
    user([Admin / Browser]) -->|HTTP 80/443| nginx[Nginx<br/>reverse proxy<br/>rate limit + security headers]
    subgraph host[Ubuntu 24.04 EC2 - hardened by Ansible]
      nginx --> app[OpsPulse API<br/>FastAPI + background health checker]
      nginx --> grafana[Grafana]
      app --> db[(PostgreSQL 16)]
      prom[Prometheus] -->|scrape /metrics| app
      prom -->|scrape| node[node-exporter]
      prom --> am[Alertmanager] -->|webhook| chat([Slack / Teams / PagerDuty])
      grafana --> prom
      cron[[cron: backup_postgres.sh]] --> db
    end
    cron -->|encrypted offsite copy| s3[(S3 bucket<br/>versioned, lifecycle to Glacier)]
    app -->|HTTP probes| targets([Monitored services])
    gh[GitHub Actions] -->|lint, test, scan, build| ghcr[(GHCR image)]
    gh -->|SSH deploy + smoke test| host
    tf[Terraform] -.provisions.-> host & s3
```

## Components

| Layer | Technology | Why |
|---|---|---|
| Application | Python 3.12, FastAPI, SQLAlchemy | REST API for inventory, async health checker, Prometheus metrics |
| Data | PostgreSQL 16 (SQLite for dev/demo) | Relational inventory + incident history |
| Edge | Nginx | TLS termination point, rate limiting, security headers, hides `/metrics` |
| Containers | Docker (multi-stage, non-root), Docker Compose | Reproducible, isolated services; internal-only backend network |
| Orchestration | Kubernetes + Kustomize | Rolling updates, HPA autoscaling, PDB, NetworkPolicy, restricted Pod Security |
| Observability | Prometheus, Alertmanager, Grafana, node-exporter | Metrics, alert rules (service down, CPU, memory, disk), dashboards |
| IaC | Terraform (AWS VPC, EC2, EIP, IAM, S3, CloudWatch) | Declarative, reviewable, repeatable infrastructure |
| Config mgmt | Ansible roles | Idempotent server build: hardening, Docker, deploy, backups |
| CI/CD | GitHub Actions, GHCR, Dependabot | Lint/test/scan every push; publish image; deploy with smoke test |
| Scripting | Bash, PowerShell | Backups/restore, audits, Linux + Active Directory user provisioning |

## Data model

- **Asset**: hostname, type (server/workstation/network/vm), OS, IP, owner, location, status
- **Service**: an HTTP endpoint probed every `OPSPULSE_CHECK_INTERVAL_SECONDS`
- **Incident**: opened automatically on an up→down transition, resolved on recovery (no duplicates)

## Security controls

- SSH: key-only, no root login, `AllowUsers`, fail2ban, UFW default-deny, SSH limited to admin CIDR in the security group
- Instance: IMDSv2 required, encrypted EBS, least-privilege IAM role (write only to its backup bucket), SSM access
- App: API-key auth on writes (constant-time compare), input validation, non-root container, read-only root FS in K8s
- Network: database and exporters on an `internal` Docker network; K8s NetworkPolicy allows only the app to reach Postgres
- Supply chain: Trivy image scan fails the build on fixable HIGH/CRITICAL CVEs, Dependabot updates, pinned image tags
- Secrets: never in git; Ansible Vault, K8s Secrets created imperatively, GitHub encrypted secrets
