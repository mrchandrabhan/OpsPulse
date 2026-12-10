variable "region" {
  description = "AWS region"
  type        = string
  default     = "us-east-1"
}

variable "environment" {
  description = "Deployment environment name"
  type        = string
  default     = "prod"
}

variable "instance_type" {
  description = "EC2 size (t3.micro / t2.micro are free-tier eligible)"
  type        = string
  default     = "t3.micro"
}

variable "ssh_public_key" {
  description = "Public key installed for the ops user"
  type        = string
}

variable "admin_cidrs" {
  description = "CIDRs allowed to SSH in permanently (e.g. [\"203.0.113.25/32\"]). CI opens SSH for its own runner IP only for the duration of a deploy."
  type        = list(string)
  default     = []
  validation {
    condition     = !contains(var.admin_cidrs, "0.0.0.0/0")
    error_message = "Refusing to open SSH to the whole internet."
  }
}

variable "vpc_cidr" {
  type    = string
  default = "10.20.0.0/16"
}

variable "backup_bucket_name" {
  description = "S3 bucket for database backups. Empty = opspulse-backups-<account-id>-<region>"
  type        = string
  default     = ""
}
