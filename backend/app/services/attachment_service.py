"""Attachment upload, validation, text extraction, redaction and preprocessing."""

from __future__ import annotations

import asyncio
import hashlib
import uuid
from typing import TYPE_CHECKING

from fastapi import UploadFile
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import PayloadTooLargeError, UnsupportedMediaTypeError, ValidationFailedError
from app.core.redaction import redact
from app.models import Attachment, User
from app.models.enums import AttachmentStatus
from app.rag.documents import (
    ACCEPTED_CLIENT_MIME_TYPES,
    SUPPORTED_EXTENSIONS,
    DocumentParseError,
    extension_of,
    extract_text,
)
from app.repositories.resources import owned_attachment, owned_conversation
from app.services.log_preprocessor import LogDigest, build_digest
from app.storage.base import sanitize_filename

if TYPE_CHECKING:
    from app.container import Container

READ_CHUNK = 1024 * 1024


async def read_limited(upload: UploadFile, max_bytes: int) -> bytes:
    """Read an upload, aborting as soon as it exceeds ``max_bytes``."""
    chunks: list[bytes] = []
    size = 0
    while True:
        chunk = await upload.read(READ_CHUNK)
        if not chunk:
            break
        size += len(chunk)
        if size > max_bytes:
            raise PayloadTooLargeError(f"File exceeds the {max_bytes // (1024 * 1024)} MB upload limit")
        chunks.append(chunk)
    return b"".join(chunks)


def validate_upload_name(filename: str | None, content_type: str | None) -> tuple[str, str]:
    if not filename:
        raise ValidationFailedError("Uploaded file must have a filename")
    safe = sanitize_filename(filename)
    ext = extension_of(safe)
    if ext not in SUPPORTED_EXTENSIONS:
        allowed = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise UnsupportedMediaTypeError(f"Unsupported file type. Allowed: {allowed}")
    ctype = (content_type or "").split(";")[0].strip().lower()
    if ctype and ctype not in ACCEPTED_CLIENT_MIME_TYPES:
        raise UnsupportedMediaTypeError(f"Content type '{ctype}' is not accepted for {ext} files")
    return safe, ext


class AttachmentService:
    def __init__(self, container: Container) -> None:
        self.c = container

    async def upload(self, session: AsyncSession, user: User, upload: UploadFile,
                     conversation_id: uuid.UUID | None) -> Attachment:
        if conversation_id is not None:
            await owned_conversation(session, user.id, conversation_id)
        safe, ext = validate_upload_name(upload.filename, upload.content_type)
        data = await read_limited(upload, self.c.settings.max_upload_bytes)
        try:
            parsed = await asyncio.to_thread(extract_text, data, ext)
        except DocumentParseError as exc:
            raise ValidationFailedError(str(exc), code="unreadable_file") from exc
        text = parsed.text[: self.c.settings.attachment_max_extracted_chars]
        redaction = await asyncio.to_thread(redact, text)

        attachment_id = uuid.uuid4()
        prefix = f"attachments/{user.id}/{attachment_id}"
        original_key = f"{prefix}/original{ext}"
        text_key = f"{prefix}/extracted.txt"
        await self.c.storage.put(original_key, data)
        await self.c.storage.put(text_key, redaction.text.encode("utf-8"))
        row = Attachment(
            id=attachment_id,
            user_id=user.id,
            conversation_id=conversation_id,
            original_filename=(upload.filename or safe)[:255],
            safe_filename=safe,
            mime_type=SUPPORTED_EXTENSIONS[ext],
            storage_key=original_key,
            text_storage_key=text_key,
            size_bytes=len(data),
            sha256=hashlib.sha256(data).hexdigest(),
            status=AttachmentStatus.processed.value,
            line_count=len(redaction.text.splitlines()),
            extracted_chars=len(redaction.text),
            redaction_count=redaction.count,
        )
        session.add(row)
        await session.flush()
        return row

    async def get(self, session: AsyncSession, user: User, attachment_id: uuid.UUID) -> Attachment:
        return await owned_attachment(session, user.id, attachment_id)

    async def delete(self, session: AsyncSession, user: User, attachment_id: uuid.UUID) -> None:
        row = await owned_attachment(session, user.id, attachment_id)
        await session.delete(row)
        await session.flush()
        await self.c.storage.delete_prefix(f"attachments/{user.id}/{attachment_id}")

    async def delete_for_conversation(self, session: AsyncSession, user_id: uuid.UUID,
                                      conversation_id: uuid.UUID) -> None:
        ids = (await session.scalars(
            select(Attachment.id).where(Attachment.conversation_id == conversation_id, Attachment.user_id == user_id)
        )).all()
        await session.execute(delete(Attachment).where(Attachment.id.in_(ids)))
        for attachment_id in ids:
            await self.c.storage.delete_prefix(f"attachments/{user_id}/{attachment_id}")

    async def digest(self, row: Attachment) -> LogDigest:
        """Bounded, redacted, line-referenced digest for the agents (runs off the event loop)."""
        raw = await self.c.storage.get(row.text_storage_key or row.storage_key)
        text = raw.decode("utf-8", errors="replace")
        per_file = self.c.settings.attachment_digest_max_chars
        return await asyncio.to_thread(build_digest, text, row.safe_filename, per_file)
