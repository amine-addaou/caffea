"""Opt-in validation of private downloads against a dedicated object storage bucket.

Configure a local PostgreSQL database ending in _test and an existing private bucket.
For MinIO, set RUN_S3_LIVE_TEST=1, CAFFEA_S3_TEST_BUCKET and the S3 settings.
For a hosted S3 service such as Backblaze B2, also set CAFFEA_S3_TEST_ENDPOINT to the
same value as S3_ENDPOINT_URL to confirm that the remote bucket is intended.
For Cloudflare R2, set RUN_R2_LIVE_TEST=1, CAFFEA_R2_TEST_BUCKET and the R2 settings.
The test waits for a signed URL to expire and removes its synthetic object.
"""

from __future__ import annotations

import asyncio
import base64
import logging
import os
from datetime import UTC, datetime, timedelta
from typing import Literal
from urllib.parse import parse_qs, urlsplit
from uuid import UUID

import httpx
import pytest
from botocore.exceptions import BotoCoreError, ClientError
from pydantic import ValidationError

from app.core.config import Settings
from app.main import create_app
from app.security.file_storage import ValidatedUpload
from app.services import storage_service as storage
from test_ilyas_workflows_live import _register_cafe

_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII="
)


async def _download(client: httpx.AsyncClient, url: str) -> httpx.Response:
    try:
        return await client.get(url)
    except httpx.RequestError:
        pytest.fail("The request to the test bucket failed.", pytrace=False)


@pytest.mark.parametrize(
    "backend",
    [
        pytest.param(
            name,
            marks=pytest.mark.skipif(
                os.environ.get(f"RUN_{name.upper()}_LIVE_TEST") != "1",
                reason=f"The live {name} test requires an explicitly selected test bucket.",
            ),
        )
        for name in ("r2", "s3")
    ],
)
async def test_photo_is_private_tenant_scoped_and_expires(
    api_client: httpx.AsyncClient,
    test_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    backend: Literal["r2", "s3"],
) -> None:
    database = urlsplit(test_settings.database_url)
    if database.hostname not in {"127.0.0.1", "localhost"} or not database.path.endswith("_test"):
        pytest.fail("Run this test with a dedicated local PostgreSQL test database.")

    expected_bucket = os.environ.get(f"CAFFEA_{backend.upper()}_TEST_BUCKET")
    try:
        settings = Settings(_env_file=None, app_env="test", private_storage_backend=backend)
    except ValidationError:
        pytest.fail("The dedicated test bucket settings are missing or invalid.", pytrace=False)
    if backend == "r2":
        bucket_name = settings.r2_bucket_name
        endpoint = f"https://{settings.r2_account_id}.r2.cloudflarestorage.com".lower()
        prefix = ""
    else:
        bucket_name = settings.s3_bucket_name
        endpoint = settings.s3_endpoint_url
        is_local = urlsplit(endpoint).hostname in {"localhost", "127.0.0.1", "::1"}
        if not is_local and endpoint != os.environ.get("CAFFEA_S3_TEST_ENDPOINT"):
            pytest.fail("A remote S3 endpoint must match CAFFEA_S3_TEST_ENDPOINT.")
        prefix = "s3/"
    if not expected_bucket or bucket_name != expected_bucket:
        pytest.fail("The configured bucket must match the explicitly selected test bucket.")
    for name in ("httpx", "httpcore", "botocore", "boto3"):
        monkeypatch.setattr(logging.getLogger(name), "level", logging.WARNING)
    monkeypatch.setattr(storage, "get_settings", lambda: settings)
    client, bucket = storage._object_store_client(settings, f"{prefix}org_")

    headers, org_id, _, branch_id = await _register_cafe(api_client)
    employee = await api_client.post(
        "/api/v1/employees",
        headers=headers,
        json={
            "employee_code": "R2-SMOKE",
            "full_name": "Synthetic Test Employee",
            "job_title": "Test Only",
            "branch_id": branch_id,
        },
    )
    if employee.status_code != 201:
        pytest.fail(f"Creating the synthetic employee returned HTTP {employee.status_code}.")
    url_path = f"/api/v1/employees/{UUID(employee.json()['id'])}/photo"
    transport = httpx.ASGITransport(app=create_app(test_settings))
    generated_keys: list[str] = []
    upload_to_object_store = storage._upload_to_object_store

    def capture_upload(
        config: Settings,
        key: str,
        data: bytes,
        upload: ValidatedUpload,
        category: storage.FileCategory,
    ) -> None:
        if not key.startswith(f"{prefix}org_{org_id}/employee_photo/"):
            raise AssertionError("The object is outside the test organization.")
        generated_keys.append(key)
        upload_to_object_store(config, key, data, upload, category)

    monkeypatch.setattr(storage, "_upload_to_object_store", capture_upload)
    try:
        uploaded = await api_client.post(
            url_path, headers=headers, files={"file": ("r2-smoke.png", _PNG, "image/png")}
        )
        if uploaded.status_code != 200 or len(generated_keys) != 1:
            pytest.fail(f"The upload to the test bucket returned HTTP {uploaded.status_code}.")

        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as other:
            await _register_cafe(other)
            denied = await other.get(url_path)
            if denied.status_code not in {403, 404} or "location" in denied.headers:
                pytest.fail("A different organization was not denied access to the employee file.")

        allowed = await api_client.get(url_path, follow_redirects=False)
        signed = allowed.headers.get("location", "")
        parts = urlsplit(signed)
        expected_origin = urlsplit(endpoint)
        if (
            allowed.status_code != 307
            or (parts.scheme, parts.netloc) != (expected_origin.scheme, expected_origin.netloc)
            or parts.path != f"/{bucket}/{generated_keys[0]}"
        ):
            pytest.fail("The authorized download did not return the expected private redirect.")
        query = parse_qs(parts.query)
        expiry = settings.r2_signed_url_ttl_seconds
        if query.get("X-Amz-Expires") != [str(expiry)]:
            pytest.fail("The generated URL does not use the application's configured lifetime.")
        issued_at = datetime.strptime(query["X-Amz-Date"][0], "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)

        async with httpx.AsyncClient(timeout=20, follow_redirects=False) as network:
            unsigned = await _download(network, parts._replace(query="").geturl())
            if unsigned.status_code not in {401, 403, 404}:
                pytest.fail("The test bucket allowed the unsigned download.")
            downloaded = await _download(network, signed)
            if downloaded.status_code != 200 or downloaded.content != _PNG:
                pytest.fail(
                    "The test bucket did not return the exact synthetic file with the signed URL."
                )
            deadline = issued_at + timedelta(seconds=expiry + 3)
            await asyncio.sleep(max(0, (deadline - datetime.now(UTC)).total_seconds()))
            expired = await _download(network, signed)
            if expired.status_code != 403:
                pytest.fail(f"The expired link unexpectedly returned HTTP {expired.status_code}.")
    finally:
        for key in generated_keys:
            try:
                await asyncio.to_thread(client.delete_object, Bucket=bucket, Key=key)
            except (BotoCoreError, ClientError):
                pytest.fail("Could not remove the synthetic object from the test bucket.")
