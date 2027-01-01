"""Secure private file upload validation (magic bytes, size limits, safe keys, no traversal)."""

from __future__ import annotations

import hashlib
import os
import pathlib
import re
import tempfile
import uuid
from dataclasses import dataclass
from typing import Literal

from app.core.errors import AppError

MAX_EMPLOYEE_PHOTO_BYTES = 2 * 1024 * 1024  # 2 MiB strict ceiling
MAX_INVOICE_DOCUMENT_BYTES = 5 * 1024 * 1024  # 5 MiB strict ceiling
INVOICE_OCR_ROUTE = "/inventory/invoices/extract"
MAX_INVOICE_OCR_REQUEST_BYTES = MAX_INVOICE_DOCUMENT_BYTES + 16 * 1024
MAX_MENU_IMPORT_BYTES = 10 * 1024 * 1024  # 10 MiB ceiling for PDF/Word/Excel/Photo menus
MENU_AI_IMPORT_ROUTE = "/operations/menu/ai-import"
MAX_MENU_IMPORT_REQUEST_BYTES = MAX_MENU_IMPORT_BYTES + 64 * 1024

_ALLOWED_IMAGE_SIGNATURES: dict[str, tuple[str, str]] = {
    "jpeg": ("image/jpeg", ".jpg"),
    "png": ("image/png", ".png"),
    "webp": ("image/webp", ".webp"),
}


def detect_safe_invoice_type(data: bytes) -> tuple[str, str]:
    """Inspect binary magic bytes to permit only verified PDF, JPEG, PNG, or WebP invoices."""
    if len(data) < 8:
        raise AppError(
            code="invalid_invoice_file",
            title="Invalid Invoice File",
            detail="Uploaded invoice file is empty or truncated.",
            status_code=422,
        )
    if data[:5] == b"%PDF-":
        return ("application/pdf", ".pdf")
    try:
        return detect_safe_image_type(data)
    except AppError as exc:
        raise AppError(
            code="unsupported_invoice_format",
            title="Unsupported Invoice Format",
            detail="Only verified PDF, JPEG, PNG, and WebP invoice documents are permitted.",
            status_code=422,
        ) from exc


def validate_invoice_document(
    data: bytes,
    *,
    organization_id: uuid.UUID,
    original_filename: str | None,
    declared_content_type: str | None = None,
) -> ValidatedUpload:
    """Validate invoice file size, magic bytes, and construct a tenant-isolated storage key."""
    if len(data) > MAX_INVOICE_DOCUMENT_BYTES:
        raise AppError(
            code="file_too_large",
            title="File Too Large",
            detail="Invoice document must not exceed 5 MB.",
            status_code=413,
        )
    content_type, ext = detect_safe_invoice_type(data)
    _require_matching_content_type(declared_content_type, content_type)
    checksum = hashlib.sha256(data).hexdigest()
    safe_name = sanitize_filename(original_filename)
    storage_key = f"org/{organization_id}/supplier_invoice/{uuid.uuid4()}{ext}"
    return ValidatedUpload(
        content_type=content_type,
        extension=ext,
        size_bytes=len(data),
        sha256_checksum=checksum,
        sanitized_filename=safe_name,
        storage_key=storage_key,
    )


@dataclass(frozen=True)
class ValidatedUpload:
    content_type: str
    extension: str
    size_bytes: int
    sha256_checksum: str
    sanitized_filename: str
    storage_key: str


def detect_safe_image_type(data: bytes) -> tuple[str, str]:
    """Inspect binary file signatures (magic bytes) to reject spoofed MIME types and SVG/HTML."""
    if len(data) < 12:
        raise AppError(
            code="invalid_image_file",
            title="Invalid Image File",
            detail="Uploaded file is empty or truncated.",
            status_code=422,
        )
    if data[:3] == b"\xff\xd8\xff":
        return _ALLOWED_IMAGE_SIGNATURES["jpeg"]
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return _ALLOWED_IMAGE_SIGNATURES["png"]
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return _ALLOWED_IMAGE_SIGNATURES["webp"]
    raise AppError(
        code="unsupported_image_format",
        title="Unsupported Image Format",
        detail="Only verified JPEG, PNG, and WebP images are permitted.",
        status_code=422,
    )


def sanitize_filename(raw_name: str | None) -> str:
    """Strip path components and unsafe characters to prevent path traversal."""
    base = pathlib.PurePosixPath((raw_name or "upload").replace("\\", "/")).name
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._")
    return (cleaned or "upload")[:120]


def _require_matching_content_type(declared: str | None, detected: str) -> None:
    if declared is not None and declared.partition(";")[0].strip().lower() != detected:
        raise AppError(
            code="file_mime_mismatch",
            title="File Type Mismatch",
            detail="The file content does not match its declared MIME type.",
            status_code=422,
        )


def validate_private_image(
    data: bytes,
    *,
    organization_id: uuid.UUID,
    original_filename: str | None,
    category: Literal["employee_photo", "organization_logo"],
    declared_content_type: str | None = None,
) -> ValidatedUpload:
    """Validate photo size, magic bytes, and construct a tenant-isolated storage key."""
    if len(data) > MAX_EMPLOYEE_PHOTO_BYTES:
        raise AppError(
            code="file_too_large",
            title="File Too Large",
            detail="Private images must not exceed 2 MB.",
            status_code=413,
        )
    content_type, ext = detect_safe_image_type(data)
    _require_matching_content_type(declared_content_type, content_type)
    checksum = hashlib.sha256(data).hexdigest()
    safe_name = sanitize_filename(original_filename)
    storage_key = f"org/{organization_id}/{category}/{uuid.uuid4()}{ext}"
    return ValidatedUpload(
        content_type=content_type,
        extension=ext,
        size_bytes=len(data),
        sha256_checksum=checksum,
        sanitized_filename=safe_name,
        storage_key=storage_key,
    )


def _private_storage_root() -> pathlib.Path:
    configured = os.environ.get("LOCAL_PRIVATE_STORAGE_DIR")
    root = (
        pathlib.Path(configured)
        if configured
        else pathlib.Path(tempfile.gettempdir()) / "aci_private_storage"
    )
    root.mkdir(parents=True, exist_ok=True)
    return root.resolve()


def _resolve_safe_path(storage_key: str) -> pathlib.Path:
    root = _private_storage_root()
    candidate = (root / storage_key).resolve()
    if root not in candidate.parents:
        raise AppError(
            code="invalid_storage_key",
            title="Invalid Storage Path",
            detail="Storage key failed path containment validation.",
            status_code=400,
        )
    return candidate


def write_private_object(storage_key: str, data: bytes) -> None:
    """Write validated binary content inside the private non-public storage root."""
    target = _resolve_safe_path(storage_key)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)


def read_private_object(storage_key: str) -> bytes | None:
    """Read private object bytes after path containment verification."""
    target = _resolve_safe_path(storage_key)
    if not target.is_file():
        return None
    return target.read_bytes()
