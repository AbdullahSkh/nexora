"""Documents API router."""
from __future__ import annotations

import uuid
from urllib.parse import quote
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.config import settings
from app.documents.schemas import (
    DocumentCreate,
    DocumentDetailResponse,
    DocumentResponse,
    DocumentUpdate,
    DocumentVersionResponse,
    FolderCreate,
    FolderResponse,
    FolderUpdate,
    PresignedUrlResponse,
)
from app.documents.service import DocumentService
from app.users.models import User

router = APIRouter()


def _svc(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DocumentService:
    return DocumentService(db, current_user)


# ---------------------------------------------------------------------------
# Folders
# ---------------------------------------------------------------------------


@router.post("/folders", response_model=FolderResponse, status_code=status.HTTP_201_CREATED)
async def create_folder(data: FolderCreate, svc: DocumentService = Depends(_svc)):
    return await svc.create_folder(data)


@router.get("/folders", response_model=List[FolderResponse])
async def list_folders(
    parent_id: Optional[uuid.UUID] = Query(None),
    svc: DocumentService = Depends(_svc),
):
    return await svc.list_folders(parent_id=parent_id)


@router.get("/folders/{folder_id}", response_model=FolderResponse)
async def get_folder(folder_id: uuid.UUID, svc: DocumentService = Depends(_svc)):
    return await svc.get_folder(folder_id)


@router.patch("/folders/{folder_id}", response_model=FolderResponse)
async def update_folder(
    folder_id: uuid.UUID,
    data: FolderUpdate,
    svc: DocumentService = Depends(_svc),
):
    return await svc.update_folder(folder_id, data)


@router.delete("/folders/{folder_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_folder(folder_id: uuid.UUID, svc: DocumentService = Depends(_svc)):
    await svc.delete_folder(folder_id)


# ---------------------------------------------------------------------------
# Documents
# ---------------------------------------------------------------------------


@router.post("/", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def create_document(data: DocumentCreate, svc: DocumentService = Depends(_svc)):
    return await svc.create_document(data)


# ---------------------------------------------------------------------------
# File uploads / downloads
# ---------------------------------------------------------------------------

_CHUNK = 1024 * 1024


async def _read_upload(file: UploadFile) -> bytes:
    """Read an upload in chunks, rejecting it as soon as it exceeds the size limit."""
    limit = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    buf = bytearray()
    while chunk := await file.read(_CHUNK):
        buf.extend(chunk)
        if len(buf) > limit:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"File exceeds the {settings.MAX_UPLOAD_SIZE_MB} MB upload limit",
            )
    return bytes(buf)


def _content_disposition(filename: str) -> str:
    """RFC 6266 header: ASCII fallback plus UTF-8 filename*, safe against quote/CRLF injection."""
    ascii_name = "".join(c if 32 <= ord(c) < 127 and c not in '"\\' else "_" for c in filename) or "download"
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename, safe='')}"


@router.post("/upload", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    title: Optional[str] = Form(None),
    folder_id: Optional[uuid.UUID] = Form(None),
    content: Optional[str] = Form(None),
    svc: DocumentService = Depends(_svc),
):
    """Upload a file to MinIO/S3 and create a document for it."""
    return await svc.upload_document(
        file_bytes=await _read_upload(file),
        filename=file.filename or "uploaded_file",
        content_type=file.content_type or "application/octet-stream",
        title=title,
        folder_id=folder_id,
        content=content,
    )


@router.post("/{doc_id}/upload-version", response_model=DocumentResponse)
async def upload_document_version(
    doc_id: uuid.UUID,
    file: UploadFile = File(...),
    change_summary: Optional[str] = Form(None),
    svc: DocumentService = Depends(_svc),
):
    """Upload a new file for an existing document, recording a new version."""
    return await svc.upload_new_version(
        doc_id=doc_id,
        file_bytes=await _read_upload(file),
        filename=file.filename or "uploaded_file",
        content_type=file.content_type or "application/octet-stream",
        change_summary=change_summary,
    )


@router.get("/{doc_id}/download")
async def download_document(
    doc_id: uuid.UUID,
    version_id: Optional[uuid.UUID] = Query(None),
    svc: DocumentService = Depends(_svc),
):
    """Return the stored file of a document (or one of its versions)."""
    content, ctype, clen, filename = await svc.download_document_file(doc_id, version_id)
    return Response(
        content=content,
        media_type=ctype,
        headers={"Content-Disposition": _content_disposition(filename), "Content-Length": str(clen)},
    )


@router.get("/{doc_id}/presigned-url", response_model=PresignedUrlResponse)
async def get_presigned_url(
    doc_id: uuid.UUID,
    version_id: Optional[uuid.UUID] = Query(None),
    svc: DocumentService = Depends(_svc),
):
    """Presigned S3 URL; when S3 is unavailable, the authenticated /download route instead."""
    url, filename = await svc.get_presigned_download_url(doc_id, version_id)
    return PresignedUrlResponse(url=url, expires_in=3600, file_name=filename)


@router.get("/", response_model=List[DocumentResponse])
async def list_documents(
    folder_id: Optional[uuid.UUID] = Query(None),
    include_archived: bool = Query(False),
    search: Optional[str] = Query(None),
    svc: DocumentService = Depends(_svc),
):
    return await svc.list_documents(
        folder_id=folder_id,
        include_archived=include_archived,
        search=search,
    )


@router.get("/{doc_id}", response_model=DocumentDetailResponse)
async def get_document(doc_id: uuid.UUID, svc: DocumentService = Depends(_svc)):
    return await svc.get_document(doc_id)


@router.patch("/{doc_id}", response_model=DocumentResponse)
async def update_document(
    doc_id: uuid.UUID,
    data: DocumentUpdate,
    svc: DocumentService = Depends(_svc),
):
    return await svc.update_document(doc_id, data)


@router.delete("/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(doc_id: uuid.UUID, svc: DocumentService = Depends(_svc)):
    await svc.delete_document(doc_id)


# ---------------------------------------------------------------------------
# Document Versions
# ---------------------------------------------------------------------------


@router.get("/{doc_id}/versions", response_model=List[DocumentVersionResponse])
async def list_document_versions(doc_id: uuid.UUID, svc: DocumentService = Depends(_svc)):
    return await svc.list_versions(doc_id)


@router.get("/{doc_id}/versions/{version_id}", response_model=DocumentVersionResponse)
async def get_document_version(
    doc_id: uuid.UUID,
    version_id: uuid.UUID,
    svc: DocumentService = Depends(_svc),
):
    return await svc.get_version(doc_id, version_id)
