#!/usr/bin/env bash
# One-time AWS setup for OpsPulse continuous deployment. Run it in AWS CloudShell (already authenticated):
#   curl -fsSL https://raw.githubusercontent.com/mrchandrabhan/OpsPulse/main/infra/bootstrap/cloudshell-setup.sh | bash -s -- you@example.com
# Idempotent: safe to re-run. Existing secrets are never overwritten.
set -Eeuo pipefail

EMAIL="${1:-}"                                   # optional: budget alert email
OWNER="${GITHUB_OWNER:-mrchandrabhan}"
REPO="${GITHUB_REPO:-OpsPulse}"
REGION="${AWS_REGION:-us-east-1}"
STACK="opspulse-bootstrap"
PREFIX="/opspulse"
WORK="$(mktemp -d)"
trap 'rm -rf "${WORK}"' EXIT

say() { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }

ACCOUNT_ID="$(aws sts get-caller-identity --query Account --output text)"
say "AWS account ${ACCOUNT_ID}, region ${REGION}, GitHub repo ${OWNER}/${REPO}"

say "1/4 Creating CloudFormation stack ${STACK} (OIDC role + Terraform state bucket)"
curl -fsSL "https://raw.githubusercontent.com/${OWNER}/${REPO}/main/infra/bootstrap/github-oidc-bootstrap.yaml" -o "${WORK}/bootstrap.yaml"
if aws iam list-open-id-connect-providers --query 'OpenIDConnectProviderList[].Arn' --output text \
     | grep -q 'token.actions.githubusercontent.com'; then
  CREATE_OIDC=false
  # If our own stack created it earlier, keep creating it (otherwise CloudFormation would delete it).
  if aws cloudformation describe-stack-resource --region "${REGION}" --stack-name "${STACK}" \
       --logical-resource-id GitHubOIDCProvider >/dev/null 2>&1; then CREATE_OIDC=true; fi
else
  CREATE_OIDC=true
fi
aws cloudformation deploy --region "${REGION}" --stack-name "${STACK}" \
  --template-file "${WORK}/bootstrap.yaml" --capabilities CAPABILITY_NAMED_IAM \
  --parameter-overrides GitHubOwner="${OWNER}" GitHubRepo="${REPO}" CreateOIDCProvider="${CREATE_OIDC}" \
  --no-fail-on-empty-changeset

output() {
  aws cloudformation describe-stacks --region "${REGION}" --stack-name "${STACK}" \
    --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text
}
ROLE_ARN="$(output AwsRoleArn)"
STATE_BUCKET="$(output TfStateBucket)"

say "2/4 Storing deploy secrets encrypted in SSM Parameter Store (${PREFIX}/*)"
put_secret() {
  if aws ssm get-parameter --region "${REGION}" --name "$1" >/dev/null 2>&1; then
    echo "  kept existing $1"
  else
    aws ssm put-parameter --region "${REGION}" --name "$1" --type SecureString --value "$2" >/dev/null
    echo "  created $1"
  fi
}
command -v ssh-keygen >/dev/null || sudo dnf install -y -q openssh-clients
ssh-keygen -q -t ed25519 -N "" -C "opspulse-deploy" -f "${WORK}/deploy_key"
put_secret "${PREFIX}/ssh_private_key" "$(cat "${WORK}/deploy_key")"
put_secret "${PREFIX}/app_api_key" "$(openssl rand -hex 24)"
put_secret "${PREFIX}/postgres_password" "$(openssl rand -hex 24)"
put_secret "${PREFIX}/grafana_admin_password" "$(openssl rand -hex 24)"

say "3/4 Budget alert"
if [[ -n "${EMAIL}" ]]; then
  # IncludeCredit=false: alert on real usage, even while promotional credits are paying for it.
  if aws budgets create-budget --account-id "${ACCOUNT_ID}" \
      --budget '{"BudgetName":"opspulse-monthly","BudgetLimit":{"Amount":"20","Unit":"USD"},"TimeUnit":"MONTHLY","BudgetType":"COST","CostTypes":{"IncludeCredit":false}}' \
      --notifications-with-subscribers "[{\"Notification\":{\"NotificationType\":\"ACTUAL\",\"ComparisonOperator\":\"GREATER_THAN\",\"Threshold\":50,\"ThresholdType\":\"PERCENTAGE\"},\"Subscribers\":[{\"SubscriptionType\":\"EMAIL\",\"Address\":\"${EMAIL}\"}]}]" \
      2>"${WORK}/budget.err"; then
    echo "  \$20/month budget created; email at 50% of it goes to ${EMAIL}"
  elif grep -q DuplicateRecord "${WORK}/budget.err"; then
    echo "  budget already exists"
  else
    cat "${WORK}/budget.err"; echo "  (budget not created - you can add one in the Billing console)"
  fi
else
  echo "  skipped (pass your email as the first argument to create one)"
fi

say "4/4 Done. Add these three VARIABLES (not secrets) in GitHub:"
echo "  https://github.com/${OWNER}/${REPO}/settings/variables/actions"
echo
printf '  %-16s %s\n' AWS_ROLE_ARN "${ROLE_ARN}" TF_STATE_BUCKET "${STATE_BUCKET}" AWS_REGION "${REGION}"
echo
echo "Then run the CD workflow: https://github.com/${OWNER}/${REPO}/actions/workflows/cd.yml"
echo "Grafana login later: user 'admin', password from:"
echo "  aws ssm get-parameter --name ${PREFIX}/grafana_admin_password --with-decryption --query Parameter.Value --output text"
