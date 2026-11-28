"""Lightweight in-process async job runner.

* bounded concurrency per job kind (asyncio.Semaphore), timeouts, cooperative cancellation;
* job bodies own their persisted state transitions (queued -> running -> terminal);
* NOT distributed or durable: jobs live in this process. Interrupted jobs are detected and marked at
  startup (see InvestigationService.recover_interrupted). The interface (submit/cancel/wait) allows a
  queue-backed implementation later.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

logger = logging.getLogger("incidentpilot.jobs")

JobBody = Callable[["JobHandle"], Awaitable[None]]


@dataclass(slots=True)
class JobHandle:
    key: str
    kind: str
    started: bool = False
    cancel_requested: bool = False
    shutdown_requested: bool = False
    task: asyncio.Task | None = field(default=None, repr=False)

    def is_cancelled(self) -> bool:
        return self.cancel_requested or self.shutdown_requested


class JobRunner:
    def __init__(self, concurrency: dict[str, int]) -> None:
        self._semaphores = {kind: asyncio.Semaphore(limit) for kind, limit in concurrency.items()}
        self._jobs: dict[str, JobHandle] = {}
        self._closing = False

    def submit(self, kind: str, key: str, body: JobBody, *, on_acquire: Callable[[], None] | None = None) -> JobHandle:
        if self._closing:
            raise RuntimeError("Job runner is shutting down")
        if key in self._jobs:
            return self._jobs[key]
        handle = JobHandle(key=key, kind=kind)
        semaphore = self._semaphores[kind]

        async def _run() -> None:
            try:
                async with semaphore:
                    handle.started = True
                    if on_acquire:
                        on_acquire()
                    await body(handle)
            except asyncio.CancelledError:
                logger.info("job_cancelled_before_handling", extra={"job": key})
            except Exception:  # bodies handle their own failures; this is a last resort
                logger.exception("job_crashed", extra={"job": key})
            finally:
                self._jobs.pop(key, None)

        handle.task = asyncio.create_task(_run(), name=f"{kind}:{key}")
        self._jobs[key] = handle
        return handle

    def get(self, key: str) -> JobHandle | None:
        return self._jobs.get(key)

    def cancel(self, key: str) -> bool:
        handle = self._jobs.get(key)
        if handle is None:
            return False
        handle.cancel_requested = True
        if handle.task and not handle.task.done():
            handle.task.cancel()
        return True

    async def wait(self, key: str, timeout: float | None = None) -> None:
        handle = self._jobs.get(key)
        if handle and handle.task:
            await asyncio.wait_for(asyncio.shield(handle.task), timeout=timeout)

    async def wait_all(self, timeout: float | None = None) -> None:
        tasks = [h.task for h in self._jobs.values() if h.task]
        if tasks:
            await asyncio.wait(tasks, timeout=timeout)

    def active(self, kind: str | None = None) -> int:
        return sum(1 for h in self._jobs.values() if kind is None or h.kind == kind)

    async def shutdown(self, timeout: float = 10.0) -> None:
        self._closing = True
        for handle in list(self._jobs.values()):
            handle.shutdown_requested = True
            if handle.task and not handle.task.done():
                handle.task.cancel()
        await self.wait_all(timeout)
