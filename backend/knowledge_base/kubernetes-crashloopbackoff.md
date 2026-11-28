---
title: Kubernetes CrashLoopBackOff and failing probes
technology: kubernetes
category: application_error
source_url: https://kubernetes.io/docs/tasks/debug/debug-application/debug-pods/
---
# Kubernetes CrashLoopBackOff

`CrashLoopBackOff` means a container repeatedly exits and the kubelet waits with exponential backoff (up to 5 minutes) before restarting it. It is a symptom; the exit reason explains the cause.

## Diagnostics
- `kubectl describe pod <pod>`: `Last State: Terminated` with `Reason` (`OOMKilled`, `Error`, `Completed`) and `Exit Code`.
- `kubectl logs <pod> --previous` for the crashed container's output.
- `kubectl get events --sort-by=.lastTimestamp` for probe failures, image pull errors, scheduling issues.

## Exit codes
- `1`/application specific: configuration error, missing env var/secret, failed migration, dependency unreachable at startup.
- `137`: SIGKILL — OOMKilled (memory limit) or killed after failing liveness probe/termination grace period.
- `143`: SIGTERM — graceful termination (often liveness probe failures or rollout).
- `ImagePullBackOff`/`ErrImagePull`: wrong image/tag or registry credentials (not a crash loop but similar symptom).

## Probe pitfalls
Liveness probes that call downstream dependencies or have too-short `timeoutSeconds`/`initialDelaySeconds` restart healthy-but-slow pods and can cause cascading restarts. Use `startupProbe` for slow starts and keep liveness checks local.

## Remediation
Fix the underlying exit cause; roll back a bad deployment with `kubectl rollout undo deployment/<name>`; adjust probes/limits.
