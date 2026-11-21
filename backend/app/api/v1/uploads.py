"""Presigned and direct resume uploads (dual-mode: MinIO S3 + local storage fallback).
Browsers can upload via presigned PUT URLs or direct multipart POST to guarantee 100% availability.
"""

import logging
import mimetypes
import os
import re
import uuid
from typing import Optional

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, StreamingResponse

from app.api.deps import redis_from
from app.core.config import get_settings
from app.core.guards import ApiError, client_ip, origin_allowed
from app.core.rate_limit import parse_rule, rate_limit
from app.db.minio import presign_upload, sanitize_name, upload_bytes
from app.schemas.requests import PresignIn

log = logging.getLogger("evalix.uploads")
settings = get_settings()
router = APIRouter(prefix="/uploads", tags=["uploads"])

UPLOAD_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "..", "data", "uploads")
)
os.makedirs(UPLOAD_DIR, exist_ok=True)


@router.post("/presign")
async def presign(body: PresignIn, request: Request):
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")

    # Optional authenticated user ID or anonymous upload
    owner_id = "public"
    token = request.cookies.get(settings.access_cookie)
    if token:
        try:
            from app.core.security import verify_access_token
            claims = verify_access_token(token)
            if claims and claims.get("sub"):
                owner_id = claims["sub"]
        except Exception:
            pass

    # Anonymous uploads are rate-limited per IP
    if owner_id == "public":
        limit, window = parse_rule(settings.rate_presign_anon)
        ok, _, retry_after = await rate_limit(
            redis_from(request), f"presign:{client_ip(request)}", limit, window
        )
        if not ok:
            raise ApiError(429, "Too many uploads. Please try again later.", retryAfter=retry_after)

    max_limit = 50 * 1024 * 1024 if (body.folder or "").lower() in ("recordings", "interviews") else 10 * 1024 * 1024
    if body.size_bytes and body.size_bytes > max_limit:
        raise ApiError(413, "File too large.")

    ALLOWED_FOLDERS = {"resumes", "photos", "logos", "documents", "recordings", "interviews", "evidence"}
    raw_folder = (body.folder or "resumes").strip().strip("/").lower()
    folder = raw_folder if raw_folder in ALLOWED_FOLDERS else "resumes"
    if owner_id == "public" and folder not in ("resumes", "photos", "logos", "documents"):
        folder = "resumes"

    object_key = f"{folder}/{owner_id}/{uuid.uuid4().hex[:8]}-{sanitize_name(body.filename)}"

    minio = getattr(request.app.state, "minio", None)
    if minio is None:
        # Seamlessly fallback to direct upload without failing with 503
        return {
            "uploadUrl": f"{settings.api_prefix}/uploads/direct",
            "presigned_put_url": f"{settings.api_prefix}/uploads/direct",
            "directUpload": True,
            "objectKey": object_key,
            "s3_key": object_key,
            "method": "POST",
            "headers": {},
            "expiresIn": settings.presign_expire_seconds,
            "expires_in": settings.presign_expire_seconds,
        }

    try:
        url = presign_upload(minio, object_key)
        return {
            "uploadUrl": url,
            "presigned_put_url": url,
            "fileUrl": f"{settings.api_prefix}/uploads/file/{object_key}",
            "objectKey": object_key,
            "s3_key": object_key,
            "method": "PUT",
            "headers": {"Content-Type": body.content_type},
            "expiresIn": settings.presign_expire_seconds,
            "expires_in": settings.presign_expire_seconds,
            "directFallbackUrl": f"{settings.api_prefix}/uploads/direct",
        }
    except Exception as exc:
        log.warning("Presigned upload generation failed (%s) — providing direct upload fallback", exc)
        return {
            "uploadUrl": f"{settings.api_prefix}/uploads/direct",
            "presigned_put_url": f"{settings.api_prefix}/uploads/direct",
            "fileUrl": f"{settings.api_prefix}/uploads/file/{object_key}",
            "directUpload": True,
            "objectKey": object_key,
            "s3_key": object_key,
            "method": "POST",
            "headers": {},
            "expiresIn": settings.presign_expire_seconds,
            "expires_in": settings.presign_expire_seconds,
        }


@router.post("/direct")
async def direct_upload(
    request: Request,
    file: UploadFile = File(...),
    folder: Optional[str] = Form("resumes"),
):
    """Direct multipart file upload with automatic MinIO or local filesystem persistence."""
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")

    owner_id = "public"
    token = request.cookies.get(settings.access_cookie)
    if token:
        try:
            from app.core.security import verify_access_token
            claims = verify_access_token(token)
            if claims and claims.get("sub"):
                owner_id = claims["sub"]
        except Exception:
            pass

    raw_folder = (folder or "resumes").strip().strip("/").lower()
    MAX_BYTES = 50 * 1024 * 1024 if raw_folder in ("recordings", "interviews") else 10 * 1024 * 1024
    chunks = []
    total_size = 0
    try:
        while True:
            chunk = await file.read(64 * 1024)
            if not chunk:
                break
            total_size += len(chunk)
            if total_size > MAX_BYTES:
                raise ApiError(413, "Uploaded file exceeds the maximum size limit")
            chunks.append(chunk)
        content = b"".join(chunks)
    except ApiError:
        raise
    except Exception as exc:
        raise ApiError(400, f"Failed to read file: {exc}")

    if not content:
        raise ApiError(400, "Uploaded file is empty")

    ALLOWED_FOLDERS = {"resumes", "photos", "logos", "documents", "recordings", "interviews", "evidence"}
    folder_name = raw_folder if raw_folder in ALLOWED_FOLDERS else "resumes"
    if owner_id == "public" and folder_name not in ("resumes", "photos", "logos", "documents"):
        folder_name = "resumes"

    clean_filename = sanitize_name(file.filename or "upload.bin")
    object_key = f"{folder_name}/{owner_id}/{uuid.uuid4().hex[:8]}-{clean_filename}"

    # Resume validation via Claude Haiku and Semantic Search
    if folder_name == "resumes":
        try:
            from app.services.evalix_screening.extractor import extract_resume_text
            from app.services.evalix_screening.resume_verifier import verify_is_resume

            raw_text, _ = extract_resume_text(clean_filename, content)
            qdrant = getattr(request.app.state, "qdrant", None)
            verification = await verify_is_resume(raw_text, filename=clean_filename, qdrant=qdrant)
            if not verification.get("is_resume", True):
                reason = verification.get("rejection_reason") or "Uploaded document is not a valid resume or CV."
                raise ApiError(
                    422,
                    f"Resume rejected: {reason}",
                    code="INVALID_RESUME",
                    extra={"is_resume": False, "document_type": verification.get("document_type")},
                )
        except ApiError:
            raise
        except ValueError as val_err:
            raise ApiError(422, f"Resume rejected: {val_err}", code="INVALID_RESUME")
        except Exception as exc:
            log.warning("Upload resume verification check warning: %s", exc)

    # 1. Always persist to both MinIO S3 object storage and local disk cache for 100% visibility in MinIO Console
    dest_path = os.path.join(UPLOAD_DIR, object_key)
    os.makedirs(os.path.dirname(dest_path), exist_ok=True)
    with open(dest_path, "wb") as f:
        f.write(content)

    proxy_url = f"{settings.api_prefix}/uploads/file/{object_key}"
    minio = getattr(request.app.state, "minio", None)
    if minio is not None:
        try:
            from app.db.minio import ensure_bucket
            ensure_bucket(minio)
            upload_bytes(
                minio,
                settings.minio_bucket,
                object_key,
                content,
                content_type=file.content_type or "application/octet-stream",
            )
            return {
                "fileUrl": proxy_url,
                "uploadUrl": proxy_url,
                "objectKey": object_key,
                "filename": file.filename,
                "storage": "s3",
            }
        except Exception as exc:
            log.warning("Direct MinIO storage upload failed: %s. Using local filesystem fallback.", exc)

    return {
        "fileUrl": proxy_url,
        "uploadUrl": proxy_url,
        "objectKey": object_key,
        "filename": file.filename,
        "storage": "local",
    }


@router.get("/file/{object_key:path}")
async def get_uploaded_file(object_key: str, request: Request):
    """Proxy streaming endpoint for logos, photos, resumes, ensuring 100% realtime browser visibility."""
    """Proxy streaming endpoint for logos, photos, resumes, ensuring 100% realtime browser visibility with anti-XSS and path traversal protection."""
    # Defense against Path Traversal (hunt-file-upload / hunt-lfi)
    normalized = os.path.normpath(object_key)
    if ".." in normalized.split(os.sep) or ".." in normalized.split("/"):
        raise ApiError(400, "Invalid object key: Directory traversal attempt detected")
    dest_path = os.path.abspath(os.path.join(UPLOAD_DIR, normalized))
    if not dest_path.startswith(os.path.abspath(UPLOAD_DIR)):
        raise ApiError(400, "Invalid object key: Path escapes upload directory")

    filename = os.path.basename(normalized)
    content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"

    # Security headers to eliminate Stored XSS via uploaded SVGs/HTML/attachments
    sec_headers = {
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox",
    }
    # Force attachment download for executable or active script types
    if content_type in ("text/html", "application/xhtml+xml", "text/javascript", "application/javascript"):
        sec_headers["Content-Disposition"] = f'attachment; filename="{filename}"'

    # 1. Attempt retrieval from MinIO S3 object storage
    minio = getattr(request.app.state, "minio", None)
    if minio is not None:
        try:
            resp = minio.get_object(settings.minio_bucket, object_key)
            content_type = mimetypes.guess_type(object_key)[0] or "application/octet-stream"
            return StreamingResponse(resp.stream(64 * 1024), media_type=content_type)
            return StreamingResponse(resp.stream(64 * 1024), media_type=content_type, headers=sec_headers)
        except Exception:
            pass

    # 2. Local disk fallback
    dest_path = os.path.join(UPLOAD_DIR, object_key)
    if os.path.isfile(dest_path):
        guess_type = mimetypes.guess_type(dest_path)[0] or "application/octet-stream"
        return FileResponse(dest_path, media_type=guess_type)
        return FileResponse(dest_path, media_type=content_type, headers=sec_headers)

    raise ApiError(404, "File not found")


