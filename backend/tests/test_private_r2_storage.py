"""Private-file validation, authorization boundaries and SDK signing without cloud credentials."""

from contextlib import nullcontext
from dataclasses import replace
from pathlib import Path
from unittest.mock import AsyncMock, Mock
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import pytest
from botocore.stub import ANY, Stubber
from pydantic import SecretStr, ValidationError

from app.api.private_files import private_file_response
from app.core.config import Settings
from app.core.errors import AppError, ForbiddenError
from app.models.employees import FileMetadata
from app.security.file_storage import (
    MAX_INVOICE_DOCUMENT_BYTES,
    validate_invoice_document,
    validate_private_image,
    write_private_object,
)
from app.services import employee_service
from app.services import storage_service as storage
from app.services.automation_service import _automation_principal

PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR"
PDF = b"%PDF-1.7\n1 0 obj\n<<>>\nendobj\n"


@pytest.fixture()
def r2_settings() -> Settings:
    return Settings(
        _env_file=None,
        app_env="test",
        private_storage_backend="r2",
        r2_account_id="a" * 32,
        r2_bucket_name="test-private",
        r2_access_key_id=SecretStr("test-key"),
        r2_secret_access_key=SecretStr("test-secret"),
        r2_signed_url_ttl_seconds=420,
    )


@pytest.mark.parametrize("ttl", [299, 601])
def test_r2_ttl_must_be_between_five_and_ten_minutes(ttl: int) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, app_env="test", r2_signed_url_ttl_seconds=ttl)


def test_r2_requires_explicit_bucket_credentials() -> None:
    with pytest.raises(ValidationError, match="requires the account, bucket and credentials"):
        Settings(
            _env_file=None,
            app_env="test",
            private_storage_backend="r2",
            r2_account_id=None,
            r2_bucket_name=None,
            r2_access_key_id=None,
            r2_secret_access_key=None,
        )


def test_file_validation_rejects_spoofed_type_unsafe_format_and_oversize() -> None:
    org_id = uuid4()
    with pytest.raises(AppError) as mismatched:
        validate_private_image(
            PNG,
            organization_id=org_id,
            original_filename="photo.webp",
            category="employee_photo",
            declared_content_type="image/webp",
        )
    assert mismatched.value.code == "file_mime_mismatch"
    with pytest.raises(AppError) as unsafe:
        validate_private_image(
            b"<svg xmlns='http://www.w3.org/2000/svg'></svg>",
            organization_id=org_id,
            original_filename="logo.png",
            category="organization_logo",
            declared_content_type="image/png",
        )
    assert unsafe.value.status_code == 422
    with pytest.raises(AppError) as oversized:
        validate_invoice_document(
            PDF + bytes(MAX_INVOICE_DOCUMENT_BYTES),
            organization_id=org_id,
            original_filename="invoice.pdf",
            declared_content_type="application/pdf",
        )
    assert oversized.value.status_code == 413


async def test_sdk_upload_and_presigned_get_with_no_cloud_requests(
    monkeypatch: pytest.MonkeyPatch, r2_settings: Settings
) -> None:
    org_id = uuid4()
    upload = validate_invoice_document(
        PDF,
        organization_id=org_id,
        original_filename=r"..\folder\facture.pdf",
        declared_content_type="application/pdf",
    )
    client, bucket = storage._r2_client(r2_settings)
    monkeypatch.setattr(storage, "_r2_client", lambda settings: (client, bucket))
    monkeypatch.setattr(storage, "get_settings", lambda: r2_settings)
    db = Mock(flush=AsyncMock())

    with Stubber(client) as stub:
        stub.add_response(
            "put_object",
            {},
            {
                "Bucket": bucket,
                "Key": ANY,
                "Body": PDF,
                "ContentType": "application/pdf",
                "ContentDisposition": 'attachment; filename="facture.pdf"',
                "CacheControl": "private, no-store",
            },
        )
        metadata = await storage.store_private_upload(
            db,
            organization_id=org_id,
            user_id=uuid4(),
            category="supplier_invoice",
            upload=upload,
            data=PDF,
        )
        assert metadata.storage_key.startswith(f"org_{org_id}/supplier_invoice/")
        assert metadata.storage_key.endswith(".pdf")
        stub.add_response("head_object", {}, {"Bucket": bucket, "Key": metadata.storage_key})
        download = await storage.resolve_private_download(
            metadata, organization_id=org_id, category="supplier_invoice"
        )
        stub.assert_no_pending_responses()

    assert download is not None and download.signed_url is not None
    url = urlsplit(download.signed_url)
    assert url.scheme == "https"
    assert url.hostname == f"{r2_settings.r2_account_id}.r2.cloudflarestorage.com"
    assert url.path == f"/{bucket}/{metadata.storage_key}"
    query = parse_qs(url.query)
    assert query["X-Amz-Expires"] == ["420"]
    assert "/auto/s3/" in query["X-Amz-Credential"][0]
    response = private_file_response(download)
    assert response.status_code == 307
    assert response.headers["cache-control"] == "private, no-store"


async def test_legacy_photo_remains_readable_when_r2_is_enabled(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, r2_settings: Settings
) -> None:
    org_id = uuid4()
    upload = validate_private_image(
        PNG,
        organization_id=org_id,
        original_filename="photo.png",
        category="employee_photo",
        declared_content_type="image/png",
    )
    monkeypatch.setenv("LOCAL_PRIVATE_STORAGE_DIR", str(tmp_path))
    monkeypatch.setattr(storage, "get_settings", lambda: r2_settings)
    write_private_object(upload.storage_key, PNG)
    metadata = FileMetadata(
        organization_id=org_id,
        category="employee_photo",
        storage_key=upload.storage_key,
        content_type=upload.content_type,
    )
    download = await storage.resolve_private_download(
        metadata, organization_id=org_id, category="employee_photo"
    )
    assert download is not None and download.content == PNG and download.signed_url is None
    response = private_file_response(download)
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"


async def test_invalid_metadata_never_reaches_the_signer(monkeypatch: pytest.MonkeyPatch) -> None:
    org_id, other_org = uuid4(), uuid4()
    signer = Mock(side_effect=AssertionError("Unauthorised metadata must never be signed."))
    monkeypatch.setattr(storage, "_sign_download", signer)
    metadata = FileMetadata(
        organization_id=org_id,
        category="organization_logo",
        storage_key=f"org_{org_id}/organization_logo/{uuid4()}.png",
        content_type="image/png",
    )
    assert (
        await storage.resolve_private_download(
            metadata, organization_id=other_org, category="organization_logo"
        )
        is None
    )
    assert (
        await storage.resolve_private_download(
            metadata, organization_id=org_id, category="employee_photo"
        )
        is None
    )
    metadata.storage_key = f"org_{org_id}/organization_logo/../{uuid4()}.png"
    assert (
        await storage.resolve_private_download(
            metadata, organization_id=org_id, category="organization_logo"
        )
        is None
    )
    metadata.storage_key = f"org_{other_org}/organization_logo/{uuid4()}.png"
    assert (
        await storage.resolve_private_download(
            metadata, organization_id=org_id, category="organization_logo"
        )
        is None
    )
    signer.assert_not_called()


async def test_employee_branch_denial_happens_before_storage_access(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    org_id, user_id, branch_id = uuid4(), uuid4(), uuid4()
    employee = Mock(photo_file_id=uuid4(), branch_id=branch_id, organization_id=org_id)
    query = Mock()
    query.scalar_one_or_none.return_value = employee
    db = Mock(execute=AsyncMock(return_value=query))
    monkeypatch.setattr(
        employee_service, "tenant_scoped_session", lambda *args, **kwargs: nullcontext(db)
    )
    storage_access = AsyncMock()
    monkeypatch.setattr(employee_service, "resolve_private_download", storage_access)
    principal = replace(_automation_principal(org_id, user_id), all_branches=False)

    with pytest.raises(ForbiddenError):
        await employee_service.download_employee_photo(uuid4(), principal=principal)

    storage_access.assert_not_awaited()
