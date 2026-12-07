"""Documents API router."""
from __future__ import annotations

from pathlib import Path
import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.storage import storage_service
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


@router.post("/upload", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    title: Optional[str] = Form(None),
    folder_id: Optional[uuid.UUID] = Form(None),
    content: Optional[str] = Form(None),
    svc: DocumentService = Depends(_svc),
):
    """Upload a document file to MinIO S3 and save metadata."""
    file_bytes = await file.read()
    content_type = file.content_type or "application/octet-stream"
    filename = file.filename or "uploaded_file"
    return await svc.upload_document(
        file_bytes=file_bytes,
        filename=filename,
        content_type=content_type,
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
    """Upload a new version of an existing document's file."""
    file_bytes = await file.read()
    content_type = file.content_type or "application/octet-stream"
    filename = file.filename or "uploaded_file"
    return await svc.upload_new_version(
        doc_id=doc_id,
        file_bytes=file_bytes,
        filename=filename,
        content_type=content_type,
        change_summary=change_summary,
    )


@router.get("/{doc_id}/download")
async def download_document(
    doc_id: uuid.UUID,
    version_id: Optional[uuid.UUID] = Query(None),
    svc: DocumentService = Depends(_svc),
):
    """Stream raw document file from S3 / MinIO."""
    content, ctype, clen, filename = await svc.download_document_file(doc_id, version_id)
    safe_filename = filename.replace('"', '\\"')
    return Response(
        content=content,
        media_type=ctype,
        headers={
            "Content-Disposition": f'attachment; filename="{safe_filename}"',
            "Content-Length": str(clen),
        },
    )


@router.get("/{doc_id}/presigned-url", response_model=PresignedUrlResponse)
async def get_presigned_url(
    doc_id: uuid.UUID,
    version_id: Optional[uuid.UUID] = Query(None),
    svc: DocumentService = Depends(_svc),
):
    """Generate a presigned GET URL for direct S3 download."""
    url, filename = await svc.get_presigned_download_url(doc_id, version_id)
    return PresignedUrlResponse(url=url, expires_in=3600, file_name=filename)


@router.get("/raw/{file_path:path}")
async def get_raw_storage_file(
    file_path: str,
    current_user: User = Depends(get_current_user),
):
    """Fallback download route for direct file retrieval."""
    content, ctype, clen = storage_service.download_file(file_path)
    filename = Path(file_path).name
    return Response(
        content=content,
        media_type=ctype,
        headers={
            "Content-Disposition": f'inline; filename="{filename}"',
            "Content-Length": str(clen),
        },
    )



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
