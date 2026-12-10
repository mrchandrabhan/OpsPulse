# Runbook: Backup & restore (disaster recovery)

| Objective | Target |
|---|---|
| RPO (max data loss) | 24 h (nightly backup at 02:15 UTC) |
| RTO (time to restore) | 30 min |
| Retention | 14 days local, 90 days in S3 (Glacier after 30) |

## How backups work
`scripts/backup_postgres.sh` runs from cron (installed by Ansible). It `pg_dump`s the database,
gzips it, verifies the archive (`gzip -t`), writes a SHA-256 checksum, uploads both to the
versioned/encrypted S3 bucket, and deletes local copies older than `RETENTION_DAYS`.

Logs: `/var/log/opspulse-backup.log` (rotated weekly).

## Restore the database
```bash
ls -lt /var/backups/opspulse/ | head            # pick a backup
# or fetch from S3:
aws s3 ls s3://<bucket>/ && aws s3 cp s3://<bucket>/opspulse_<stamp>.sql.gz{,.sha256} /tmp/
sudo COMPOSE_DIR=/opt/opspulse ./scripts/restore_postgres.sh /tmp/opspulse_<stamp>.sql.gz
./scripts/healthcheck.sh http://localhost
```

## Full server loss
1. `terraform apply` — recreates the VPC/EC2 (same Elastic IP if it still exists).
2. `ansible-playbook site.yml` — rebuilds and hardens the server, deploys the stack.
3. Restore the newest S3 backup with the steps above.
4. Verify dashboards and close the incident.

## Test restores quarterly
An untested backup is not a backup. Each quarter, restore the latest dump to a throw-away
container and check row counts:
```bash
docker run -d --name restore-test -e POSTGRES_PASSWORD=x postgres:16-alpine && sleep 5
gunzip -c latest.sql.gz | docker exec -i restore-test psql -U postgres
docker exec restore-test psql -U postgres -c 'select count(*) from assets;'
docker rm -f restore-test
```
