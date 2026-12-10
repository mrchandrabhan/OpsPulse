terraform {
  required_version = ">= 1.10"
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 5.80" }
  }
  # Remote state in S3 with native lockfile locking (Terraform >= 1.10).
  # Values are supplied at init time, e.g. by the deploy workflow:
  #   terraform init -backend-config="bucket=<state-bucket>" -backend-config="region=us-east-1"
  backend "s3" {
    key          = "opspulse/prod/terraform.tfstate"
    encrypt      = true
    use_lockfile = true
  }
}

provider "aws" {
  region = var.region
  default_tags {
    tags = { Project = "opspulse", Environment = var.environment, ManagedBy = "terraform" }
  }
}
