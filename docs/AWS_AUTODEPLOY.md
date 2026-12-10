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

Setup takes about 15 minutes, once.

---

## Step 0: Protect your credits

AWS console → **Billing and Cost Management → Budgets → Create budget** → *Monthly cost budget*,
amount **$20**, alert to your email. Optional: also alert at 50% of your promotional credits.

**Expected cost:** about $12–14/month for t3.micro + 20 GB disk + public IPv4, paid from credits
($140 lasts the whole term). Run the Destroy workflow when you don't need it live, then CD again to bring it back.

## Step 1: Push the repo to GitHub (public)

The server clones the repo, so it must be **public** (it's for your portfolio anyway).

## Step 2: Create the AWS bootstrap stack (console, no CLI)

1. AWS console, region selector top-right: pick **US East (N. Virginia) us-east-1** (or your preferred region; use the same one everywhere).
2. Open **CloudFormation → Create stack → With new resources**.
3. *Upload a template file* → choose `infra/bootstrap/github-oidc-bootstrap.yaml` → Next.
4. Stack name: `opspulse-bootstrap`. Parameters:
   - **GitHubOwner**: your GitHub username, exactly (case matters)
   - **GitHubRepo**: `OpsPulse` (exactly as on GitHub; capitals matter)
   - **CreateOIDCProvider**: `true` (set `false` only if you get "provider already exists")
5. Next → Next → tick **"I acknowledge that AWS CloudFormation might create IAM resources with custom names"** → Submit.
6. When status is `CREATE_COMPLETE`, open the **Outputs** tab. Keep it open: you need `AwsRoleArn`, `TfStateBucket`, `AwsRegion`.

> **Note:** if your student account is an *AWS Academy Learner Lab*, IAM role creation is blocked and
> this step will fail. Tell me and we'll use a different approach. A normal AWS account with credits works.

## Step 3: Create a deploy SSH key (on your computer)

Works in macOS/Linux Terminal and Windows PowerShell:

```bash
ssh-keygen -t ed25519 -f opspulse_deploy -N "" -C "opspulse-deploy"
```

This makes `opspulse_deploy` (private) and `opspulse_deploy.pub`. Only the private one goes into GitHub;
the pipeline derives the public key. Keep a backup somewhere safe so you can SSH in yourself.

## Step 4: Generate app passwords

Use hex only (no `@ / : $` characters that break connection strings). Run this three times:

```bash
openssl rand -hex 24
```

No openssl on Windows? In PowerShell, run `-join ((1..48) | % { '{0:x}' -f (Get-Random -Max 16) })` instead.

## Step 5: Add settings to GitHub

Repo → **Settings → Environments → New environment** → name it `production` → Configure.
(Optional but recommended: under *Deployment branches*, choose *Selected branches* → `main`.)

Then **Settings → Secrets and variables → Actions**:

**Variables** tab → *New repository variable*:

| Name | Value |
|---|---|
| `AWS_ROLE_ARN` | `AwsRoleArn` from the stack outputs |
| `TF_STATE_BUCKET` | `TfStateBucket` from the stack outputs |
| `AWS_REGION` | `AwsRegion` from the stack outputs, e.g. `us-east-1` |
| `INSTANCE_TYPE` | *(optional)* `t3.micro` default; `t3.small` if Grafana feels slow |
| `ADMIN_CIDRS` | *(optional)* `["<your-ip>/32"]` to allow your own SSH permanently |

**Secrets** tab → *New repository secret*:

| Name | Value |
|---|---|
| `SSH_PRIVATE_KEY` | entire contents of `opspulse_deploy` (including the BEGIN/END lines) |
| `APP_API_KEY` | hex string #1 (used for POST/PUT/DELETE on the API) |
| `POSTGRES_PASSWORD` | hex string #2 |
| `GRAFANA_ADMIN_PASSWORD` | hex string #3 (log in to Grafana as `admin`) |

## Step 6: Deploy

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
| SSH in yourself | Add `ADMIN_CIDRS`, re-run CD, then `ssh -i opspulse_deploy ops@<ip>` |
| See Prometheus | `ssh -i opspulse_deploy -L 9090:localhost:9090 ops@<ip>` → <http://localhost:9090> |
| Backups | Nightly at 02:15 UTC to the `opspulse-backups-…` S3 bucket |

## Troubleshooting

| Symptom | Fix |
|---|---|
| `Not authorized to perform sts:AssumeRoleWithWebIdentity` | `GitHubOwner`/`GitHubRepo` in the stack don't exactly match the repo, or the job isn't on `main`. Update the stack parameters. |
| `Infrastructure` job skipped | `AWS_ROLE_ARN` variable not set (it's a *Variable*, not a Secret). |
| Ansible `UNREACHABLE` on first run | The server was still booting. Re-run failed jobs. |
| `Error loading key` / `invalid format` | `SSH_PRIVATE_KEY` was pasted without the BEGIN/END lines or lost its final newline. |
| Smoke test fails but server is up | SSH in and run `docker compose -f /opt/opspulse/docker-compose.yml ps` and `logs app`. |
| Want to delete the bootstrap too | After Destroy, empty the `opspulse-tfstate-…` bucket, then delete the CloudFormation stack. |
