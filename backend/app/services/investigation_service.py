"""Message submission, investigation job execution, cancellation, recovery and result access."""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.context import investigation_id_var
from app.core.errors import ConflictError, ProviderError, ValidationFailedError
from app.core.timeutil import utcnow
from app.graph.state import GraphContext, InvestigationCancelled
from app.graph.workflow import run_investigation_graph
from app.models import Attachment, Conversation, Investigation, InvestigationEvent, Message, User
from app.models.enums import InvestigationStatus, MessageRole
from app.repositories.resources import (
    owned_attachment,
    owned_conversation,
    owned_investigation,
    paginate,
    user_settings,
)
from app.schemas.api import InvestigationOut, MessageAccepted, MessageCreate
from app.schemas.investigations import EventOut
from app.schemas.report import Evidence, IncidentReport
from app.services.conversation_service import DEFAULT_TITLE
from app.services.jobs import JobHandle

if TYPE_CHECKING:
    from app.container import Container

logger = logging.getLogger("incidentpilot.investigations")
API = "/api/v1"


def investigation_out(row: Investigation) -> InvestigationOut:
    out = InvestigationOut.model_validate(row)
    out.has_result = row.result is not None
    return out


class InvestigationService:
    def __init__(self, container: Container) -> None:
        self.c = container
        self.settings = container.settings

    # -------------------------------------------------------------------- submit
    async def submit(self, session: AsyncSession, user: User, conversation_id: uuid.UUID, body: MessageCreate
                     ) -> MessageAccepted:
        conversation = await owned_conversation(session, user.id, conversation_id)
        settings_row = await user_settings(session, user.id)
        if not self.c.settings_service.decrypt_key(settings_row):
            raise ConflictError(
                "Configure your OpenRouter API key before starting an investigation", code="openrouter_key_missing"
            )
        attachment_ids: list[str] = []
        for att_id in dict.fromkeys(body.attachment_ids):
            att = await owned_attachment(session, user.id, att_id)
            if att.conversation_id is not None and att.conversation_id != conversation.id:
                raise ValidationFailedError("Attachment belongs to a different conversation",
                                            code="attachment_conversation_mismatch")
            if att.status != "processed":
                raise ValidationFailedError(f"Attachment {att.safe_filename} could not be processed")
            att.conversation_id = conversation.id
            attachment_ids.append(str(att.id))

        now = utcnow()
        message = Message(conversation_id=conversation.id, role=MessageRole.user.value, content=body.content,
                          attachment_ids=attachment_ids, created_at=now)
        session.add(message)
        await session.flush()
        retries = body.options.max_research_retries
        investigation = Investigation(
            conversation_id=conversation.id, user_id=user.id, input_message_id=message.id,
            status=InvestigationStatus.queued.value,
            options={"max_research_retries": self.settings.max_research_retries if retries is None else retries,
                     "web_research": body.options.web_research},
            created_at=now,
        )
        session.add(investigation)
        await session.flush()
        message.investigation_id = investigation.id
        conversation.updated_at = now
        if conversation.title == DEFAULT_TITLE:
            conversation.title = (body.content.strip().splitlines() or [DEFAULT_TITLE])[0][:80] or DEFAULT_TITLE
        await session.commit()  # the job uses its own session; data must be visible first

        self.start_job(investigation.id)
        base = f"{API}/investigations/{investigation.id}"
        return MessageAccepted(
            message_id=message.id, investigation_id=investigation.id, conversation_id=conversation.id,
            status=InvestigationStatus.queued, events_url=f"{base}/events", result_url=f"{base}/result",
            investigation_url=base,
        )

    def start_job(self, investigation_id: uuid.UUID) -> JobHandle:
        async def body(handle: JobHandle) -> None:
            await self.run(handle, investigation_id)

        return self.c.jobs.submit("investigation", str(investigation_id), body)

    # ----------------------------------------------------------------------- run
    async def _context_text(self, session: AsyncSession, inv: Investigation) -> str:
        limit = self.settings.conversation_history_messages
        rows = (await session.scalars(
            select(Message).where(Message.conversation_id == inv.conversation_id,
                                  Message.id != inv.input_message_id)
            .order_by(Message.created_at.desc()).limit(limit)
        )).all()
        if not rows:
            return ""
        inv_ids = [m.investigation_id for m in rows if m.role == MessageRole.assistant.value and m.investigation_id]
        results: dict[uuid.UUID, dict[str, Any]] = {}
        if inv_ids:
            for inv_id, result in (await session.execute(
                select(Investigation.id, Investigation.result).where(Investigation.id.in_(inv_ids))
            )).all():
                if result:
                    results[inv_id] = result
        parts = []
        for m in reversed(rows):
            if m.role == MessageRole.assistant.value and m.investigation_id in results:
                r = results[m.investigation_id]
                causes = "; ".join(c.get("title", "") for c in (r.get("probable_causes") or [])[:3])
                steps = "; ".join(s.get("title", "") for s in (r.get("remediation_steps") or [])[:5])
                parts.append(f"[previous investigation] {r.get('title')}: {r.get('summary', '')[:800]} "
                             f"| probable causes: {causes} | remediation: {steps}")
            else:
                parts.append(f"[{m.role}] {m.content[:600]}")
        text = "\n".join(parts)
        return text[-self.settings.conversation_context_max_chars:]

    async def run(self, handle: JobHandle, investigation_id: uuid.UUID) -> None:
        token = investigation_id_var.set(str(investigation_id))
        emit = self.c.events.bound(investigation_id)
        started_mono = time.monotonic()
        try:
            async with self.c.db.session() as session:
                inv = await session.get(Investigation, investigation_id)
                if inv is None or InvestigationStatus(inv.status).is_terminal:
                    return
                if inv.cancel_requested:
                    raise InvestigationCancelled()
                message = await session.get(Message, inv.input_message_id) if inv.input_message_id else None
                settings_row = await user_settings(session, inv.user_id)
                api_key = self.c.settings_service.decrypt_key(settings_row)
                tavily_key = self.c.settings_service.decrypt_tavily_key(settings_row)
                default_model = settings_row.default_model
                model_config = dict(settings_row.model_config_data or {})
                att_ids = [uuid.UUID(a) for a in (message.attachment_ids if message else [])]
                attachments = list((await session.scalars(
                    select(Attachment).where(Attachment.id.in_(att_ids), Attachment.user_id == inv.user_id)
                )).all()) if att_ids else []
                attachments.sort(key=lambda a: att_ids.index(a.id))
                context = await self._context_text(session, inv)
                inv.status = InvestigationStatus.running.value
                inv.started_at = utcnow()
                user_id = inv.user_id
                options = dict(inv.options or {})
                content = message.content if message else ""
            if not api_key:
                raise ProviderError("No usable OpenRouter API key is configured", code="openrouter_key_missing")

            await emit("investigation.started", "Investigation started",
                       metadata={"attachments": len(attachments),
                                 "max_research_retries": options.get("max_research_retries")})
            attachment_evidence: list[Evidence] = []
            for index, att in enumerate(attachments, start=1):
                if handle.is_cancelled():
                    raise InvestigationCancelled()
                await emit("attachment.processing", f"Processing {att.safe_filename}",
                           metadata={"attachment_id": str(att.id), "filename": att.safe_filename,
                                     "size_bytes": att.size_bytes})
                digest = await self.c.attachments.digest(att)
                attachment_evidence.append(Evidence(
                    id=f"A{index}", source_type="attachment", title=att.safe_filename, excerpt=digest.text,
                    document_id=str(att.id), retrieved_at=utcnow(),
                ))
                await emit("attachment.processed", f"Processed {att.safe_filename}",
                           metadata={"attachment_id": str(att.id), **digest.summary_metadata(),
                                     "redactions": att.redaction_count})

            web_client = self.c.tavily_for(tavily_key) if options.get("web_research", True) else None
            web_enabled = web_client is not None
            ctx = GraphContext(
                llm=self.c.llm_factory(api_key, default_model, model_config),
                settings=self.settings,
                retrieval=self.c.retrieval,
                web=web_client,
                reranker=self.c.reranker,
                user_id=user_id,
                max_research_retries=int(options.get("max_research_retries", self.settings.max_research_retries)),
                web_enabled=web_enabled,
                emit=emit,
                is_cancelled=handle.is_cancelled,
                persist=lambda report: self._persist(investigation_id, report, started_mono),
            )
            initial = {
                "investigation_id": str(investigation_id),
                "message": content,
                "conversation_context": context,
                "attachments": attachment_evidence,
                "started_monotonic": started_mono,
            }
            async with asyncio.timeout(self.settings.investigation_timeout_seconds):
                state = await run_investigation_graph(initial, ctx)
            report: IncidentReport = state["report"]
            await emit("investigation.completed", "Investigation completed",
                       metadata={"severity": report.severity.value, "title": report.title,
                                 "iterations": report.iteration_count,
                                 "evidence_sufficiency": report.evidence_sufficiency.status,
                                 "duration_seconds": round(time.monotonic() - started_mono, 2)})
        except (InvestigationCancelled, asyncio.CancelledError) as exc:
            task = asyncio.current_task()
            if isinstance(exc, asyncio.CancelledError) and task is not None:
                task.uncancel()  # we handle the cancellation; allow cleanup awaits to proceed
            if handle.shutdown_requested and not handle.cancel_requested:
                await self._fail(investigation_id, "interrupted", "The service shut down during the investigation; "
                                 "submit the message again to retry.", started_mono)
            else:
                await self._finish_cancelled(investigation_id, started_mono)
        except TimeoutError:
            await self._fail(investigation_id, "timeout", "The investigation exceeded the time limit.", started_mono)
        except ProviderError as exc:
            await self._fail(investigation_id, exc.code, exc.message, started_mono)
        except Exception:
            logger.exception("investigation_failed")
            await self._fail(investigation_id, "internal_error", "The investigation failed unexpectedly.",
                             started_mono)
        finally:
            investigation_id_var.reset(token)

    async def _persist(self, investigation_id: uuid.UUID, report: IncidentReport, started_mono: float) -> None:
        duration = round(time.monotonic() - started_mono, 2)
        report.duration_seconds = duration
        now = utcnow()
        async with self.c.db.session() as session:
            inv = await session.get(Investigation, investigation_id)
            if inv is None:
                return
            inv.result = report.model_dump(mode="json")
            inv.status = InvestigationStatus.completed.value
            inv.severity = report.severity.value
            inv.title = report.title[:500]
            inv.iteration_count = report.iteration_count
            inv.duration_seconds = duration
            inv.completed_at = now
            session.add(Message(conversation_id=inv.conversation_id, role=MessageRole.assistant.value,
                                content=report.markdown, investigation_id=inv.id, attachment_ids=[],
                                created_at=now))
            await session.execute(
                update(Conversation).where(Conversation.id == inv.conversation_id).values(updated_at=now)
            )

    async def _set_terminal(self, investigation_id: uuid.UUID, status: InvestigationStatus, started_mono: float | None,
                            error_code: str | None = None, error_message: str | None = None) -> bool:
        async with self.c.db.session() as session:
            inv = await session.get(Investigation, investigation_id)
            if inv is None or InvestigationStatus(inv.status).is_terminal:
                return False
            inv.status = status.value
            inv.error_code = error_code
            inv.error_message = error_message
            inv.completed_at = utcnow()
            if started_mono is not None and inv.started_at is not None:
                inv.duration_seconds = round(time.monotonic() - started_mono, 2)
            return True

    async def _fail(self, investigation_id: uuid.UUID, code: str, message: str, started_mono: float | None) -> None:
        if await self._set_terminal(investigation_id, InvestigationStatus.failed, started_mono, code, message):
            await self.c.events.emit(investigation_id, "investigation.failed", message,
                                     metadata={"error_code": code})

    async def _finish_cancelled(self, investigation_id: uuid.UUID, started_mono: float | None) -> None:
        if await self._set_terminal(investigation_id, InvestigationStatus.cancelled, started_mono,
                                    "cancelled", "Cancelled by the user"):
            await self.c.events.emit(investigation_id, "investigation.cancelled", "Investigation cancelled")

    # --------------------------------------------------------------------- cancel
    async def cancel(self, session: AsyncSession, user: User, investigation_id: uuid.UUID) -> InvestigationStatus:
        inv = await owned_investigation(session, user.id, investigation_id)
        if InvestigationStatus(inv.status).is_terminal:
            raise ConflictError(f"Investigation is already {inv.status}", code="investigation_finished")
        inv.cancel_requested = True
        await session.commit()
        handle = self.c.jobs.get(str(investigation_id))
        if handle is not None and handle.started:
            self.c.jobs.cancel(str(investigation_id))  # the job body records the cancellation
            return InvestigationStatus(inv.status)
        self.c.jobs.cancel(str(investigation_id))
        await self._finish_cancelled(investigation_id, None)
        return InvestigationStatus.cancelled

    # ------------------------------------------------------------------- recovery
    async def recover_interrupted(self) -> int:
        async with self.c.db.session() as session:
            ids = (await session.scalars(
                select(Investigation.id).where(Investigation.status.in_(["queued", "running"]))
            )).all()
        for inv_id in ids:
            await self._fail(inv_id, "interrupted",
                             "The investigation was interrupted by a service restart; submit the message again.",
                             None)
        if ids:
            logger.warning("interrupted_investigations_marked", extra={"count": len(ids)})
        return len(ids)

    # ---------------------------------------------------------------------- reads
    async def list(self, session: AsyncSession, user: User, conversation_id: uuid.UUID | None,
                   status: InvestigationStatus | None, limit: int, offset: int) -> tuple[list[InvestigationOut], int]:
        stmt = select(Investigation).where(Investigation.user_id == user.id)
        if conversation_id:
            stmt = stmt.where(Investigation.conversation_id == conversation_id)
        if status:
            stmt = stmt.where(Investigation.status == status.value)
        stmt = stmt.order_by(Investigation.created_at.desc(), Investigation.id)
        rows, total = await paginate(session, stmt, limit, offset)
        return [investigation_out(r) for r in rows], total

    async def get(self, session: AsyncSession, user: User, investigation_id: uuid.UUID) -> InvestigationOut:
        return investigation_out(await owned_investigation(session, user.id, investigation_id))

    async def result(self, session: AsyncSession, user: User, investigation_id: uuid.UUID) -> IncidentReport:
        inv = await owned_investigation(session, user.id, investigation_id)
        if inv.result is None:
            raise ConflictError(f"Result not available; investigation is {inv.status}", code="result_not_ready",
                                details={"status": inv.status})
        return IncidentReport.model_validate(inv.result)

    async def events(self, session: AsyncSession, user: User, investigation_id: uuid.UUID, after_sequence: int,
                     limit: int, offset: int) -> tuple[list[EventOut], int]:
        await owned_investigation(session, user.id, investigation_id)
        stmt = select(InvestigationEvent).where(
            InvestigationEvent.investigation_id == investigation_id, InvestigationEvent.sequence > after_sequence
        ).order_by(InvestigationEvent.sequence)
        rows, total = await paginate(session, stmt, limit, offset)
        return [EventOut.from_model(r) for r in rows], total
