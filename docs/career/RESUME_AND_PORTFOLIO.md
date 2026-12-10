# Using OpsPulse in your job search

Replace `mrchandrabhan` and `YOUR-RENDER-URL` everywhere once the repo and live demo exist.
**Only claim what you can explain in an interview:** read every file in this repo and run it yourself first.

---

## 1. Resume: Projects section

Pick the version that matches the job. Keep it 3–4 bullets.

### DevOps / Cloud Engineer version
**OpsPulse: Infrastructure Monitoring & Asset Management Platform** | [github.com/mrchandrabhan/opspulse](https://github.com/mrchandrabhan/opspulse) · [Live demo](https://YOUR-RENDER-URL.onrender.com)
*Python, Docker, Kubernetes, Terraform, Ansible, AWS, GitHub Actions, Prometheus, Grafana, PostgreSQL, Nginx*
- Provisioned AWS infrastructure (VPC, EC2, IAM, S3, CloudWatch) with **Terraform** and automated server configuration and deployment with **Ansible** roles, so a hardened production server can be rebuilt from scratch with two commands.
- Built a **GitHub Actions** CI/CD pipeline with 8 quality gates (tests, ShellCheck, terraform validate, ansible-lint, kubeconform, Trivy CVE scan) that, on every merge to main, runs Terraform and Ansible against AWS and verifies the live site with a smoke test, authenticating via **OIDC with no long-lived AWS keys**.
- Containerised a 7-service stack with **Docker Compose** and wrote **Kubernetes** manifests with HPA autoscaling, rolling zero-downtime updates, PodDisruptionBudgets and NetworkPolicies.
- Implemented observability with **Prometheus, Alertmanager and Grafana** (dashboards-as-code, alerts on service outages, CPU, memory and disk), plus automated incident open/resolve.

### System Administrator version
**OpsPulse: Linux/Windows Server Monitoring & IT Asset Inventory** | [github.com/mrchandrabhan/opspulse](https://github.com/mrchandrabhan/opspulse)
*Linux (Ubuntu), Bash, PowerShell, Active Directory, Nginx, PostgreSQL, Docker, Ansible, Prometheus*
- Hardened Ubuntu servers with Ansible: key-only SSH, UFW default-deny firewall, fail2ban, unattended security updates and kernel sysctl hardening; wrote a Bash audit script that checks 10+ security and health controls.
- Automated **Active Directory** onboarding with PowerShell (OU placement, group membership, forced password reset, audit logging, `-WhatIf` preview) and idempotent Linux user provisioning from CSV.
- Designed a backup strategy for PostgreSQL (nightly cron, checksums, 14-day retention, encrypted offsite copies to S3) with a documented restore runbook meeting **RPO 24h / RTO 30 min**.
- Deployed monitoring and alerting for service uptime and host resources; authored incident-response, DR and onboarding/offboarding runbooks.

### Information Systems / IT Analyst version
**OpsPulse: IT Asset Management & Service Monitoring System** | [Live demo](https://YOUR-RENDER-URL.onrender.com)
*Python, SQL (PostgreSQL), REST APIs, PowerShell, Active Directory, Grafana, AWS*
- Designed a relational CMDB-style asset inventory (servers, workstations, network devices) with a REST API and web dashboard tracking ownership, location and lifecycle status.
- Automated service-availability monitoring with automatic incident tracking, reducing manual status checks and giving stakeholders a real-time health dashboard in Grafana.
- Documented IT processes as SOPs/runbooks: user onboarding/offboarding, incident response with post-incident reviews, and backup/disaster recovery with defined RPO/RTO.
- Automated Active Directory account provisioning with PowerShell, enforcing naming standards, OU structure and least-privilege group membership.

### Skills section (add what's missing)
**Operating systems:** Linux (Ubuntu, RHEL/Rocky), Windows Server · **Cloud:** AWS (EC2, VPC, IAM, S3, CloudWatch) · **IaC / Config:** Terraform, Ansible · **Containers:** Docker, Docker Compose, Kubernetes · **CI/CD:** GitHub Actions, GHCR · **Monitoring:** Prometheus, Grafana, Alertmanager · **Scripting:** Bash, PowerShell, Python · **Web / DB:** Nginx, PostgreSQL, SQL · **Identity:** Active Directory · **Security:** SSH hardening, UFW, fail2ban, Trivy, least-privilege IAM

---

## 2. LinkedIn

**Featured section:** add the live-demo link and the GitHub repo (with the dashboard screenshot as the thumbnail).

**Projects entry description:**
> Built and operated a production-style monitoring and IT asset management platform end to end: AWS infrastructure in Terraform, server hardening and deployment with Ansible, a Dockerised 7-service stack with Kubernetes manifests, a GitHub Actions pipeline with security scanning, and Prometheus/Grafana monitoring with alerting. Includes PowerShell Active Directory automation, Bash admin tooling, and DR/incident runbooks.

**Post to announce it** (people hire people who ship in public):
> I just finished my capstone: OpsPulse, an IT asset inventory and monitoring platform that I built, deployed and documented like a real production service.
>
> What I practised: Terraform on AWS, Ansible server hardening, Docker & Kubernetes, CI/CD with GitHub Actions + Trivy scanning, Prometheus/Grafana alerting, PowerShell AD automation, and backup/DR runbooks.
>
> Biggest lesson: [write one real thing you learned, e.g. "testing a restore is the only way to know a backup works"].
>
> Live demo: <link> · Code: <link>
> #DevOps #SysAdmin #Linux #AWS #Terraform #Kubernetes #OpenToWork

---

## 3. Portfolio website card

> **OpsPulse** · IT asset inventory & infrastructure monitoring
> Terraform · Ansible · Docker · Kubernetes · GitHub Actions · Prometheus · Grafana · AWS · Bash · PowerShell
> [Live demo] [Source] [Architecture]

A ready-made project page lives in `site/index.html` and is published by GitHub Pages.

---

## 4. Interview talking points (practise these out loud)

1. **"Walk me through the architecture."** Use the diagram in docs/ARCHITECTURE.md: request path (Nginx → app → Postgres), monitoring path (Prometheus scrapes → Alertmanager → chat), delivery path (push → CI gates → GHCR → deploy → smoke test).
2. **"How does a change reach production?"** Push → CI gates → GitHub gets short-lived AWS credentials through OIDC (trust policy limited to my repo's main branch) → Terraform plan/apply with S3 state + locking → the runner opens SSH for its own IP only → Ansible converges the server → smoke test → SSH rule removed, even on failure.
3. **"How did you secure it?"** SSH keys only + no root + AllowUsers, firewall default-deny, fail2ban, SG limits SSH to your IP, IMDSv2, encrypted EBS, IAM role can only write to its own bucket, DB on an internal network, non-root containers, Trivy gate, secrets in Vault never in git.
4. **"What happens when a service goes down?"** Checker marks it down → incident opened (once, no duplicates) → `opspulse_service_up=0` → alert fires after 2 min → Alertmanager routes criticals to on-call → runbook → auto-resolves on recovery.
5. **"How do you know your backups work?"** Checksum + `gzip -t` on every run, versioned S3, quarterly restore test documented in the runbook.
6. **"Why both Compose and Kubernetes?"** Compose fits a single small VM cheaply; K8s manifests show how it scales out (HPA, rolling updates, PDB). Choosing the simpler tool when it's enough is an ops skill.
7. **"What would you do next?"** TLS with Let's Encrypt, centralised logs (Loki), SSO, GitOps with Argo CD.
8. **"Tell me about a problem you hit."** Have a real story ready from when you deployed it yourself.
