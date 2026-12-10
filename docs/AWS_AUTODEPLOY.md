# Automatic deployment to AWS (GitHub Actions + Terraform + Ansible)

Once set up, **every push to `main` that passes CI deploys itself**:

```mermaid
flowchart LR
  push[git push main] --> ci[CI: tests, lint, scans]
  ci -->|green| tf[Terraform apply<br/>VPC, EC2, IAM, S3]
  tf --> ssh[Open SSH for runner IP only]
  ssh --> ans[Ansible: harden, Docker, deploy]
  ans --> smoke[Smoke test live URL]
  smoke --> close[Close SSH]
```

- **No AWS keys stored anywhere.** GitHub proves its identity to AWS with OIDC and gets 1-hour credentials,
  and only for the `main` branch / `production` environment of *your* repo.
- **SSH is closed by default.** The pipeline opens port 22 for its own runner IP, deploys, then removes the rule.
- **Terraform state** lives in a versioned, encrypted S3 bucket with lockfile locking.
- **One-click teardown** with the *Destroy AWS environment* workflow.

Setup takes about 5 minutes, once. Secrets (deploy SSH key, app/DB/Grafana passwords) are generated
inside your AWS account and stored encrypted in SSM Parameter Store, so they never touch GitHub or your laptop.

---

## Step 1: Push the repo to GitHub (public)

The server clones the repo, so it must be **public** (it's for your portfolio anyway).

## Step 2: Run the setup command in AWS CloudShell

1. Sign in to the AWS console and pick region **US East (N. Virginia) us-east-1** (top right).
2. Click the **CloudShell** icon (`>_`) in the top bar and wait for the prompt.
3. Paste this, with your email for the budget alert:

```bash
curl -fsSL https://raw.githubusercontent.com/mrchandrabhan/OpsPulse/main/infra/bootstrap/cloudshell-setup.sh | bash -s -- you@example.com
```

It ([source](../infra/bootstrap/cloudshell-setup.sh)) creates, idempotently:

- the CloudFormation stack `opspulse-bootstrap`: GitHub OIDC provider, the `opspulse-github-deploy` role
  (trusted only by this repo's `main` branch / `production` environment) and the encrypted Terraform state bucket
- a deploy SSH key and three random passwords as SecureString parameters under `/opspulse/`
- a $20/month budget that emails you at 50%, counting usage even while credits pay for it

At the end it prints three values.

> If you use a fork or another name, prefix the command with `GITHUB_OWNER=<you> GITHUB_REPO=<repo>`.
> An *AWS Academy Learner Lab* account cannot create IAM roles; use a normal AWS account.

## Step 3: Add three GitHub variables

Repo → **Settings → Secrets and variables → Actions → Variables** → *New repository variable*:

| Name | Value |
|---|---|
| `AWS_ROLE_ARN` | printed by the script |
| `TF_STATE_BUCKET` | printed by the script |
| `AWS_REGION` | `us-east-1` |
| `INSTANCE_TYPE` | *(optional)* `t3.micro` default; `t3.small` if Grafana feels slow |
| `ADMIN_CIDRS` | *(optional)* `["<your-ip>/32"]` to allow your own SSH permanently |

No GitHub secrets are needed.

**Expected cost:** about $12–14/month (t3.micro, 20 GB disk, public IPv4), paid from credits.

## Step 4: Deploy

**Actions** tab → **CD** → **Run workflow** (or just push to `main`).
The first run takes about 10–15 minutes (new server, packages, Docker build). When it's green, the run's
**Summary** shows your live URLs:

- `http://<ip>/`: dashboard
- `http://<ip>/docs`: interactive API docs
- `http://<ip>/grafana/`: Grafana

Put that URL in the README *Live demo* link, the project site, LinkedIn and your resume.
Later deploys only take a few minutes and keep the same IP (Elastic IP).

## Everyday operations

| Task | How |
|---|---|
| Deploy a change | Push to `main` |
| Stop all charges | Actions → **Destroy AWS environment** → Run → type `destroy` |
| Bring it back | Actions → **CD** → Run workflow (new IP) |
| SSH in yourself | Add `ADMIN_CIDRS`, re-run CD. In CloudShell: `aws ssm get-parameter --name /opspulse/ssh_private_key --with-decryption --query Parameter.Value --output text > key && chmod 600 key && ssh -i key ops@<ip>` |
| See Prometheus | `ssh -i key -L 9090:localhost:9090 ops@<ip>` → <http://localhost:9090> |
| Grafana password | `aws ssm get-parameter --name /opspulse/grafana_admin_password --with-decryption --query Parameter.Value --output text` |
| API key (for writes) | same command with `/opspulse/app_api_key` |
| Backups | Nightly at 02:15 UTC to the `opspulse-backups-…` S3 bucket |

## Troubleshooting

| Symptom | Fix |
|---|---|
| `Not authorized to perform sts:AssumeRoleWithWebIdentity` | Owner/repo in the stack don't exactly match the GitHub repo (case-sensitive), or the job isn't on `main`. Re-run the script with `GITHUB_OWNER`/`GITHUB_REPO` set. |
| `ParameterNotFound` | The setup script ran in a different region than `AWS_REGION`. |
| `Infrastructure` job skipped | `AWS_ROLE_ARN` variable not set (it's a *Variable*, not a Secret). |
| Ansible `UNREACHABLE` on first run | The server was still booting. Re-run failed jobs. |
| Smoke test fails but server is up | SSH in and run `docker compose -f /opt/opspulse/docker-compose.yml ps` and `logs app`. |
| Want to delete the bootstrap too | After Destroy, empty the `opspulse-tfstate-…` bucket, delete the CloudFormation stack and the `/opspulse/*` parameters. |
