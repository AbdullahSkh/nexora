"""Documents service — business logic."""
from __future__ import annotations

import uuid
from typing import List, Optional

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.storage import storage_service
from app.documents.models import Document, DocumentVersion, Folder
from app.documents.repository import DocumentRepository, DocumentVersionRepository, FolderRepository
from app.documents.schemas import DocumentCreate, DocumentUpdate, FolderCreate, FolderUpdate
from app.users.models import User


def _not_found(resource: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"{resource} not found")


class DocumentService:
    def __init__(self, session: AsyncSession, current_user: User) -> None:
        self.org_id: uuid.UUID = current_user.organization_id  # type: ignore[assignment]
        self.user_id: uuid.UUID = current_user.id
        self.folder_repo = FolderRepository(session)
        self.doc_repo = DocumentRepository(session)
        self.version_repo = DocumentVersionRepository(session)

    # ------------------------------------------------------------------
    # Folders
    # ------------------------------------------------------------------

    async def create_folder(self, data: FolderCreate) -> Folder:
        if data.parent_id:
            parent = await self.folder_repo.get(data.parent_id, self.org_id)
            if not parent:
                raise _not_found("Parent folder")
        return await self.folder_repo.create(self.org_id, self.user_id, data)

    async def get_folder(self, folder_id: uuid.UUID) -> Folder:
        folder = await self.folder_repo.get(folder_id, self.org_id)
        if not folder:
            raise _not_found("Folder")
        return folder

    async def list_folders(self, parent_id: Optional[uuid.UUID] = None) -> List[Folder]:
        return await self.folder_repo.list(self.org_id, parent_id=parent_id)

    async def update_folder(self, folder_id: uuid.UUID, data: FolderUpdate) -> Folder:
        folder = await self.get_folder(folder_id)
        if data.parent_id:
            if data.parent_id == folder_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="A folder cannot be its own parent",
                )
            parent = await self.folder_repo.get(data.parent_id, self.org_id)
            if not parent:
                raise _not_found("Parent folder")
        return await self.folder_repo.update(folder, data)

    async def delete_folder(self, folder_id: uuid.UUID) -> None:
        folder = await self.get_folder(folder_id)
        await self.folder_repo.delete(folder)

    # ------------------------------------------------------------------
    # Documents
    # ------------------------------------------------------------------

    async def create_document(self, data: DocumentCreate) -> Document:
        if data.folder_id:
            folder = await self.folder_repo.get(data.folder_id, self.org_id)
            if not folder:
                raise _not_found("Folder")
        return await self.doc_repo.create(self.org_id, self.user_id, data)

    async def get_document(self, doc_id: uuid.UUID) -> Document:
        doc = await self.doc_repo.get(doc_id, self.org_id)
        if not doc:
            raise _not_found("Document")
        return doc

    async def list_documents(
        self,
        folder_id: Optional[uuid.UUID] = None,
        include_archived: bool = False,
        search: Optional[str] = None,
    ) -> List[Document]:
        return await self.doc_repo.list(
            self.org_id,
            folder_id=folder_id,
            include_archived=include_archived,
            search=search,
        )

    async def update_document(self, doc_id: uuid.UUID, data: DocumentUpdate) -> Document:
        doc = await self.get_document(doc_id)
        if data.folder_id:
            folder = await self.folder_repo.get(data.folder_id, self.org_id)
            if not folder:
                raise _not_found("Folder")
        return await self.doc_repo.update(doc, data, self.user_id)

    async def delete_document(self, doc_id: uuid.UUID) -> None:
        doc = await self.get_document(doc_id)
        # Clean up files in S3/MinIO
        if doc.file_key:
            storage_service.delete_file(doc.file_key)
        for v in doc.versions:
            if v.file_key and v.file_key != doc.file_key:
                storage_service.delete_file(v.file_key)
        await self.doc_repo.delete(doc)

    async def upload_document(
        self,
        file_bytes: bytes,
        filename: str,
        content_type: str,
        title: Optional[str] = None,
        folder_id: Optional[uuid.UUID] = None,
        content: Optional[str] = None,
    ) -> Document:
        """Upload a file to MinIO S3 and persist the associated Document and Version."""
        if folder_id:
            folder = await self.folder_repo.get(folder_id, self.org_id)
            if not folder:
                raise _not_found("Folder")

        doc_id = uuid.uuid4()
        file_key = storage_service.generate_file_key(str(self.org_id), str(doc_id), filename)
        storage_res = storage_service.upload_file(file_bytes, file_key, content_type)

        doc_data = DocumentCreate(
            title=title or filename,
            content=content,
            folder_id=folder_id,
            file_key=storage_res["key"],
            file_name=filename,
            file_size=storage_res["size"],
            mime_type=content_type,
            s3_bucket=storage_res["bucket"],
        )
        return await self.doc_repo.create(self.org_id, self.user_id, doc_data)

    async def upload_new_version(
        self,
        doc_id: uuid.UUID,
        file_bytes: bytes,
        filename: str,
        content_type: str,
        change_summary: Optional[str] = None,
    ) -> Document:
        """Upload a new version of an existing document's file."""
        doc = await self.get_document(doc_id)
        file_key = storage_service.generate_file_key(str(self.org_id), str(doc.id), filename)
        storage_res = storage_service.upload_file(file_bytes, file_key, content_type)

        update_data = DocumentUpdate(
            file_key=storage_res["key"],
            file_name=filename,
            file_size=storage_res["size"],
            mime_type=content_type,
            s3_bucket=storage_res["bucket"],
            change_summary=change_summary or f"Uploaded new file: {filename}",
        )
        return await self.doc_repo.update(doc, update_data, self.user_id)

    async def download_document_file(
        self, doc_id: uuid.UUID, version_id: Optional[uuid.UUID] = None
    ) -> tuple[bytes, str, int, str]:
        """Retrieve raw file content, content-type, size, and filename from MinIO/S3."""
        if version_id:
            version = await self.get_version(doc_id, version_id)
            if not version.file_key:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="This version has no attached file in storage",
                )
            content, ctype, clen = storage_service.download_file(version.file_key)
            return content, ctype, clen, version.file_name or "download"

        doc = await self.get_document(doc_id)
        if not doc.file_key:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="This document has no attached file in storage",
            )
        content, ctype, clen = storage_service.download_file(doc.file_key)
        return content, ctype, clen, doc.file_name or "download"

    async def get_presigned_download_url(
        self, doc_id: uuid.UUID, version_id: Optional[uuid.UUID] = None
    ) -> tuple[str, str]:
        """Generate a presigned GET URL for direct S3 download."""
        if version_id:
            version = await self.get_version(doc_id, version_id)
            if not version.file_key:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="This version has no attached file in storage",
                )
            url = storage_service.generate_presigned_url(version.file_key)
            return url, version.file_name or "download"

        doc = await self.get_document(doc_id)
        if not doc.file_key:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="This document has no attached file in storage",
            )
        url = storage_service.generate_presigned_url(doc.file_key)
        return url, doc.file_name or "download"

    # ------------------------------------------------------------------
    # Document Versions
    # ------------------------------------------------------------------

    async def list_versions(self, doc_id: uuid.UUID) -> List[DocumentVersion]:
        # Validate doc existence in org
        await self.get_document(doc_id)
        return await self.version_repo.list(doc_id, self.org_id)

    async def get_version(self, doc_id: uuid.UUID, version_id: uuid.UUID) -> DocumentVersion:
        await self.get_document(doc_id)
        version = await self.version_repo.get(version_id, self.org_id)
        if not version or version.document_id != doc_id:
            raise _not_found("Document version")
        return version
