"""Deliver approved reports to generic and Slack incoming webhooks."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import re
import time
import uuid
from typing import TYPE_CHECKING, Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import APP_VERSION
from app.core.errors import ConflictError, ValidationFailedError
from app.core.timeutil import utcnow
from app.models import User, WebhookConfig, WebhookDelivery
from app.models.enums import DeliveryStatus
from app.repositories.resources import owned_investigation, owned_webhook, paginate
from app.schemas.api import (
    WebhookCreate,
    WebhookDeliveryOut,
    WebhookOut,
    WebhookPatch,
    WebhookSendOut,
)
from app.schemas.report import IncidentReport
from app.services.webhook_security import UnsafeDestinationError, check_url_shape, resolve_destination

if TYPE_CHECKING:
    from app.container import Container

RETRYABLE = {408, 425, 429, 500, 502, 503, 504}
SLACK_URL = re.compile(r"(https://hooks\.slack(?:-gov)?\.com)/services/(?:[A-Za-z0-9_-]+/){2}[A-Za-z0-9_-]+")


def webhook_out(row: WebhookConfig) -> WebhookOut:
    return WebhookOut(id=row.id, name=row.name, url=row.url, kind=row.kind, enabled=row.enabled,
                      has_signing_secret=bool(row.encrypted_secret), created_at=row.created_at,
                      updated_at=row.updated_at)


def sign(secret: str, timestamp: str, body: bytes) -> str:
    mac = hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256)
    return "sha256=" + mac.hexdigest()


def report_payload(event_id: str, report: IncidentReport) -> dict[str, Any]:
    top = report.probable_causes[0] if report.probable_causes else None
    return {
        "event_type": "investigation.report",
        "event_id": event_id,
        "investigation_id": report.investigation_id,
        "title": report.title,
        "severity": report.severity.value,
        "summary": report.summary,
        "probable_root_cause": (
            {"title": top.title, "description": top.description, "likelihood": top.likelihood} if top else None
        ),
        "remediation": [s.model_dump(mode="json") for s in report.remediation_steps],
        "verification": [s.model_dump(mode="json") for s in report.verification_steps],
        "citations": [c.model_dump(mode="json") for c in report.citations],
        "evidence_sufficiency": report.evidence_sufficiency.status,
        "timestamp": utcnow().isoformat(),
    }


def build_test_payload(event_id: str) -> dict[str, Any]:
    return {
        "event_type": "webhook.test",
        "event_id": event_id,
        "investigation_id": None,
        "title": "IncidentPilot webhook test",
        "severity": "low",
        "summary": "This is a test delivery from IncidentPilot AI.",
        "probable_root_cause": None,
        "remediation": [],
        "verification": [],
        "citations": [],
        "timestamp": utcnow().isoformat(),
    }


def slack_payload(event_type: str, payload: dict[str, Any]) -> dict[str, Any]:
    if event_type == "webhook.test":
        text = payload["summary"]
    else:
        lines = [
            f"IncidentPilot AI | {payload['title'][:250]}",
            f"Severity: {payload['severity']}",
            f"Investigation: {payload['investigation_id']}",
            payload["summary"][:2500],
        ]
        if cause := payload["probable_root_cause"]:
            lines.append(f"Probable root cause: {cause['title'][:250]} — {cause['description'][:700]}")
        text = "\n".join(lines)
    return {
        "text": text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"),
        "mrkdwn": False,
        "unfurl_links": False,
        "unfurl_media": False,
    }


class WebhookService:
    def __init__(self, container: Container) -> None:
        self.c = container
        self.settings = container.settings

    async def _validate_url(self, url: str) -> None:
        check_url_shape(url, allow_http=self.settings.webhook_allow_http)
        await resolve_destination(url, allow_http=self.settings.webhook_allow_http,
                                  allow_private=self.settings.webhook_allow_private_destinations,
                                  resolver=self.c.dns_resolver)

    # ------------------------------------------------------------------- CRUD
    async def create(self, session: AsyncSession, user: User, body: WebhookCreate) -> WebhookOut:
        row = WebhookConfig(
            user_id=user.id, name=body.name.strip(), kind=body.kind, enabled=body.enabled,
        )
        if body.kind == "slack" and body.signing_secret:
            raise ValidationFailedError("Signing secrets are only supported for generic webhooks")
        await self._set_url(row, str(body.url))
        if body.signing_secret:
            row.encrypted_secret = self.c.secret_box.encrypt(body.signing_secret)
        session.add(row)
        await session.flush()
        return webhook_out(row)

    async def list(self, session: AsyncSession, user: User, limit: int, offset: int) -> tuple[list[WebhookOut], int]:
        stmt = select(WebhookConfig).where(WebhookConfig.user_id == user.id).order_by(
            WebhookConfig.created_at.desc(), WebhookConfig.id
        )
        rows, total = await paginate(session, stmt, limit, offset)
        return [webhook_out(r) for r in rows], total

    async def patch(self, session: AsyncSession, user: User, webhook_id: uuid.UUID, body: WebhookPatch) -> WebhookOut:
        row = await owned_webhook(session, user.id, webhook_id)
        data = body.model_dump(exclude_unset=True)
        if row.kind == "slack" and body.signing_secret:
            raise ValidationFailedError("Signing secrets are only supported for generic webhooks")
        if body.url is not None:
            await self._set_url(row, str(body.url))
        if data.get("name") is not None:
            row.name = data["name"].strip()
        if data.get("enabled") is not None:
            row.enabled = bool(data["enabled"])
        if "signing_secret" in data:
            secret = data["signing_secret"]
            row.encrypted_secret = self.c.secret_box.encrypt(secret) if secret else None
        row.updated_at = utcnow()
        await session.flush()
        return webhook_out(row)

    async def _set_url(self, row: WebhookConfig, url: str) -> None:
        if len(url) > 2048:
            raise ValidationFailedError("Webhook URL is too long")
        match = SLACK_URL.fullmatch(url) if row.kind == "slack" else None
        if row.kind == "slack" and not match:
            raise UnsafeDestinationError("Use an HTTPS Slack incoming webhook URL")
        await self._validate_url(url)
        row.url = match[1] if match else url
        row.encrypted_url = self.c.secret_box.encrypt(url) if match else None

    async def delete(self, session: AsyncSession, user: User, webhook_id: uuid.UUID) -> None:
        row = await owned_webhook(session, user.id, webhook_id)
        await session.delete(row)
        await session.flush()

    async def deliveries(self, session: AsyncSession, user: User, webhook_id: uuid.UUID, limit: int, offset: int
                         ) -> tuple[list[WebhookDeliveryOut], int]:
        await owned_webhook(session, user.id, webhook_id)
        stmt = select(WebhookDelivery).where(WebhookDelivery.webhook_id == webhook_id).order_by(
            WebhookDelivery.attempted_at.desc(), WebhookDelivery.id
        )
        rows, total = await paginate(session, stmt, limit, offset)
        return [WebhookDeliveryOut.model_validate(r) for r in rows], total

    # --------------------------------------------------------------- delivery
    async def test(self, session: AsyncSession, user: User, webhook_id: uuid.UUID) -> WebhookSendOut:
        row = await owned_webhook(session, user.id, webhook_id)
        event_id = str(uuid.uuid4())
        return await self._deliver(session, row, None, event_id, "webhook.test", build_test_payload(event_id))

    async def send_report(self, session: AsyncSession, user: User, investigation_id: uuid.UUID,
                          webhook_id: uuid.UUID) -> WebhookSendOut:
        inv = await owned_investigation(session, user.id, investigation_id)
        row = await owned_webhook(session, user.id, webhook_id)
        if not row.enabled:
            raise ConflictError("Webhook is disabled", code="webhook_disabled")
        if inv.result is None:
            raise ConflictError("Investigation has no completed report to send", code="result_not_ready")
        report = IncidentReport.model_validate(inv.result)
        event_id = str(uuid.uuid4())
        return await self._deliver(session, row, inv.id, event_id, "investigation.report",
                                   report_payload(event_id, report))

    async def _deliver(self, session: AsyncSession, hook: WebhookConfig, investigation_id: uuid.UUID | None,
                       event_id: str, event_type: str, payload: dict[str, Any]) -> WebhookSendOut:
        url = self.c.secret_box.decrypt(hook.encrypted_url) if hook.encrypted_url else hook.url
        if hook.kind == "slack":
            payload = slack_payload(event_type, payload)
        body = json.dumps(payload, separators=(",", ":"), default=str).encode()
        secret = self.c.secret_box.decrypt(hook.encrypted_secret) if hook.encrypted_secret else None
        attempts: list[WebhookDelivery] = []
        max_attempts = max(1, self.settings.webhook_max_attempts)
        for attempt in range(1, max_attempts + 1):
            status, http_status, error = DeliveryStatus.failed, None, None
            started = time.perf_counter()
            retry = False
            try:
                dest = await resolve_destination(
                    url, allow_http=self.settings.webhook_allow_http,
                    allow_private=self.settings.webhook_allow_private_destinations, resolver=self.c.dns_resolver,
                )
                timestamp = str(int(time.time()))
                headers = {
                    "Content-Type": "application/json",
                    "User-Agent": f"IncidentPilot-Webhooks/{APP_VERSION}",
                    "Host": dest.host_header,
                    "X-IncidentPilot-Event": event_type,
                    "X-IncidentPilot-Event-Id": event_id,
                    "X-IncidentPilot-Delivery-Attempt": str(attempt),
                    "X-IncidentPilot-Timestamp": timestamp,
                }
                if secret:
                    headers["X-IncidentPilot-Signature"] = sign(secret, timestamp, body)
                extensions = {"sni_hostname": dest.sni_hostname} if dest.sni_hostname else {}
                response = await self.c.webhook_http.post(
                    dest.url, content=body, headers=headers, follow_redirects=False,
                    timeout=self.settings.webhook_timeout_seconds, extensions=extensions,
                )
                http_status = response.status_code
                if 200 <= http_status < 300:
                    status = DeliveryStatus.success
                elif 300 <= http_status < 400:
                    error = "Redirect responses are not followed"
                else:
                    error = f"Destination returned HTTP {http_status}"
                    retry = http_status in RETRYABLE
            except UnsafeDestinationError as exc:
                error = exc.message
            except httpx.TimeoutException:
                error, retry = "Request timed out", True
            except httpx.HTTPError as exc:
                error, retry = f"Connection failed ({type(exc).__name__})", True
            delivery = WebhookDelivery(
                webhook_id=hook.id, investigation_id=investigation_id, event_id=event_id, event_type=event_type,
                attempt=attempt, status=status.value, http_status=http_status, error_message=error,
                duration_ms=int((time.perf_counter() - started) * 1000), attempted_at=utcnow(),
            )
            session.add(delivery)
            await session.flush()
            attempts.append(delivery)
            if status == DeliveryStatus.success or not retry or attempt == max_attempts:
                break
            await asyncio.sleep(min(2 ** (attempt - 1), 5))
        final = attempts[-1]
        return WebhookSendOut(
            event_id=event_id, status=DeliveryStatus(final.status), attempts=len(attempts),
            http_status=final.http_status, deliveries=[WebhookDeliveryOut.model_validate(d) for d in attempts],
        )
