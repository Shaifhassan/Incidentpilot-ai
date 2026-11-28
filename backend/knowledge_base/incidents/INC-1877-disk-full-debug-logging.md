---
title: "Postmortem INC-1877: root volume full from DEBUG logging left enabled"
technology: linux
category: disk_capacity
---
# Postmortem INC-1877 (synthetic): root volume full from DEBUG logging

**Impact:** search-indexer and nginx on host `<app-host>` stopped writing; uploads failed with HTTP 500 for 25 minutes.

**Detection:** application logs `OSError: [Errno 28] No space left on device`; nginx `pwrite() ... failed (28: No space left on device)` while buffering request bodies.

**Root cause:** a hotfix enabled `LOG_LEVEL=DEBUG` and logrotate used `create` without signalling the process, so the rotated (deleted) file kept growing; `df -h` showed 100% while `du` reported 40% — space held by a deleted but open file (`lsof +L1`).

**Resolution:** `systemctl restart search-indexer` released 31 GB; logrotate switched to `copytruncate`; log level restored to INFO.

**Lessons:** alert at 80/90% disk; check for deleted-open files when `df` and `du` disagree.
