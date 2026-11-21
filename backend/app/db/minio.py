"""MinIO / S3 object storage helper."""

from datetime import timedelta
import logging
import re
from typing import Optional

from minio import Minio

from app.core.config import get_settings

log = logging.getLogger("evalix.db.minio")
settings = get_settings()


def create_minio_client() -> Optional[Minio]:
    if not settings.enable_object_storage or not settings.minio_access_key or not settings.minio_secret_key:
        return None
    try:
        return Minio(
            settings.minio_endpoint,
            access_key=settings.minio_access_key,
            secret_key=settings.minio_secret_key,
            secure=settings.minio_secure,
        )
    except Exception as exc:
        log.warning("Failed to create MinIO client: %s", exc)
        return None


EVIDENCE_BUCKET = "proctoring-evidence"


def ensure_bucket(client: Minio) -> bool:
    import json
    try:
        for b in [settings.minio_bucket, EVIDENCE_BUCKET]:
            if not client.bucket_exists(b):
                client.make_bucket(b)

        # Enforce anonymous read policy for public assets (logos, avatars, public documents)
        read_policy = {
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Effect": "Allow",
                    "Principal": {"AWS": ["*"]},
                    "Action": ["s3:GetObject"],
                    "Resource": [f"arn:aws:s3:::{settings.minio_bucket}/*"],
                }
            ],
        }
        try:
            client.set_bucket_policy(settings.minio_bucket, json.dumps(read_policy))
        except Exception as pol_err:
            log.debug("MinIO bucket policy set error: %s", pol_err)

        return True
    except Exception as exc:
        log.warning("MinIO bucket creation/check failed: %s", exc)
        return False


def sanitize_name(filename: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_.-]", "_", filename)
    return cleaned[:100] or "resume.pdf"


def presign_upload(client: Minio, object_name: str, bucket: Optional[str] = None) -> str:
    target_bucket = bucket or settings.minio_bucket
    # When minio_public_url is specified (e.g. http://localhost:9000), AWS SigV4
    # requires the Host header in the signature to match what the browser sends.
    # We use a presigning Minio client configured with the public endpoint and region="us-east-1"
    # so the signed Host header matches the browser's request exactly.
    if settings.minio_public_url:
        pub_url = settings.minio_public_url.rstrip("/")
        pub_secure = pub_url.startswith("https://")
        pub_endpoint = re.sub(r"^https?://", "", pub_url)
        try:
            presign_client = Minio(
                pub_endpoint,
                access_key=settings.minio_access_key,
                secret_key=settings.minio_secret_key,
                secure=pub_secure,
                region="us-east-1",
            )
            return presign_client.presigned_put_object(
                target_bucket,
                object_name,
                expires=timedelta(seconds=settings.presign_expire_seconds),
            )
        except Exception as exc:
            log.warning("Presign with public client failed (%s) — falling back to standard client", exc)

    return client.presigned_put_object(
        target_bucket,
        object_name,
        expires=timedelta(seconds=settings.presign_expire_seconds),
    )


def upload_bytes(client: Minio, bucket: str, object_name: str, data: bytes, content_type: str = "image/jpeg") -> str:
    """Upload in-memory bytes directly to MinIO and return object name."""
    import io
    stream = io.BytesIO(data)
    client.put_object(
        bucket,
        object_name,
        stream,
        length=len(data),
        content_type=content_type,
    )
    return object_name
