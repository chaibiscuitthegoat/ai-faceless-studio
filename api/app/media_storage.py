import os
from functools import lru_cache
from typing import Any

import boto3
from botocore.config import Config


MAX_SIGNED_DOWNLOAD_TTL_SECONDS = 300


class MediaStorageNotConfigured(Exception):
    pass


def _settings() -> dict[str, str]:
    return {
        "bucket": os.getenv("S3_BUCKET", "").strip(),
        "region": os.getenv("S3_REGION", "auto").strip() or "auto",
        "endpoint": os.getenv("S3_ENDPOINT_URL", "").strip(),
        "access_key": os.getenv("S3_ACCESS_KEY_ID", "").strip(),
        "secret_key": os.getenv("S3_SECRET_ACCESS_KEY", "").strip(),
    }


def storage_status() -> dict[str, Any]:
    settings = _settings()
    configured = all((settings["bucket"], settings["access_key"], settings["secret_key"]))
    return {
        "configured": configured,
        "provider": "s3-compatible",
        "bucket_set": bool(settings["bucket"]),
        "endpoint_set": bool(settings["endpoint"]),
        "note": "Media objects are private. Downloads use short-lived signed URLs.",
    }


@lru_cache(maxsize=1)
def _client():
    settings = _settings()
    if not all((settings["bucket"], settings["access_key"], settings["secret_key"])):
        raise MediaStorageNotConfigured
    options: dict[str, Any] = {
        "service_name": "s3",
        "region_name": settings["region"],
        "aws_access_key_id": settings["access_key"],
        "aws_secret_access_key": settings["secret_key"],
        "config": Config(signature_version="s3v4"),
    }
    if settings["endpoint"]:
        options["endpoint_url"] = settings["endpoint"]
    return boto3.client(**options)


def upload_bytes(key: str, body: bytes, content_type: str) -> str:
    settings = _settings()
    if not storage_status()["configured"]:
        raise MediaStorageNotConfigured
    _client().put_object(
        Bucket=settings["bucket"],
        Key=key,
        Body=body,
        ContentType=content_type,
        ServerSideEncryption="AES256",
    )
    return key


def create_download_url(key: str, expires_seconds: int = MAX_SIGNED_DOWNLOAD_TTL_SECONDS) -> str:
    if isinstance(expires_seconds, bool) or not isinstance(expires_seconds, int) or not 1 <= expires_seconds <= MAX_SIGNED_DOWNLOAD_TTL_SECONDS:
        raise ValueError(f"Signed download URLs must expire within {MAX_SIGNED_DOWNLOAD_TTL_SECONDS} seconds.")
    if not key or key.startswith("/") or ".." in key.split("/"):
        raise ValueError("Invalid storage object key.")
    settings = _settings()
    if not storage_status()["configured"]:
        raise MediaStorageNotConfigured
    return _client().generate_presigned_url(
        "get_object",
        Params={"Bucket": settings["bucket"], "Key": key},
        ExpiresIn=expires_seconds,
    )


def delete_object(key: str) -> None:
    """Permanently delete a private object by its exact storage key."""
    settings = _settings()
    if not storage_status()["configured"]:
        raise MediaStorageNotConfigured
    if not key or key.startswith("/") or ".." in key.split("/"):
        raise ValueError("Invalid storage object key.")
    _client().delete_object(Bucket=settings["bucket"], Key=key)


def download_bytes(key: str, max_bytes: int = 500 * 1024 * 1024) -> bytes:
    """Read a bounded private object from the configured bucket."""
    settings = _settings()
    if not storage_status()["configured"]:
        raise MediaStorageNotConfigured
    if not key or key.startswith("/") or ".." in key.split("/"):
        raise ValueError("Invalid storage object key.")
    response = _client().get_object(Bucket=settings["bucket"], Key=key)
    body = response["Body"]
    chunks: list[bytes] = []
    total = 0
    try:
        while True:
            chunk = body.read(1024 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise ValueError("Source media exceeds the render input size limit.")
            chunks.append(chunk)
    finally:
        body.close()
    return b"".join(chunks)
