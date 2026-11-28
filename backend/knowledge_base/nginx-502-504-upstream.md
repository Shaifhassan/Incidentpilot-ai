---
title: Nginx 502 Bad Gateway and 504 Gateway Timeout (upstream errors)
technology: nginx
category: network_gateway
source_url: https://nginx.org/en/docs/http/ngx_http_proxy_module.html
---
# Nginx 502 Bad Gateway and 504 Gateway Timeout

Nginx returns gateway errors when the problem is between Nginx and the upstream (application) server. The error log entry, not the status code alone, identifies the failure mode.

## Reading error.log
| error.log message | Status | Meaning |
|---|---|---|
| `connect() failed (111: Connection refused) while connecting to upstream` | 502 | Nothing listening on the upstream address/port: app down, crashed, restarting, or wrong port. |
| `upstream prematurely closed connection while reading response header` | 502 | App accepted then dropped the connection: crash, OOM kill, worker timeout (gunicorn `--timeout`), keepalive mismatch. |
| `no live upstreams while connecting to upstream` | 502 | All servers in the `upstream` block were marked failed (`max_fails`/`fail_timeout`). |
| `upstream timed out (110: Connection timed out) while reading response header from upstream` | 504 | App too slow: exceeds `proxy_read_timeout` (default 60s); often DB slowness or thread pool exhaustion. |
| `connect() to unix:/run/app.sock failed (2: No such file or directory)` | 502 | Socket path missing (service not started). |
| `upstream sent too big header` | 502 | Increase `proxy_buffer_size`/`proxy_buffers`. |

## Diagnostics (read-only)
- `tail -n 200 /var/log/nginx/error.log` and correlate timestamps with access.log `$upstream_status`/`$upstream_response_time`.
- From the Nginx host: `curl -sv http://<upstream-host>:<port>/health`.
- Check the upstream process: `systemctl status <service>`, `docker ps`, `kubectl get pods`, app logs around the same timestamps.
- `nginx -T` to confirm the effective `proxy_pass`/upstream configuration.

## Remediation
- Refused: restart or fix the upstream service; correct `proxy_pass` port; ensure readiness before receiving traffic.
- Premature close: investigate upstream crashes (OOM, worker timeouts); align keepalive timeouts (upstream keepalive must be longer than Nginx's).
- Timeout (504): fix the slow dependency first; only then consider raising `proxy_read_timeout` temporarily.
- After config changes: `nginx -t` then `nginx -s reload` (graceful).

## Verification
Error log stops producing upstream errors; access log `$upstream_status` returns 2xx; synthetic health check succeeds.

## Symptom vs cause
502/504 are almost always symptoms of an upstream problem (crash, OOM, deploy, saturation). Treat Nginx as the messenger unless `nginx -t` fails or config recently changed.

## Rollback
Keep the previous config file; revert and `nginx -s reload`. A failed reload keeps the old config running.
