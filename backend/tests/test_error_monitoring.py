"""Sentry stays off by default and never receives customer data."""

from __future__ import annotations

import json
import uuid
from collections.abc import Iterator
from typing import Any

import pytest
import sentry_sdk
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sentry_sdk.envelope import Envelope
from sentry_sdk.transport import Transport

from app.core.config import Settings
from app.core.monitoring import configure_error_monitoring
from app.main import create_app

TEST_DSN = "https://public@sentry.invalid/1"


@pytest.fixture(autouse=True)
def _stop_sentry() -> Iterator[None]:
    yield
    sentry_sdk.get_global_scope().set_client(None)


@pytest.mark.parametrize("dsn", ["", "  ", "not-a-dsn"])
def test_monitoring_stays_off_without_a_valid_dsn(test_settings: Settings, dsn: str) -> None:
    settings = test_settings.model_copy(update={"sentry_dsn": SecretStr(dsn)})
    assert configure_error_monitoring(settings) is False
    assert not sentry_sdk.is_initialized()


async def test_unexpected_error_is_reported_without_customer_data(
    test_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[dict[str, Any]] = []

    class CapturingTransport(Transport):
        def capture_envelope(self, envelope: Envelope) -> None:
            event = envelope.get_event()
            if event is not None:
                events.append(dict(event))

    real_init = sentry_sdk.init

    def init_with_capture(**options: Any) -> None:
        real_init(**options, transport=CapturingTransport)

    monkeypatch.setattr("app.core.monitoring.sentry_sdk.init", init_with_capture)
    app = create_app(test_settings.model_copy(update={"sentry_dsn": SecretStr(TEST_DSN)}))

    # Random values, because Sentry includes source lines and would show literals written here.
    in_error, in_path, in_query, in_body, in_header, in_cookie = private_values = [
        uuid.uuid4().hex for _ in range(6)
    ]

    @app.post("/boom/{portal_token}")
    async def boom(portal_token: str) -> None:
        raise RuntimeError(f"row values: {in_error} {portal_token}")

    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://testserver"
    ) as client:
        response = await client.post(
            f"/boom/{in_path}?phone={in_query}",
            json={"name": in_body},
            headers={"Authorization": f"Bearer {in_header}", "Cookie": f"aci_session={in_cookie}"},
        )

    assert response.status_code == 500
    assert len(events) == 1
    event = events[0]
    assert event["exception"]["values"][-1]["type"] == "RuntimeError"
    assert event["exception"]["values"][-1]["stacktrace"]["frames"]
    request_id = response.json()["request_id"]
    assert request_id
    assert event["tags"]["request_id"] == request_id
    sent = json.dumps(event, default=str)
    assert not [value for value in private_values if value in sent]
