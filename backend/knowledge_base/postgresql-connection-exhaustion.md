---
title: PostgreSQL connection exhaustion (FATAL sorry, too many clients already)
technology: postgresql
category: database_connectivity
source_url: https://www.postgresql.org/docs/current/runtime-config-connection.html
product_version: "16"
---
# PostgreSQL connection exhaustion

## Errors
- `FATAL: sorry, too many clients already` (SQLSTATE 53300) — `max_connections` reached.
- `FATAL: remaining connection slots are reserved for non-replication superuser connections`.
- Pooler variants: PgBouncer `no more connections allowed (max_client_conn)`, Supabase/Neon pooler limits.

## Causes
- Each application instance opens its own pool; `instances × pool size` exceeds `max_connections` after scaling out.
- Connection leaks (connections not returned to the pool), long idle-in-transaction sessions.
- Serverless functions opening a connection per invocation without a pooler.

## Diagnostics
```sql
SELECT state, count(*) FROM pg_stat_activity GROUP BY state;
SELECT pid, usename, application_name, state, now() - xact_start AS xact_age, left(query, 80)
FROM pg_stat_activity WHERE state <> 'idle' ORDER BY xact_age DESC NULLS LAST LIMIT 20;
SHOW max_connections;
```
Look for many `idle in transaction` sessions (leaks) or one application name dominating.

## Remediation
- Put a transaction-mode pooler (PgBouncer, Supabase pooler on port 6543) in front; disable prepared statement caching in drivers when using transaction pooling.
- Right-size pools: total pool sizes across instances < `max_connections` minus reserved slots.
- Set `idle_in_transaction_session_timeout` and fix leaks.
- Terminate stuck sessions carefully: `SELECT pg_terminate_backend(<pid>);` (rolls back their work).

## Verification
Connection count stable below limit; no new SQLSTATE 53300 errors; application pool wait time normal.
