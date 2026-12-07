"""MinIO / S3 Object Storage Service.

Provides seamless asynchronous/synchronous file storage backed by MinIO/AWS S3
with local filesystem fallback when MinIO is not running.
"""
from __future__ import annotations

import io
import os
from pathlib import Path
from typing import Optional, Tuple
import urllib.parse

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError, EndpointConnectionError

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

# Fallback local directory for offline dev/tests
LOCAL_STORAGE_DIR = Path("./storage/uploads")


class StorageService:
    """Manages file persistence to MinIO/S3 with transparent local fallback."""

    def __init__(self) -> None:
        self.bucket = settings.S3_BUCKET
        self.endpoint_url = settings.S3_ENDPOINT
        self.access_key = settings.S3_ACCESS_KEY
        self.secret_key = settings.S3_SECRET_KEY
        self.region = settings.S3_REGION
        self._s3_client: Optional[boto3.client] = None
        self._is_s3_available: Optional[bool] = None

        # Ensure local fallback directory exists
        LOCAL_STORAGE_DIR.mkdir(parents=True, exist_ok=True)

    @property
    def client(self):
        if self._s3_client is None:
            endpoint = self.endpoint_url
            # If endpoint is docker hostname 'minio' but running outside docker, normalize to localhost
            if "minio:" in endpoint and not os.environ.get("RUNNING_IN_DOCKER"):
                # Check if localhost:9000 is reachable or keep configured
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
                    read_timeout=1,
                    retries={"max_attempts": 0},
                ),
            )
        return self._s3_client

    def is_connected(self) -> bool:
        """Verify if MinIO / S3 is currently reachable."""
        if self._is_s3_available is not None:
            return self._is_s3_available
        try:
            self.client.head_bucket(Bucket=self.bucket)
            self._is_s3_available = True
            return True
        except ClientError as e:
            error_code = e.response.get("Error", {}).get("Code")
            if error_code in ("404", "NoSuchBucket"):
                try:
                    self.client.create_bucket(Bucket=self.bucket)
                    self._is_s3_available = True
                    return True
                except Exception:
                    self._is_s3_available = False
                    return False
            self._is_s3_available = False
            return False
        except (EndpointConnectionError, Exception) as exc:
            logger.debug("MinIO S3 connection unavailable (%s), using local disk fallback", exc)
            self._is_s3_available = False
            return False

    def ensure_bucket(self) -> bool:
        """Ensure the target S3 bucket exists, creating it if needed."""
        try:
            self.client.head_bucket(Bucket=self.bucket)
            return True
        except ClientError as e:
            error_code = e.response.get("Error", {}).get("Code")
            if error_code in ("404", "NoSuchBucket"):
                try:
                    self.client.create_bucket(Bucket=self.bucket)
                    logger.info("Created MinIO S3 bucket: %s", self.bucket)
                    return True
                except Exception as exc:
                    logger.error("Failed creating S3 bucket %s: %s", self.bucket, exc)
                    return False
            return False
        except Exception:
            return False

    def upload_file(
        self,
        file_bytes: bytes,
        file_key: str,
        content_type: str = "application/octet-stream",
    ) -> dict:
        """Upload raw file bytes to S3/MinIO, falling back to local disk storage if offline."""
        clean_key = file_key.lstrip("/")

        if self.is_connected():
            try:
                self.client.put_object(
                    Bucket=self.bucket,
                    Key=clean_key,
                    Body=file_bytes,
                    ContentType=content_type,
                )
                logger.info("Uploaded object to MinIO S3: %s/%s", self.bucket, clean_key)
                return {
                    "bucket": self.bucket,
                    "key": clean_key,
                    "size": len(file_bytes),
                    "content_type": content_type,
                    "storage_backend": "s3",
                }
            except Exception as exc:
                logger.warning("MinIO S3 upload failed (%s). Falling back to local disk.", exc)

        # Fallback to local file storage
        local_path = LOCAL_STORAGE_DIR / clean_key
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.write_bytes(file_bytes)
        logger.info("Saved file to local storage fallback: %s", local_path)
        return {
            "bucket": "local-fallback",
            "key": clean_key,
            "size": len(file_bytes),
            "content_type": content_type,
            "storage_backend": "local",
        }

    def download_file(self, file_key: str) -> Tuple[bytes, str, int]:
        """Download file bytes, content_type, and content_length from S3 or local fallback."""
        clean_key = file_key.lstrip("/")

        if self.is_connected():
            try:
                resp = self.client.get_object(Bucket=self.bucket, Key=clean_key)
                content = resp["Body"].read()
                content_type = resp.get("ContentType", "application/octet-stream")
                return content, content_type, len(content)
            except Exception as exc:
                logger.debug("MinIO S3 get_object failed (%s), checking local disk fallback", exc)

        # Check local fallback
        local_path = LOCAL_STORAGE_DIR / clean_key
        if local_path.is_file():
            content = local_path.read_bytes()
            import mimetypes
            content_type, _ = mimetypes.guess_type(local_path.name)
            return content, content_type or "application/octet-stream", len(content)

        raise FileNotFoundError(f"File '{clean_key}' not found in S3 or local storage")

    def generate_presigned_url(self, file_key: str, expires_in: int = 3600) -> str:
        """Generate a presigned GET URL for direct S3 client download."""
        clean_key = file_key.lstrip("/")
        if self.is_connected():
            try:
                url = self.client.generate_presigned_url(
                    "get_object",
                    Params={"Bucket": self.bucket, "Key": clean_key},
                    ExpiresIn=expires_in,
                )
                return url
            except Exception as exc:
                logger.warning("Failed generating presigned URL: %s", exc)

        # Fallback direct API route URL
        return f"/api/v1/documents/raw/{urllib.parse.quote(clean_key)}"

    def delete_file(self, file_key: str) -> bool:
        """Delete file from S3 and local storage fallback."""
        clean_key = file_key.lstrip("/")
        deleted = False

        if self.is_connected():
            try:
                self.client.delete_object(Bucket=self.bucket, Key=clean_key)
                deleted = True
            except Exception as exc:
                logger.error("Failed to delete object from S3: %s", exc)

        local_path = LOCAL_STORAGE_DIR / clean_key
        if local_path.is_file():
            try:
                local_path.unlink()
                deleted = True
            except Exception as exc:
                logger.error("Failed to delete local fallback file: %s", exc)

        return deleted

    @staticmethod
    def generate_file_key(org_id: str, doc_id: str, filename: str) -> str:
        """Generate a standard hierarchical key for an organization document."""
        # Sanitize filename
        safe_filename = Path(filename).name.replace(" ", "_")
        return f"{org_id}/documents/{doc_id}/{safe_filename}"


storage_service = StorageService()
