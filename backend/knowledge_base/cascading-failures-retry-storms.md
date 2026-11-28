---
title: Cascading failures, retry storms and resource exhaustion in microservices
technology: distributed-systems
category: cascading_failure
source_url: https://sre.google/sre-book/addressing-cascading-failures/
---
# Cascading failures and retry storms

A cascading failure is a failure that grows because the system's reaction to the original problem amplifies it. Typical chain:

1. A dependency slows down (database lock contention, GC pauses, a slow third-party API).
2. Callers hold threads/connections longer → **thread pool or connection pool exhaustion** (HikariCP `Connection is not available, request timed out after 30000ms`, Tomcat `maxThreads` reached).
3. Health checks time out → instances are removed or restarted → remaining instances take more load.
4. Clients and gateways **retry** (often multiplied across layers) → load multiplies (retry storm).
5. Gateways return 503/504; queues grow; eventually unrelated services sharing the dependency fail too.

## How to find the first failure
- Order events by timestamp across services; the earliest *latency increase* (not the earliest error) usually points to the origin.
- Look for saturation metrics: DB active connections at max, thread pool active = max, queue depth growth, CPU steal, GC time.
- Gateway 503/504 and circuit-breaker OPEN logs are symptoms downstream of the origin.

## Immediate mitigation
- Shed load: rate-limit at the edge, disable non-critical features, return cached/degraded responses.
- Stop the amplification: reduce or disable retries, open circuit breakers manually, scale out *only if* the bottleneck is not the shared dependency.
- Relieve the origin: kill long-running queries, fail over, add capacity to the dependency.

## Durable fixes
- Timeouts at every hop, shorter than the caller's timeout (deadline propagation).
- Retries with exponential backoff, jitter and a retry budget; retry only idempotent operations; retry at one layer only.
- Circuit breakers and bulkheads (separate pools per dependency) so one slow dependency cannot consume all threads.
- Health checks that do not depend on downstream dependencies (liveness vs readiness).
- Load tests that include dependency slowness.

## Verification
Latency and error rates return to baseline; pools no longer saturated; retry rate back to normal; circuit breakers closed.
