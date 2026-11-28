---
title: java.lang.OutOfMemoryError variants and JVM memory in containers
technology: java
category: resource_exhaustion
source_url: https://docs.oracle.com/en/java/javase/21/troubleshoot/troubleshooting-memory-leaks.html
product_version: "21"
---
# java.lang.OutOfMemoryError

| Message | Meaning | Typical fix |
|---|---|---|
| `Java heap space` | Heap full after GC | Increase heap or fix leak/retention; analyse heap dump |
| `GC overhead limit exceeded` | >98% time in GC recovering <2% heap | Same as heap space; usually a leak |
| `Metaspace` | Too many loaded classes (dynamic proxies, redeploys) | Raise `MaxMetaspaceSize`, fix classloader leaks |
| `unable to create native thread` | OS thread/process limit or native memory exhausted | Reduce threads, raise `ulimit -u`/pids limit, check container memory |
| `Direct buffer memory` | NIO direct buffers exceed `MaxDirectMemorySize` | Tune Netty/NIO buffers or limit |

## JVM vs container kill
An OutOfMemoryError is thrown *inside* the JVM (process keeps running, often in a broken state). A container OOM kill (exit code 137, `OOMKilled`) happens when total process memory (heap + metaspace + threads + direct memory + native) exceeds the cgroup limit; no Java exception is logged. If you see exit 137 without OutOfMemoryError, the JVM heap is probably sized too close to the container limit.

## Diagnostics
- Enable `-XX:+HeapDumpOnOutOfMemoryError -XX:HeapDumpPath=/dumps` and analyse with Eclipse MAT.
- `jcmd <pid> GC.heap_info`, `jcmd <pid> VM.native_memory summary` (requires `-XX:NativeMemoryTracking=summary`).
- GC logs: `-Xlog:gc*:file=/logs/gc.log`.

## Container sizing guidance
Use `-XX:MaxRAMPercentage=70..75` so heap scales with the container limit and leaves headroom for non-heap memory.
