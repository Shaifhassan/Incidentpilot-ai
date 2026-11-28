---
title: Linux disk space and inode exhaustion (ENOSPC, No space left on device)
technology: linux
category: disk_capacity
source_url: https://man7.org/linux/man-pages/man1/df.1.html
---
# Linux disk space and inode exhaustion

## Symptoms
- Applications log `No space left on device` / `ENOSPC` / `errno 28`; databases refuse writes (PostgreSQL `could not extend file`, MySQL `Errcode: 28`), log shipping stops, package managers fail.
- Services may crash on startup because PID/lock files cannot be written.

## Three different root causes behind ENOSPC
1. **Blocks exhausted**: `df -h` shows 100% use on the filesystem.
2. **Inodes exhausted**: `df -h` shows free space but `df -i` shows 100% IUse% — millions of tiny files (session files, cache shards, mail queue, container layers).
3. **Deleted but still open files**: space is not released because a process holds the file open (rotated logs without `copytruncate`/reopen). `df` shows full while `du` totals much less. Find with `lsof +L1` or `find /proc/*/fd -lname '*(deleted)'`.

## Diagnostics (read-only)
- `df -h` and `df -i` for the affected mount.
- `du -xh --max-depth=1 /var | sort -h` to locate large directories (stay on one filesystem with `-x`).
- `journalctl --disk-usage`; `docker system df` for container images/volumes/build cache.
- `ls -la /var/log` for runaway logs; check log levels (DEBUG left enabled).

## Remediation
- Logs: compress/delete old rotated logs; `journalctl --vacuum-size=500M`; fix logrotate (`size`, `rotate`, `compress`, `postrotate` reload).
- Docker: `docker image prune`, `docker builder prune` (review before deleting volumes).
- Deleted-open files: restart or signal the holding process (e.g. `systemctl reload <svc>`), or truncate via `: > /proc/<pid>/fd/<n>`.
- Inodes: delete the small-file directory contents with `find <dir> -type f -mtime +7 -delete`.
- Capacity: extend the volume/LVM (`lvextend -r`) when growth is legitimate.

## Verification
`df -h`/`df -i` below thresholds; application writes succeed; alerting at 80/90% configured.

## Risks
Deleting the wrong files (database WAL, active data) causes data loss. Never delete database files to free space; move archives off-host instead. Snapshot first if unsure.
