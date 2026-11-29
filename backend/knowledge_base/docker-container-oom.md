---
title: Docker and Kubernetes container out-of-memory kills (exit code 137, OOMKilled)
technology: docker
category: resource_exhaustion
source_url: https://docs.docker.com/engine/containers/resource_constraints/
---

# Container out-of-memory kills (exit code 137 / OOMKilled)

## What exit code 137 means

137 = 128 + 9: the process received SIGKILL. In containers this is most often the kernel OOM killer acting on the container's cgroup memory limit, but a manual `docker kill`/`kill -9` or an orchestrator force-stop also produces 137. Always confirm with OOM evidence.

## Evidence to collect (read-only)

- `docker inspect <container> --format '{{.State.OOMKilled}} {{.State.ExitCode}}'` → `true 137` confirms a memory-limit kill.
- `docker events --filter event=oom` and `docker stats --no-stream` for current usage versus limit.
- Kubernetes: `kubectl describe pod <pod>` shows `Last State: Terminated, Reason: OOMKilled, Exit Code: 137`; `kubectl top pod`.
- Host kernel log: `dmesg -T | grep -i -E "oom|killed process"` → lines such as `Memory cgroup out of memory: Killed process 4321 (java)`.
- cgroup v2 counters: `/sys/fs/cgroup/<path>/memory.events` (`oom_kill` count) and `memory.max`.

## Common causes

1. **Limit too low for the workload** (traffic growth, larger batch size, new feature).
2. **Runtime not container-aware or misconfigured**: JVM `-Xmx` larger than the container limit, or heap + metaspace + thread stacks + direct buffers exceeding it. Use `-XX:MaxRAMPercentage=75` instead of fixed `-Xmx` on modern JVMs; Node.js `--max-old-space-size`; Python workers multiplied by process count.
3. **Memory leak**: steady growth until kill, then restart loop (sawtooth pattern in metrics).
4. **Burst allocations**: large file uploads/parsing, unbounded caches, loading whole result sets.

## Remediation options

- Short term: raise the memory limit (`docker update --memory 2g --memory-swap 2g <container>`, or Kubernetes `resources.limits.memory`) and restart; reduce concurrency/worker count.
- Align runtime limits with the cgroup limit (JVM MaxRAMPercentage, Node max-old-space-size).
- Fix leaks: capture heap dumps before the kill (`-XX:+HeapDumpOnOutOfMemoryError`), profile allocations.
- Add memory requests equal to realistic usage so the scheduler places pods correctly.

## Verification

No new `OOMKilled`/`oom_kill` increments; memory stays below ~80% of the limit under peak load; restart count stops increasing.

## Risks and rollback

Raising limits can overcommit the node and trigger node-level OOM or evictions of other workloads; check node allocatable memory first. Roll back by restoring the previous limit/deployment revision (`kubectl rollout undo`).

## Symptom vs cause

Clients see connection resets, HTTP 502/503 from proxies, and restarts (`CrashLoopBackOff` in Kubernetes). These are symptoms; the cause is the memory pressure inside the container.
