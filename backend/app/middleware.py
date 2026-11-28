"""Pure-ASGI middleware: request ids, structured access logs, request timeouts, security headers."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
import uuid

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.context import request_id_var, user_id_var
from app.core.errors import error_body

logger = logging.getLogger("incidentpilot.http")
_VALID_RID = re.compile(r"^[A-Za-z0-9._\-]{8,64}$")


class RequestContextMiddleware:
    def __init__(self, app: ASGIApp, timeout_seconds: float = 60.0) -> None:
        self.app = app
        self.timeout = timeout_seconds

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        incoming = dict(scope.get("headers") or []).get(b"x-request-id", b"").decode("latin-1")
        rid = incoming if _VALID_RID.match(incoming) else uuid.uuid4().hex
        rid_token = request_id_var.set(rid)
        uid_token = user_id_var.set(None)
        state = {"status": 500, "started": False}
        path = scope.get("path", "")
        streaming = path.endswith("/events")

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                state["started"] = True
                state["status"] = message["status"]
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = rid
                headers.setdefault("X-Content-Type-Options", "nosniff")
                headers.setdefault("Referrer-Policy", "no-referrer")
            await send(message)

        started = time.perf_counter()
        try:
            if streaming:
                await self.app(scope, receive, send_wrapper)
            else:
                async with asyncio.timeout(self.timeout):
                    await self.app(scope, receive, send_wrapper)
        except TimeoutError:
            if not state["started"]:
                body = json.dumps(error_body("request_timeout", "The request took too long")).encode()
                await send_wrapper({"type": "http.response.start", "status": 504,
                                    "headers": [(b"content-type", b"application/json")]})
                await send({"type": "http.response.body", "body": body})
            state["status"] = 504
        finally:
            logger.info(
                "request",
                extra={"method": scope.get("method"), "path": path, "status": state["status"],
                       "duration_ms": int((time.perf_counter() - started) * 1000)},
            )
            user_id_var.reset(uid_token)
            request_id_var.reset(rid_token)
