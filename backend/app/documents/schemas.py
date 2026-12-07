"""Pydantic schemas for the Documents module."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict


# ---------------------------------------------------------------------------
# Folder
# ---------------------------------------------------------------------------


class FolderBase(BaseModel):
    name: str
    description: Optional[str] = None
    parent_id: Optional[uuid.UUID] = None


class FolderCreate(FolderBase):
    pass


class FolderUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    parent_id: Optional[uuid.UUID] = None


class FolderResponse(FolderBase):
    id: uuid.UUID
    organization_id: uuid.UUID
    created_by_id: Optional[uuid.UUID] = None
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------------------
# Document Version
# ---------------------------------------------------------------------------


class DocumentVersionResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    document_id: uuid.UUID
    version_number: int
    title: str
    content: Optional[str] = None
    file_key: Optional[str] = None
    file_name: Optional[str] = None
    file_size: Optional[int] = None
    mime_type: Optional[str] = None
    s3_bucket: Optional[str] = None
    change_summary: Optional[str] = None
    created_by_id: Optional[uuid.UUID] = None
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------------------
# Document
# ---------------------------------------------------------------------------


class DocumentBase(BaseModel):
    title: str
    content: Optional[str] = None
    folder_id: Optional[uuid.UUID] = None


class DocumentCreate(DocumentBase):
    pass


class _StoredFileFields(BaseModel):
    """Storage metadata. Set only by the server after an upload — never accepted
    from clients, otherwise a user could point a document at another
    organization's object and download it."""

    file_key: Optional[str] = None
    file_name: Optional[str] = None
    file_size: Optional[int] = None
    mime_type: Optional[str] = None
    s3_bucket: Optional[str] = None


class DocumentCreateInternal(DocumentCreate, _StoredFileFields):
    pass


class DocumentUpdate(BaseModel):
    title: Optional[str] = None
    content: Optional[str] = None
    folder_id: Optional[uuid.UUID] = None
    is_archived: Optional[bool] = None
    change_summary: Optional[str] = None  # Notes what changed in this version


class DocumentUpdateInternal(DocumentUpdate, _StoredFileFields):
    pass


class PresignedUrlResponse(BaseModel):
    url: str
    expires_in: int
    file_name: str


class DocumentResponse(DocumentBase, _StoredFileFields):
    id: uuid.UUID
    organization_id: uuid.UUID
    is_archived: bool
    created_by_id: Optional[uuid.UUID] = None
    updated_by_id: Optional[uuid.UUID] = None
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class DocumentDetailResponse(DocumentResponse):
    versions: List[DocumentVersionResponse] = []
    model_config = ConfigDict(from_attributes=True)
