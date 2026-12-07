"""MinIO / S3 object storage with a local-filesystem fallback.

All methods are synchronous (boto3 is blocking); call them from async code via
``starlette.concurrency.run_in_threadpool`` so the event loop is never blocked.
"""
from __future__ import annotations

import mimetypes
import os
import time
import uuid
from pathlib import Path
from typing import Optional, Tuple

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

# How long to trust a cached "S3 is up/down" answer before probing again.
_AVAILABILITY_TTL_SECONDS = 30.0


class StorageService:
    """Persists files to MinIO/S3, falling back to local disk when S3 is unreachable."""

    def __init__(self, local_dir: Optional[str] = None) -> None:
        self.bucket = settings.S3_BUCKET
        self.endpoint_url = settings.S3_ENDPOINT
        self.access_key = settings.S3_ACCESS_KEY
        self.secret_key = settings.S3_SECRET_KEY
        self.region = settings.S3_REGION
        self.local_dir = Path(local_dir or settings.STORAGE_LOCAL_DIR).resolve()
        self._s3_client = None
        self._is_s3_available: Optional[bool] = None
        self._checked_at = 0.0

    # ------------------------------------------------------------------
    # Connection
    # ------------------------------------------------------------------

    @property
    def client(self):
        if self._s3_client is None:
            endpoint = self.endpoint_url
            # The compose hostname "minio" only resolves inside Docker.
            if "minio:" in endpoint and not os.environ.get("RUNNING_IN_DOCKER"):
                endpoint = endpoint.replace("minio:", "localhost:")
            self._s3_client = boto3.client(
                "s3",
                endpoint_url=endpoint,
                aws_access_key_id=self.access_key,
                aws_secret_access_key=self.secret_key,
                region_name=self.region,
                config=Config(
                    signature_version="s3v4",
                    connect_timeout=1,
                    read_timeout=5,
                    retries={"max_attempts": 0},
                ),
            )
        return self._s3_client

    def is_connected(self) -> bool:
        """Whether MinIO/S3 is reachable. The answer is cached for a short TTL, then re-probed."""
        if self._is_s3_available is not None and time.monotonic() - self._checked_at < _AVAILABILITY_TTL_SECONDS:
            return self._is_s3_available
        self._is_s3_available = self.ensure_bucket()
        self._checked_at = time.monotonic()
        if not self._is_s3_available:
            logger.debug("MinIO/S3 unavailable, using local disk fallback at %s", self.local_dir)
        return self._is_s3_available

    def ensure_bucket(self) -> bool:
        """Ensure the target bucket exists, creating it if needed. Returns False if S3 is unreachable."""
        try:
            self.client.head_bucket(Bucket=self.bucket)
            return True
        except ClientError as e:
            if e.response.get("Error", {}).get("Code") in ("404", "NoSuchBucket"):
                try:
                    self.client.create_bucket(Bucket=self.bucket)
                    logger.info("Created S3 bucket: %s", self.bucket)
                    return True
                except Exception as exc:  # noqa: BLE001
                    logger.error("Failed creating S3 bucket %s: %s", self.bucket, exc)
            return False
        except Exception:  # noqa: BLE001 - connection refused, DNS, timeout…
            return False

    # ------------------------------------------------------------------
    # Local fallback
    # ------------------------------------------------------------------

    def _local_path(self, file_key: str) -> Path:
        """Map a storage key to a path that is guaranteed to stay inside ``local_dir``."""
        path = (self.local_dir / file_key.lstrip("/")).resolve()
        if not path.is_relative_to(self.local_dir):
            raise ValueError(f"Invalid storage key: {file_key!r}")
        return path

    # ------------------------------------------------------------------
    # Operations
    # ------------------------------------------------------------------

    def upload_file(self, file_bytes: bytes, file_key: str, content_type: str = "application/octet-stream") -> dict:
        """Upload bytes to S3/MinIO, or to local disk if S3 is offline."""
        clean_key = file_key.lstrip("/")
        result = {"key": clean_key, "size": len(file_bytes), "content_type": content_type}

        if self.is_connected():
            try:
                self.client.put_object(Bucket=self.bucket, Key=clean_key, Body=file_bytes, ContentType=content_type)
                logger.info("Uploaded object to S3: %s/%s", self.bucket, clean_key)
                return {**result, "bucket": self.bucket, "storage_backend": "s3"}
            except Exception as exc:  # noqa: BLE001
                logger.warning("S3 upload failed (%s). Falling back to local disk.", exc)

        local_path = self._local_path(clean_key)
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.write_bytes(file_bytes)
        logger.info("Saved file to local storage fallback: %s", local_path)
        return {**result, "bucket": "local-fallback", "storage_backend": "local"}

    def download_file(self, file_key: str) -> Tuple[bytes, str, int]:
        """Return (bytes, content_type, length) from S3 or the local fallback."""
        clean_key = file_key.lstrip("/")

        if self.is_connected():
            try:
                resp = self.client.get_object(Bucket=self.bucket, Key=clean_key)
                content = resp["Body"].read()
                return content, resp.get("ContentType", "application/octet-stream"), len(content)
            except Exception as exc:  # noqa: BLE001
                logger.debug("S3 get_object failed (%s), checking local fallback", exc)

        local_path = self._local_path(clean_key)
        if local_path.is_file():
            content = local_path.read_bytes()
            content_type, _ = mimetypes.guess_type(local_path.name)
            return content, content_type or "application/octet-stream", len(content)

        raise FileNotFoundError(f"File '{clean_key}' not found in S3 or local storage")

    def generate_presigned_url(self, file_key: str, expires_in: int = 3600) -> Optional[str]:
        """Presigned S3 GET URL, or None when S3 is unavailable (callers fall back to the API download route)."""
        if not self.is_connected():
            return None
        try:
            return self.client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self.bucket, "Key": file_key.lstrip("/")},
                ExpiresIn=expires_in,
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("Failed generating presigned URL: %s", exc)
            return None

    def delete_file(self, file_key: str) -> bool:
        """Delete a file from S3 and from the local fallback (best effort)."""
        clean_key = file_key.lstrip("/")
        deleted = False

        if self.is_connected():
            try:
                self.client.delete_object(Bucket=self.bucket, Key=clean_key)
                deleted = True
            except Exception as exc:  # noqa: BLE001
                logger.error("Failed to delete object from S3: %s", exc)

        try:
            local_path = self._local_path(clean_key)
            if local_path.is_file():
                local_path.unlink()
                deleted = True
        except Exception as exc:  # noqa: BLE001
            logger.error("Failed to delete local fallback file: %s", exc)

        return deleted

    @staticmethod
    def generate_file_key(org_id: str, filename: str) -> str:
        """Build a unique key for one uploaded file.

        A fresh id per upload means a new version never overwrites an older
        version's object, even when the filename is the same.
        """
        safe_filename = Path(filename).name.replace(" ", "_") or "file"
        return f"{org_id}/documents/{uuid.uuid4().hex}/{safe_filename}"


storage_service = StorageService()
