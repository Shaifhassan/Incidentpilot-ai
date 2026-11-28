---
title: Oracle Net listener and TNS connection errors (ORA-12541, ORA-12514, ORA-12505, ORA-12170)
technology: oracle
category: database_connectivity
source_url: https://docs.oracle.com/en/database/oracle/oracle-database/19/netag/troubleshooting-oracle-net-services.html
product_version: 19c
---
# Oracle Net listener and TNS connection errors

Curated troubleshooting summary for client connection failures to Oracle Database.

## ORA-12541: TNS:no listener
**Meaning:** the client reached the host but nothing is listening on the target port (default 1521).
**Common causes:**
- The listener process is not running (host reboot, patching, crash, someone ran `lsnrctl stop`).
- The listener listens on a different host/IP or port than the client connect descriptor (`listener.ora` vs `tnsnames.ora` / JDBC URL mismatch).
- A firewall or security group returns a TCP reset for the port.
**Diagnostics (read-only):**
- On the DB host: `lsnrctl status` (or `lsnrctl status <listener_name>`); check `ps -ef | grep tnslsnr`.
- `ss -ltnp | grep 1521` to confirm a socket is bound.
- From the client: `tnsping <alias>` and `nc -vz <db-host> 1521`.
- Listener log: `$ORACLE_BASE/diag/tnslsnr/<host>/<listener>/trace/listener.log`.
**Remediation:** start the listener with `lsnrctl start` as the oracle OS user; ensure it is started automatically (systemd unit, Oracle Restart `srvctl start listener`, or Grid Infrastructure). Correct host/port mismatches.
**Verification:** `lsnrctl status` shows `Instance "<SID>", status READY`; application connection pool recovers; ORA-12541 disappears from application logs.

## ORA-12514: TNS:listener does not currently know of service requested in connect descriptor
The listener is up but the database service is not registered.
- The instance is down or still starting; dynamic registration (LREG) has not happened yet.
- Wrong `SERVICE_NAME` in the connect string (e.g. using SID as service name, PDB name typo).
- `LOCAL_LISTENER` parameter points to a different listener address.
Diagnostics: `lsnrctl services`, `SELECT name FROM v$services;`, `SHOW PARAMETER local_listener`.
Fix: start/open the instance or PDB (`ALTER PLUGGABLE DATABASE <pdb> OPEN`), correct the service name, or run `ALTER SYSTEM REGISTER;`.

## ORA-12505: TNS:listener does not currently know of SID given in connect descriptor
Same family as ORA-12514 but for SID-style descriptors (`jdbc:oracle:thin:@host:1521:SID`). Prefer service names (`@//host:1521/service`).

## ORA-12170 / TNS-12535: Connect timeout occurred
Network path problem rather than listener state: packets are dropped (firewall, routing, overloaded host, DNS resolving to an unreachable address). Compare with ORA-12541, which is an immediate refusal.

## ORA-12519 / ORA-12520: no appropriate service handler found
The instance reached `PROCESSES`/`SESSIONS` limits, often due to connection leaks or pool misconfiguration. Check `SELECT resource_name, current_utilization, max_utilization, limit_value FROM v$resource_limit WHERE resource_name IN ('processes','sessions');`.

## Distinguishing symptoms from causes
Applications typically surface these as connection-pool errors (HikariCP "Connection is not available", UCP "Unable to get a connection"), HTTP 500/503 at the API, and growing request latency. The ORA/TNS code identifies the layer that failed; the root cause is usually listener lifecycle (not restarted after maintenance), a configuration mismatch, or resource limits.

## Risks and rollback
Starting a listener is low risk. Changing `listener.ora` requires `lsnrctl reload` and can drop new connections briefly; keep a copy of the previous file to roll back.
