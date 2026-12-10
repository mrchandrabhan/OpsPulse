output "public_ip" {
  description = "Elastic IP of the app server"
  value       = aws_eip.app.public_ip
}

output "app_url" {
  value = "http://${aws_eip.app.public_ip}"
}

output "ssh_command" {
  value = "ssh ops@${aws_eip.app.public_ip}"
}

output "backup_bucket" {
  value = aws_s3_bucket.backups.bucket
}

output "ansible_inventory_line" {
  description = "Paste into infra/ansible/inventory.ini"
  value       = "${aws_eip.app.public_ip} ansible_user=ops"
}

output "security_group_id" {
  description = "Used by CI to open SSH for the runner during a deploy"
  value       = aws_security_group.web.id
}
