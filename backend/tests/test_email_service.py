"""Unit tests for the transactional email delivery service."""

from __future__ import annotations

import pytest
from pydantic import SecretStr

from app.core.config import Settings
from app.services.email_service import (
    _render_branded_html,
    resolve_email_provider,
    send_verification_email,
)


def test_resolve_email_provider_auto_modes() -> None:
    disabled_settings = Settings(app_env="preview", email_provider="auto")
    assert resolve_email_provider(disabled_settings) == "disabled"

    resend_settings = Settings(
        app_env="preview",
        email_provider="auto",
        resend_api_key=SecretStr("re_test_key"),
    )
    assert resolve_email_provider(resend_settings) == "resend"

    smtp_settings = Settings(
        app_env="preview",
        email_provider="auto",
        smtp_host="smtp.example.com",
    )
    assert resolve_email_provider(smtp_settings) == "smtp"


def test_render_branded_html_escapes_untrusted_name() -> None:
    rendered = _render_branded_html(
        heading="Confirmez votre espace",
        greeting="Bonjour",
        full_name='<script>alert("xss")</script>',
        intro="Code de vérification :",
        token="tok_1234567890abcdef",
        expiry="60 min",
        ignore="Ignorez si besoin.",
        is_rtl=False,
    )
    assert "<script>" not in rendered
    assert "&lt;script&gt;alert(&quot;xss&quot;)&lt;/script&gt;" in rendered
    assert "CAFFÉA" in rendered


@pytest.mark.asyncio
async def test_send_verification_email_unconfigured_modes() -> None:
    dev_status = await send_verification_email(
        settings=Settings(app_env="test", email_provider="auto"),
        to_email="owner@example.com",
        full_name="Karim Mansouri",
        token="tok_1234567890abcdef",
        locale="fr",
    )
    assert dev_status == "dev_bypass"

    preview_status = await send_verification_email(
        settings=Settings(app_env="preview", email_provider="auto"),
        to_email="owner@example.com",
        full_name="Karim Mansouri",
        token="tok_1234567890abcdef",
        locale="ar",
    )
    assert preview_status == "not_configured"
