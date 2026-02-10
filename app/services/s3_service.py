"""
S3 Service - AWS S3 file storage with pre-signed URLs for secure access.
"""

import logging
import uuid
from typing import Optional
import boto3
from botocore.exceptions import ClientError

from app.config import settings

logger = logging.getLogger(__name__)


class S3Service:
    """AWS S3 service for file uploads, downloads, and pre-signed URL generation."""

    _client = None

    @classmethod
    def _get_client(cls):
        if cls._client is None:
            cls._client = boto3.client(
                "s3",
                aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
                aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
                region_name=settings.AWS_REGION,
            )
        return cls._client

    @staticmethod
    async def upload_file(
        file_content: bytes,
        filename: str,
        content_type: str = "application/octet-stream",
        folder: str = "uploads",
    ) -> str:
        """Upload a file to S3 and return the object key."""
        client = S3Service._get_client()
        ext = filename.rsplit(".", 1)[-1] if "." in filename else ""
        key = f"{folder}/{uuid.uuid4().hex}.{ext}" if ext else f"{folder}/{uuid.uuid4().hex}"

        try:
            client.put_object(
                Bucket=settings.AWS_S3_BUCKET,
                Key=key,
                Body=file_content,
                ContentType=content_type,
            )
            logger.info(f"Uploaded file to S3: {key}")
            return key
        except ClientError as e:
            logger.error(f"S3 upload error: {e}")
            raise

    @staticmethod
    async def get_presigned_url(
        key: str,
        expiry: Optional[int] = None,
    ) -> str:
        """Generate a pre-signed URL for secure file access."""
        client = S3Service._get_client()
        try:
            url = client.generate_presigned_url(
                "get_object",
                Params={"Bucket": settings.AWS_S3_BUCKET, "Key": key},
                ExpiresIn=expiry or settings.S3_PRESIGNED_URL_EXPIRY,
            )
            return url
        except ClientError as e:
            logger.error(f"S3 presigned URL error: {e}")
            raise

    @staticmethod
    async def get_upload_presigned_url(
        key: str,
        content_type: str = "application/octet-stream",
        expiry: int = 3600,
    ) -> str:
        """Generate a pre-signed URL for direct client-side upload."""
        client = S3Service._get_client()
        try:
            url = client.generate_presigned_url(
                "put_object",
                Params={
                    "Bucket": settings.AWS_S3_BUCKET,
                    "Key": key,
                    "ContentType": content_type,
                },
                ExpiresIn=expiry,
            )
            return url
        except ClientError as e:
            logger.error(f"S3 upload presigned URL error: {e}")
            raise

    @staticmethod
    async def delete_file(key: str) -> bool:
        """Delete a file from S3."""
        client = S3Service._get_client()
        try:
            client.delete_object(Bucket=settings.AWS_S3_BUCKET, Key=key)
            return True
        except ClientError as e:
            logger.error(f"S3 delete error: {e}")
            return False
