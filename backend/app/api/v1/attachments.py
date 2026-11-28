from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, File, Form, Request, Response, UploadFile, status
from fastapi.responses import FileResponse

from app.api.deps import SessionDep, get_container
from app.auth.dependencies import CurrentUser
from app.core.errors import NotFoundError
from app.schemas.api import AttachmentOut
from app.schemas.common import ERROR_RESPONSES, ErrorResponse

router = APIRouter(prefix="/attachments", tags=["attachments"], responses=ERROR_RESPONSES)


@router.post(
    "",
    response_model=AttachmentOut,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a log or report (.log .txt .md .json .csv .pdf)",
    description="multipart/form-data with `file` and optional `conversation_id`. Text is extracted and "
                "redacted immediately; pass the returned id in `attachment_ids` when posting a message.",
    responses={413: {"model": ErrorResponse}, 415: {"model": ErrorResponse}},
)
async def upload_attachment(
    request: Request,
    user: CurrentUser,
    session: SessionDep,
    file: Annotated[UploadFile, File(description="The file to upload")],
    conversation_id: Annotated[uuid.UUID | None, Form()] = None,
) -> AttachmentOut:
    row = await get_container(request).attachments.upload(session, user, file, conversation_id)
    return AttachmentOut.model_validate(row)


@router.get("/{attachment_id}", response_model=AttachmentOut, summary="Attachment metadata")
async def get_attachment(request: Request, attachment_id: uuid.UUID, user: CurrentUser, session: SessionDep
                         ) -> AttachmentOut:
    return AttachmentOut.model_validate(await get_container(request).attachments.get(session, user, attachment_id))


@router.delete("/{attachment_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete an attachment and its files")
async def delete_attachment(request: Request, attachment_id: uuid.UUID, user: CurrentUser, session: SessionDep
                            ) -> Response:
    await get_container(request).attachments.delete(session, user, attachment_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{attachment_id}/download", summary="Download the original uploaded file",
            response_class=FileResponse, responses={200: {"content": {"application/octet-stream": {}}}})
async def download_attachment(request: Request, attachment_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    c = get_container(request)
    row = await c.attachments.get(session, user, attachment_id)
    path = c.storage.local_path(row.storage_key)
    if path is None or not path.exists():
        raise NotFoundError("Attachment file is missing")
    return FileResponse(path, media_type=row.mime_type, filename=row.safe_filename,
                        headers={"X-Content-Type-Options": "nosniff"})
