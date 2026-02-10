"""
Upload Routes - File uploads to S3 with pre-signed URLs.
"""

from fastapi import APIRouter, HTTPException, Depends, UploadFile, File, Query
from typing import Optional
import uuid

from app.utils.security import get_current_user
from app.services.s3_service import S3Service

router = APIRouter(prefix="/uploads")


@router.post("/file")
async def upload_file(
    file: UploadFile = File(...),
    folder: str = Query("uploads", description="S3 folder path"),
    current_user: dict = Depends(get_current_user),
):
    """Upload a file directly to S3."""
    if file.size and file.size > 10 * 1024 * 1024:  # 10MB limit
        raise HTTPException(status_code=413, detail="File too large. Maximum size is 10MB.")

    content = await file.read()
    key = await S3Service.upload_file(
        file_content=content,
        filename=file.filename or "unknown",
        content_type=file.content_type or "application/octet-stream",
        folder=folder,
    )

    presigned_url = await S3Service.get_presigned_url(key)

    return {
        "key": key,
        "url": presigned_url,
        "filename": file.filename,
        "content_type": file.content_type,
    }


@router.get("/presigned-url")
async def get_presigned_download_url(
    key: str,
    current_user: dict = Depends(get_current_user),
):
    """Get a pre-signed URL for downloading a file."""
    url = await S3Service.get_presigned_url(key)
    return {"url": url}


@router.post("/presigned-upload")
async def get_presigned_upload_url(
    filename: str,
    content_type: str = "application/octet-stream",
    folder: str = "uploads",
    current_user: dict = Depends(get_current_user),
):
    """Get a pre-signed URL for direct client-side upload to S3."""
    ext = filename.rsplit(".", 1)[-1] if "." in filename else ""
    key = f"{folder}/{uuid.uuid4().hex}.{ext}" if ext else f"{folder}/{uuid.uuid4().hex}"

    url = await S3Service.get_upload_presigned_url(key, content_type)

    return {
        "upload_url": url,
        "key": key,
        "method": "PUT",
    }


@router.delete("/file")
async def delete_file(
    key: str,
    current_user: dict = Depends(get_current_user),
):
    """Delete a file from S3."""
    success = await S3Service.delete_file(key)
    if not success:
        raise HTTPException(status_code=500, detail="Failed to delete file")
    return {"message": "File deleted"}
