"""Regenerate the synthetic incident scenarios in sample_incidents/ (deterministic output).

Usage: uv run python scripts/generate_sample_incidents.py
All hostnames, IPs, credentials and identifiers are fictional. Some logs deliberately contain fake
secrets to exercise redaction.
"""

from __future__ import annotations

from pathlib import Path

BASE = Path(__file__).resolve().parents[1] / "sample_incidents"


def write(path: str, text: str) -> None:
    target = BASE / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8", newline="\n")


def oracle() -> None:
    write("oracle_connection/description.md",
          "Since about 06:10 UTC the orders-api cannot create orders. Users get HTTP 500 on checkout.\n"
          "The DB host db-prod-02 was patched and rebooted overnight. Attached are the orders-api log and the\n"
          "output of tnsping from the app server. The database team says the instance is up.\n")
    lines = ["2026-11-27T06:09:58.120Z INFO  [main] o.s.b.StartupInfoLogger : orders-api 4.2.1 running"]
    for i in range(40):
        s = 10 + i
        ts = f"2026-11-27T06:{10 + s // 60:02d}:{s % 60:02d}"
        lines.append(f"{ts}.{i:03d}Z WARN  [http-nio-8080-exec-{i % 12}] com.zaxxer.hikari.pool.PoolBase : HikariPool-1 - "
                     f"Failed to validate connection oracle.jdbc.driver.T4CConnection@{i:x}a1 (IO Error: Got minus one from a read call)")
        lines.append(f"{ts}.{i + 500:03d}Z ERROR [http-nio-8080-exec-{i % 12}] c.e.orders.OrderController : create order failed: "
                     "java.sql.SQLRecoverableException: Listener refused the connection with the following error: ORA-12541, "
                     f"TNS:no listener (CONNECTION_ID=Qk{i}xZ==) url=jdbc:oracle:thin:orders_app/Orders#2026@db-prod-02:1521/ORDERSPDB")
    lines.append("2026-11-27T06:11:02.004Z ERROR [http-nio-8080-exec-3] o.a.c.c.C.[dispatcherServlet] : Servlet.service() threw "
                 "exception: org.springframework.jdbc.CannotGetJdbcConnectionException: Failed to obtain JDBC Connection; nested "
                 "exception is java.sql.SQLTransientConnectionException: HikariPool-1 - Connection is not available, request "
                 "timed out after 30000ms.")
    write("oracle_connection/orders-api.log", "\n".join(lines) + "\n")
    write("oracle_connection/tnsping.txt",
          "TNS Ping Utility for Linux: Version 19.0.0.0.0 - Production on 27-NOV-2026 06:30:11\n"
          "Used TNSNAMES adapter to resolve the alias\n"
          "Attempting to contact (DESCRIPTION = (ADDRESS = (PROTOCOL = TCP)(HOST = db-prod-02)(PORT = 1521)) "
          "(CONNECT_DATA = (SERVICE_NAME = ORDERSPDB)))\nTNS-12541: TNS:no listener\n")


def docker_oom() -> None:
    write("docker_oom/description.md",
          "The report-worker container keeps restarting every few minutes since this morning's release (v2.8.0).\n"
          "Users see 'report generation failed'. The Nginx in front of the internal API also logs some 502s.\n"
          "Attached: docker inspect excerpt, docker events and the kernel log from the host.\n")
    write("docker_oom/docker-inspect.json", """{
  "Name": "/report-worker",
  "RestartCount": 14,
  "State": {"Status": "restarting", "OOMKilled": true, "ExitCode": 137, "FinishedAt": "2026-11-27T09:42:17Z"},
  "HostConfig": {"Memory": 536870912, "MemorySwap": 536870912, "RestartPolicy": {"Name": "always"}},
  "Config": {"Image": "registry.example.com/report-worker:2.8.0",
             "Env": ["JAVA_OPTS=-Xms256m -Xmx768m", "REPORT_BATCH_SIZE=5000", "DB_PASSWORD=Sup3rS3cret!"]}
}
""")
    events = []
    for i in range(14):
        minute = 2 + i * 3
        hh, mm = (9, minute) if minute < 60 else (10, minute - 60)
        prefix = f"2026-11-27T{hh:02d}:{mm:02d}"
        events.append(f"{prefix}:11.000000000Z container oom 4f2a9c1b (image=registry.example.com/report-worker:2.8.0, name=report-worker)")
        events.append(f"{prefix}:11.200000000Z container die 4f2a9c1b (exitCode=137, image=registry.example.com/report-worker:2.8.0, name=report-worker)")
        events.append(f"{prefix}:12.000000000Z container start 4f2a9c1b (image=registry.example.com/report-worker:2.8.0, name=report-worker)")
    write("docker_oom/docker-events.log", "\n".join(events) + "\n")
    dmesg = []
    for i in range(10):
        ts = f"[Thu Nov 27 09:{2 + i * 3:02d}:11 2026]"
        dmesg.append(f"{ts} java invoked oom-killer: gfp_mask=0xcc0(GFP_KERNEL), order=0, oom_score_adj=0")
        dmesg.append(f"{ts} memory: usage 524288kB, limit 524288kB, failcnt {1200 + i * 37}")
        dmesg.append(f"{ts} Memory cgroup out of memory: Killed process {4100 + i} (java) total-vm:3512340kB, "
                     "anon-rss:519876kB, file-rss:2100kB, shmem-rss:0kB, UID:1000 pgtables:1400kB oom_score_adj:0")
    write("docker_oom/dmesg.log", "\n".join(dmesg) + "\n")


def nginx() -> None:
    write("nginx_gateway/description.md",
          "Customers get 502 Bad Gateway on https://shop.example.com/api/* since 14:05. Static pages load fine.\n"
          "We deployed catalog-service at 14:03. Attached are the nginx error log and a snippet of the nginx config.\n")
    lines = []
    for i in range(60):
        lines.append(f"2026/11/27 14:{5 + i // 10:02d}:{(i * 7) % 60:02d} [error] 2817#2817: *{90000 + i} connect() failed "
                     f"(111: Connection refused) while connecting to upstream, client: 203.0.113.{i % 200}, server: "
                     f"shop.example.com, request: \"GET /api/catalog/items?page={i % 5} HTTP/2.0\", upstream: "
                     f"\"http://10.0.3.21:8081/api/catalog/items?page={i % 5}\", host: \"shop.example.com\"")
    lines.append("2026/11/27 14:11:40 [error] 2817#2817: *90100 no live upstreams while connecting to upstream, client: "
                 "203.0.113.9, server: shop.example.com, request: \"GET /api/catalog/items HTTP/2.0\", upstream: "
                 "\"http://catalog_backend/api/catalog/items\", host: \"shop.example.com\"")
    write("nginx_gateway/nginx-error.log", "\n".join(lines) + "\n")
    write("nginx_gateway/nginx.conf.txt", """upstream catalog_backend {
    server 10.0.3.21:8081 max_fails=3 fail_timeout=10s;
}
server {
    listen 443 ssl http2;
    server_name shop.example.com;
    location /api/ { proxy_pass http://catalog_backend; proxy_read_timeout 60s; }
    location / { root /var/www/shop; }
}
# catalog-service 3.0 release notes: default HTTP port changed from 8081 to 8080
""")


def disk() -> None:
    write("linux_disk_exhaustion/description.md",
          "The invoice-generator on app-host-07 started failing at 03:40 and PostgreSQL on the same host\n"
          "logs write errors. Nothing was deployed. Attached: application log and output of df -h / df -i / du.\n")
    lines = [f"2026-11-27 03:{40 + i // 6:02d}:{(i * 11) % 60:02d},{i:03d} ERROR invoice_generator.writer: failed to write "
             f"/var/lib/invoices/tmp/inv-{7000 + i}.pdf: OSError: [Errno 28] No space left on device" for i in range(30)]
    lines.append('2026-11-27 03:44:02.118 UTC [1742] PANIC:  could not write to file "pg_wal/xlogtemp.1742": No space left on device')
    lines.append("2026-11-27 03:44:02.120 UTC [1201] LOG:  WAL writer process (PID 1742) was terminated by signal 6: Aborted")
    write("linux_disk_exhaustion/app.log", "\n".join(lines) + "\n")
    write("linux_disk_exhaustion/disk-usage.txt", """$ df -h /
Filesystem      Size  Used Avail Use% Mounted on
/dev/nvme0n1p1   50G   50G     0 100% /
$ df -i /
Filesystem      Inodes  IUsed   IFree IUse% Mounted on
/dev/nvme0n1p1 3276800 412331 2864469   13% /
$ sudo du -xh --max-depth=1 /var | sort -h | tail -4
1.2G    /var/cache
2.1G    /var/lib
38G     /var/log
42G     /var
$ ls -lh /var/log/invoice-generator/
-rw-r--r-- 1 app app  37G Nov 27 03:39 debug.log
""")


def cascading() -> None:
    write("cascading_failure/description.md",
          "Checkout is returning 503 from the API gateway for many users since 18:02. payment-service,\n"
          "order-service and the gateway all show errors. Attached are logs from the services and the payments DB.\n"
          "A database maintenance job for the payments DB was scheduled at 18:00.\n")
    write("cascading_failure/payments-db.log", """2026-11-27 18:00:03.511 UTC [8812] LOG:  statement: ALTER TABLE payments ADD COLUMN risk_score numeric DEFAULT 0;
2026-11-27 18:00:33.902 UTC [9120] LOG:  process 9120 still waiting for RowExclusiveLock on relation 16421 of database 16384 after 30000.112 ms
2026-11-27 18:00:33.902 UTC [9120] DETAIL:  Process holding the lock: 8812. Wait queue: 9120, 9121, 9122, 9125, 9131.
2026-11-27 18:01:12.044 UTC [9188] LOG:  process 9188 still waiting for RowExclusiveLock on relation 16421 of database 16384 after 30001.734 ms
2026-11-27 18:07:41.300 UTC [8812] LOG:  duration: 457789.201 ms  statement: ALTER TABLE payments ADD COLUMN risk_score numeric DEFAULT 0;
""")
    pay = [f"2026-11-27T18:{1 + i // 8:02d}:{(i * 7) % 60:02d}.100Z ERROR [payment-service] HikariPool-1 - Connection is not "
           f"available, request timed out after 30000ms (total=20, active=20, idle=0, waiting={30 + i * 4})" for i in range(25)]
    pay.append("2026-11-27T18:02:40.000Z WARN  [payment-service] readiness probe /health/ready failed: database check timed out after 5s")
    write("cascading_failure/payment-service.log", "\n".join(pay) + "\n")
    gw = [f"2026-11-27T18:{2 + i // 10:02d}:{(i * 5) % 60:02d}.000Z gateway route=/checkout upstream=payment-service "
          f"status=503 retry_attempt={i % 3 + 1}/3 latency_ms={30010 + i}" for i in range(30)]
    gw.append("2026-11-27T18:03:30.000Z gateway circuit_breaker payment-service state=OPEN failure_rate=87%")
    write("cascading_failure/api-gateway.log", "\n".join(gw) + "\n")
    order = [f"2026-11-27T18:0{2 + i // 5}:{(i * 9) % 60:02d}.000Z ERROR [order-service] PaymentClient call failed: "
             f"java.net.SocketTimeoutException: Read timed out (retrying {i % 3 + 1}/3)" for i in range(15)]
    write("cascading_failure/order-service.log", "\n".join(order) + "\n")


def insufficient() -> None:
    write("insufficient_evidence/description.md",
          'Users say the dashboard is "sometimes slow" this week. No errors that we know of. Can you tell us why?\n')


if __name__ == "__main__":
    for fn in (oracle, docker_oom, nginx, disk, cascading, insufficient):
        fn()
    print(f"wrote scenarios to {BASE}")
