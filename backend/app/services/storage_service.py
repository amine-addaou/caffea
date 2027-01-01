"""Private file storage shared by tenant and restricted supplier workflows."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from botocore.exceptions import BotoCoreError, ClientError
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.models.employees import FileMetadata
from app.security.file_storage import (
    ValidatedUpload,
    read_private_object,
    sanitize_filename,
    write_private_object,
)

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client

FileCategory = Literal["employee_photo", "organization_logo", "supplier_invoice"]

_EXTENSIONS = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "application/pdf": ".pdf",
}
_OBJECT_ID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
_S3_KEY_PREFIX = "s3/"
PRIVATE_CACHE_CONTROL = "private, no-store"


@dataclass(frozen=True)
class PrivateFileDownload:
    content_type: str
    filename: str | None = None
    content: bytes = b""
    signed_url: str | None = None


def _storage_unavailable() -> AppError:
    return AppError(
        code="private_storage_unavailable",
        title="Private Storage Unavailable",
        detail="The private file store could not be reached. Try again later.",
        status_code=503,
    )


def _r2_client(settings: Settings) -> tuple[S3Client, str]:
    account_id = settings.r2_account_id
    bucket = settings.r2_bucket_name
    access_key = settings.r2_access_key_id
    secret_key = settings.r2_secret_access_key
    if not (settings.r2_is_configured and account_id and bucket and access_key and secret_key):
        raise _storage_unavailable()
    client = _make_s3_client(
        f"https://{account_id.lower()}.r2.cloudflarestorage.com", "auto", access_key, secret_key
    )
    return client, bucket


def _make_s3_client(
    endpoint: str, region: str, access_key: SecretStr, secret_key: SecretStr
) -> S3Client:
    # Loaded on first use: the SDK is slow to import and most requests never touch files.
    import boto3
    from botocore.config import Config

    return boto3.session.Session().client(
        "s3",
        endpoint_url=endpoint,
        region_name=region,
        aws_access_key_id=access_key.get_secret_value().strip(),
        aws_secret_access_key=secret_key.get_secret_value().strip(),
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            connect_timeout=3,
            read_timeout=8,
            retries={"mode": "standard", "total_max_attempts": 2},
            request_checksum_calculation="when_required",
            response_checksum_validation="when_required",
        ),
    )


def _object_store_client(settings: Settings, key: str) -> tuple[S3Client, str]:
    if not key.startswith(_S3_KEY_PREFIX):
        return _r2_client(settings)
    if not settings.s3_is_configured:
        raise _storage_unavailable()
    return (
        _make_s3_client(
            settings.s3_endpoint_url,
            settings.s3_region,
            settings.s3_access_key_id,
            settings.s3_secret_access_key,
        ),
        settings.s3_bucket_name,
    )


def _upload_to_object_store(
    settings: Settings, key: str, data: bytes, upload: ValidatedUpload, category: FileCategory
) -> None:
    try:
        client, bucket = _object_store_client(settings, key)
        disposition = (
            f'attachment; filename="{upload.sanitized_filename}"'
            if category == "supplier_invoice"
            else "inline"
        )
        client.put_object(
            Bucket=bucket,
            Key=key,
            Body=data,
            ContentType=upload.content_type,
            ContentDisposition=disposition,
            CacheControl=PRIVATE_CACHE_CONTROL,
        )
    except (BotoCoreError, ClientError):
        raise _storage_unavailable() from None


async def store_private_upload(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    user_id: uuid.UUID,
    category: FileCategory,
    upload: ValidatedUpload,
    data: bytes,
) -> FileMetadata:
    """Persist a validated upload and its tenant-scoped metadata."""
    settings = get_settings()
    object_name = f"{uuid.uuid4()}{upload.extension}"
    backend = settings.private_storage_backend
    tenant_prefix = {
        "local": f"org/{organization_id}",
        "r2": f"org_{organization_id}",
        "s3": f"{_S3_KEY_PREFIX}org_{organization_id}",
    }[backend]
    key = f"{tenant_prefix}/{category}/{object_name}"
    metadata = FileMetadata(
        organization_id=organization_id,
        uploaded_by_user_id=user_id,
        category=category,
        storage_key=key,
        original_filename_sanitized=upload.sanitized_filename,
        content_type=upload.content_type,
        size_bytes=upload.size_bytes,
        sha256_checksum=upload.sha256_checksum,
    )
    db.add(metadata)
    await db.flush()
    if backend in {"r2", "s3"}:
        await run_in_threadpool(_upload_to_object_store, settings, key, data, upload, category)
    else:
        try:
            await run_in_threadpool(write_private_object, key, data)
        except OSError:
            raise _storage_unavailable() from None
    return metadata


def _sign_download(settings: Settings, key: str) -> str | None:
    try:
        client, bucket = _object_store_client(settings, key)
        client.head_object(Bucket=bucket, Key=key)
        return client.generate_presigned_url(
            "get_object",
            Params={"Bucket": bucket, "Key": key},
            ExpiresIn=settings.r2_signed_url_ttl_seconds,
            HttpMethod="GET",
        )
    except ClientError as exc:
        if exc.response["Error"]["Code"] in {"404", "NotFound", "NoSuchKey"}:
            return None
        raise _storage_unavailable() from None
    except BotoCoreError:
        raise _storage_unavailable() from None


async def resolve_private_download(
    metadata: FileMetadata,
    *,
    organization_id: uuid.UUID,
    category: FileCategory,
) -> PrivateFileDownload | None:
    """Resolve an already authorized file. Bind its key to the tenant and expected category."""
    if metadata.organization_id != organization_id or metadata.category != category:
        return None
    extension = _EXTENSIONS.get(metadata.content_type)
    if extension is None or (extension == ".pdf" and category != "supplier_invoice"):
        return None
    key = metadata.storage_key
    cloud_prefix = f"org_{organization_id}/{category}/"
    local_prefix = f"org/{organization_id}/{category}/"
    filename = (
        sanitize_filename(metadata.original_filename_sanitized)
        if category == "supplier_invoice"
        else None
    )
    for prefix in (cloud_prefix, f"{_S3_KEY_PREFIX}{cloud_prefix}", local_prefix):
        if key.startswith(prefix):
            object_name = key[len(prefix) :]
            if not object_name.endswith(extension) or not _OBJECT_ID.fullmatch(
                object_name.removesuffix(extension)
            ):
                return None
            if prefix != local_prefix:
                url = await run_in_threadpool(_sign_download, get_settings(), key)
                if url is None:
                    return None
                return PrivateFileDownload(metadata.content_type, filename, signed_url=url)
            try:
                content = await run_in_threadpool(read_private_object, key)
            except OSError:
                raise _storage_unavailable() from None
            if content is None:
                return None
            return PrivateFileDownload(metadata.content_type, filename, content=content)
    return None
