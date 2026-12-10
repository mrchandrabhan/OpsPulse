# Runbook: `MonitoredServiceDown` / OpsPulse incident opened

**Severity:** critical · **Alert source:** Prometheus → Alertmanager · **Target response:** 15 min

## 1. Triage (first 5 minutes)
1. Acknowledge the alert in the on-call channel so others know you're on it.
2. Open the OpsPulse dashboard → *Service health*. Note the failing service, last latency and error.
3. Check whether it's one service or many:
   - **Many services down at once** → suspect OpsPulse's own network/DNS. Run `curl -sI https://github.com` from the host.
   - **One service** → continue below.

## 2. Diagnose
```bash
curl -sv --max-time 5 <service-url>            # HTTP status, TLS, timing
dig +short <hostname>                           # DNS resolves?
nc -zv <hostname> 443                           # port reachable?
ssh ops@<asset-ip> 'systemctl --failed; df -h; free -m; journalctl -p err -n 50'
```

## 3. Mitigate
| Cause | Action |
|---|---|
| Process crashed | `sudo systemctl restart <svc>` or `docker compose restart <svc>` |
| Disk full | Clear logs/old images: `docker system prune -f`, `journalctl --vacuum-time=7d` |
| Bad deploy | Roll back: `git checkout <prev-sha> && docker compose up -d` (K8s: `kubectl rollout undo deploy/opspulse -n opspulse`) |
| Certificate expired | Renew and reload the web server |
| Upstream outage | Post status update; nothing to fix locally |

## 4. Verify & close
- OpsPulse automatically resolves the incident on the next successful check.
- Run `./scripts/healthcheck.sh <url>`.
- For anything > 30 min of impact, write a post-incident review (template below).

## Post-incident review template
- **Summary / impact / duration**
- **Timeline** (UTC)
- **Root cause** (5 whys)
- **What went well / what didn't**
- **Action items** (owner, due date)
