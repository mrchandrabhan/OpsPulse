.DEFAULT_GOAL := help
.PHONY: help install dev test lint fmt up down logs backup audit tf-plan tf-apply ansible k8s-apply

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}'

install: ## Install Python dev dependencies
	pip install -r requirements-dev.txt

dev: ## Run the API locally with hot reload (SQLite)
	uvicorn app.main:app --reload

test: ## Run the test suite with coverage
	pytest

lint: ## Lint Python, shell and YAML
	ruff check . && ruff format --check .
	shellcheck scripts/*.sh

fmt: ## Auto-format code
	ruff format . && ruff check --fix .
	terraform -chdir=infra/terraform fmt -recursive

up: ## Start the full stack (app, postgres, nginx, prometheus, grafana)
	@test -f .env || (cp .env.example .env && echo "Created .env from template - edit secrets!")
	docker compose up -d --build

down: ## Stop the stack
	docker compose down

logs: ## Tail stack logs
	docker compose logs -f --tail=100

backup: ## Back up the database now
	COMPOSE_DIR=$(CURDIR) BACKUP_DIR=$(CURDIR)/backups ./scripts/backup_postgres.sh

audit: ## Run the Linux security/health audit
	sudo ./scripts/system_audit.sh

tf-plan: ## Terraform plan for AWS
	terraform -chdir=infra/terraform init && terraform -chdir=infra/terraform plan

tf-apply: ## Provision AWS infrastructure
	terraform -chdir=infra/terraform apply

ansible: ## Configure + deploy the server with Ansible
	cd infra/ansible && ansible-galaxy collection install -r requirements.yml && ansible-playbook site.yml --ask-vault-pass

k8s-apply: ## Deploy to the current kubectl context
	kubectl apply -k k8s
