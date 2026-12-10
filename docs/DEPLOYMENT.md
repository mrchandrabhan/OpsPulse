# Deployment guide

Pick the path that matches your goal. All three are free or free-tier.

## Option A: Free live demo on Render (5 minutes, no credit card)

Best for a link on your resume. Runs the app alone with SQLite (data resets on redeploys; that's fine for a demo).

1. Push this repo to GitHub.
2. Go to <https://dashboard.render.com/blueprints> → **New Blueprint Instance** → pick the repo.
   Render reads `render.yaml` and builds the Dockerfile.
3. When it's live, open `https://opspulse-demo-XXXX.onrender.com`. Put that URL in the README and on your resume.

> The free tier sleeps after 15 min idle; the first visit takes ~30 s to wake up.

## Option B: Full production stack on AWS (automated, the real DevOps story)

Every push to `main` provisions AWS with Terraform, hardens and deploys with Ansible, and smoke-tests the
live URL, all from GitHub Actions with OIDC (no stored AWS keys).

**Follow [AWS_AUTODEPLOY.md](AWS_AUTODEPLOY.md)** for the 15-minute one-time setup.

Running it by hand from your laptop instead:

```bash
cd infra/terraform
cp terraform.tfvars.example terraform.tfvars          # your IP + SSH public key
terraform init -backend-config="bucket=<TfStateBucket>" -backend-config="region=us-east-1"
terraform apply
cd ../ansible && cp inventory.example.ini inventory.ini   # paste the IP
cp group_vars/vault.example.yml group_vars/vault.yml && ansible-vault encrypt group_vars/vault.yml
ansible-galaxy collection install -r requirements.yml
ansible-playbook site.yml --ask-vault-pass -e repo_url=https://github.com/<you>/opspulse.git
```

## Option C: Kubernetes (local with kind/minikube, or any cluster)

```bash
kind create cluster
docker build -t ghcr.io/yourname/opspulse:latest . && kind load docker-image ghcr.io/yourname/opspulse:latest
kubectl create namespace opspulse
kubectl -n opspulse create secret generic opspulse-secrets \
  --from-literal=OPSPULSE_API_KEY=$(openssl rand -hex 32) \
  --from-literal=POSTGRES_PASSWORD=supersecret \
  --from-literal=OPSPULSE_DATABASE_URL='postgresql+psycopg://opspulse:supersecret@postgres:5432/opspulse'
kubectl apply -k k8s
kubectl -n opspulse port-forward svc/opspulse 8080:80   # → http://localhost:8080
```

## Project website (GitHub Pages)

Settings → Pages → Source: **GitHub Actions**. The `pages.yml` workflow publishes `site/` to
`https://<username>.github.io/opspulse/`.
