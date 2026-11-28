---
title: "Postmortem INC-2210: payment API retry storm after database lock contention"
technology: distributed-systems
category: cascading_failure
---
# Postmortem INC-2210 (synthetic): payment API retry storm

**Impact:** checkout 503s for 18 minutes across web and mobile.

**Chain of events:** a migration added an index without `CONCURRENTLY`, taking a lock on `payments` → payment-service queries waited → HikariCP pool (size 20) exhausted (`Connection is not available, request timed out after 30000ms`) → payment-service health checks timed out → gateway marked instances unhealthy and returned 503 → mobile clients retried 3x with no backoff and the gateway retried 2x, multiplying load ~9x.

**Root cause:** blocking DDL during peak traffic; amplified by layered retries without backoff or budget.

**Fix:** cancelled the migration (`pg_cancel_backend`), disabled gateway retries, enabled circuit breaker on payment-service client. Follow-ups: `CREATE INDEX CONCURRENTLY` policy, retry budget at one layer, readiness probe no longer checks the database.
