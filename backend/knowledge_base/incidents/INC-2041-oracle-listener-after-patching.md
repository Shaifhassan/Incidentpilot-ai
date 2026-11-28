---
title: "Postmortem INC-2041: Oracle listener not restarted after OS patching"
technology: oracle
category: database_connectivity
---
# Postmortem INC-2041 (synthetic): Oracle listener not restarted after OS patching

**Impact:** billing-service unable to create invoices for 47 minutes; HTTP 500 rate 38%.

**Timeline (UTC):** 02:00 monthly OS patch window reboots db host `<db-host>` · 02:09 host back, database instance auto-started by systemd unit · 02:10 application pool logs `ORA-12541: TNS:no listener` · 02:52 on-call runs `lsnrctl status` → `TNS-12541`/`Linux Error: 111: Connection refused` · 02:55 `lsnrctl start` · 02:57 recovery confirmed.

**Root cause:** the systemd unit `oracle-db.service` started the instance with `dbstart` but `$ORACLE_HOME_LISTNER` was not set, so the listener was skipped. The application only reported connection-pool timeouts at first, which delayed diagnosis.

**Contributing factors:** no synthetic `tnsping` check; alert keyed only on HTTP 5xx.

**Actions:** fix the unit file to run `lsnrctl start` before `dbstart`; add listener port monitor on 1521; post-patch checklist includes `lsnrctl status` and `lsnrctl services`.
