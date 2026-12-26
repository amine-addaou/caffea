"""Unit tests for the transactional email delivery service."""

from __future__ import annotations

from email.message import EmailMessage

import pytest
from pydantic import SecretStr

from app.core.config import Settings
from app.services.email_service import (
    _render_branded_html,
    _render_notification_html,
    _resolve_safe_msgid_domain,
    resolve_email_provider,
    send_employee_invitation_email,
    send_notification_email,
    send_password_reset_email,
    send_verification_email,
)


def test_resolve_email_provider_auto_modes() -> None:
    disabled_settings = Settings(_env_file=None, app_env="preview", email_provider="auto")
    assert resolve_email_provider(disabled_settings) == "disabled"

    resend_settings = Settings(
        _env_file=None,
        app_env="preview",
        email_provider="auto",
        resend_api_key=SecretStr("re_test_key"),
    )
    assert resolve_email_provider(resend_settings) == "resend"

    smtp_settings = Settings(
        _env_file=None,
        app_env="preview",
        email_provider="auto",
        smtp_host="smtp.example.com",
    )
    assert resolve_email_provider(smtp_settings) == "smtp"


def test_mail_env_aliases_resolve_smtp_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MAIL_SERVER", "smtp.gmail.com")
    monkeypatch.setenv("MAIL_PORT", "587")
    monkeypatch.setenv("MAIL_USE_TLS", "True")
    monkeypatch.setenv("MAIL_USERNAME", "sender@example.com")
    monkeypatch.setenv("MAIL_PASSWORD", "app-password-placeholder")
    monkeypatch.setenv("MAIL_DEFAULT_SENDER", "Caffea <sender@example.com>")

    settings = Settings(_env_file=None, app_env="preview")

    assert resolve_email_provider(settings) == "smtp"
    assert settings.smtp_host == "smtp.gmail.com"
    assert settings.smtp_port == 587
    assert settings.smtp_use_tls is True
    assert settings.smtp_username == "sender@example.com"
    assert settings.smtp_password is not None
    assert settings.smtp_password.get_secret_value() == "app-password-placeholder"
    assert settings.email_from == "Caffea <sender@example.com>"


@pytest.mark.asyncio
async def test_smtp_dispatch_uses_starttls_and_login(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}

    class FakeSMTP:
        def __init__(self, host: str, port: int, timeout: float | None = None) -> None:
            captured["connection"] = (host, port, timeout)

        def __enter__(self) -> FakeSMTP:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def starttls(self) -> None:
            captured["starttls"] = True

        def login(self, username: str, password: str) -> None:
            captured["login"] = (username, password)

        def send_message(self, message: EmailMessage) -> None:
            captured["message"] = message

    monkeypatch.setattr("app.services.email_service.smtplib.SMTP", FakeSMTP)
    settings = Settings(
        _env_file=None,
        app_env="preview",
        smtp_host="smtp.gmail.com",
        smtp_port=587,
        smtp_username="sender@example.com",
        smtp_password=SecretStr("app-password-placeholder"),
        smtp_use_tls=True,
        email_from="Caffea <sender@example.com>",
    )

    status = await send_verification_email(
        settings=settings,
        to_email="owner@example.com",
        full_name="Test Owner",
        token="123456",
        locale="fr",
    )

    assert status == "sent"
    assert captured["connection"] == ("smtp.gmail.com", 587, 10.0)
    assert captured["starttls"] is True
    assert captured["login"] == ("sender@example.com", "app-password-placeholder")
    message = captured["message"]
    assert isinstance(message, EmailMessage)
    assert "CAFFÉA" in str(message["Subject"])
    assert message["Message-ID"] is not None and "@example.com" in str(message["Message-ID"])
    assert message["Reply-To"] == "Caffea <sender@example.com>"
    assert message["Date"] is not None
    assert message["Auto-Submitted"] == "auto-generated"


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
        settings=Settings(_env_file=None, app_env="test", email_provider="auto"),
        to_email="owner@example.com",
        full_name="Karim Mansouri",
        token="tok_1234567890abcdef",
        locale="fr",
    )
    assert dev_status == "dev_bypass"

    preview_status = await send_verification_email(
        settings=Settings(_env_file=None, app_env="preview", email_provider="auto"),
        to_email="owner@example.com",
        full_name="Karim Mansouri",
        token="tok_1234567890abcdef",
        locale="ar",
    )
    assert preview_status == "not_configured"


def test_safe_msgid_domain_avoids_forged_gmail_on_third_party_relay() -> None:
    # Brevo sending with a Gmail From address MUST NOT forge @gmail.com in Message-ID
    assert (
        _resolve_safe_msgid_domain("Caffea <owner@gmail.com>", "smtp-relay.brevo.com")
        == "smtp-relay.brevo.com"
    )
    # Google's own SMTP server may use gmail.com
    assert _resolve_safe_msgid_domain("Caffea <owner@gmail.com>", "smtp.gmail.com") == "gmail.com"
    # Custom authenticated domain keeps its own aligned domain
    assert (
        _resolve_safe_msgid_domain("CAFFÉA <no-reply@caffea.ma>", "smtp-relay.brevo.com")
        == "caffea.ma"
    )


def test_context_adapted_templates_for_all_email_types() -> None:
    notif_html = _render_notification_html(
        title="Alerte stock critique",
        greeting="Bonjour",
        full_name="Amine",
        body="Le stock d'Arabica est sous le seuil minimum.\nValidez la commande fournisseur.",
        severity="critical",
        cta_label="Ouvrir mon espace CAFFÉA",
        cta_url="https://caffea-ma.vercel.app/fr/dashboard",
        footer_note="Notification CAFFÉA",
        locale="fr",
    )
    assert "Action prioritaire" in notif_html
    assert "Ouvrir mon espace CAFFÉA" in notif_html
    assert "#A6442A" in notif_html
    # Never leaks raw unformatted severity token box like old template
    assert "[CRITICAL]" not in notif_html


@pytest.mark.asyncio
async def test_all_email_senders_dispatch_cleanly_in_dev_bypass() -> None:
    dev = Settings(_env_file=None, app_env="test", email_provider="auto")
    assert (
        await send_password_reset_email(
            settings=dev, to_email="u@example.com", full_name="Nadia", token="rst123", locale="ary"
        )
        == "dev_bypass"
    )
    assert (
        await send_employee_invitation_email(
            settings=dev,
            to_email="barista@example.com",
            role_name="Barista",
            organization_name="Café Atlas",
            token="inv123",
            locale="fr",
        )
        == "dev_bypass"
    )
    assert (
        await send_notification_email(
            settings=dev,
            to_email="owner@example.com",
            full_name="Amine",
            title="Rapport matinal",
            body="CA veille: 12 400 MAD.",
            severity="info",
            locale="fr",
        )
        == "dev_bypass"
    )
