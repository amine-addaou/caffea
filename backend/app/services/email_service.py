"""Transactional email delivery service (Resend HTTPS API + standard SMTP).

Supports verification codes and password recovery emails with localized templates
and strict non-disclosure of secrets or tokens in logs.
"""

from __future__ import annotations

import asyncio
import html
import logging
import smtplib
from email.message import EmailMessage
from email.utils import formatdate, make_msgid, parseaddr
from typing import Literal

import httpx

from app.core.config import Settings

logger = logging.getLogger(__name__)

EmailDeliveryStatus = Literal["sent", "dev_bypass", "not_configured", "failed"]


def resolve_email_provider(settings: Settings) -> Literal["disabled", "resend", "smtp"]:
    """Resolve the active transactional email provider from typed configuration."""
    if settings.email_provider == "disabled":
        return "disabled"
    if settings.email_provider == "resend":
        return "resend" if settings.resend_api_key is not None else "disabled"
    if settings.email_provider == "smtp":
        return "smtp" if settings.smtp_host else "disabled"

    # Auto-detection: prefer Resend HTTPS API when configured, else SMTP
    if settings.resend_api_key is not None and settings.resend_api_key.get_secret_value().strip():
        return "resend"
    if settings.smtp_host and settings.smtp_host.strip():
        return "smtp"
    return "disabled"


def _verification_copy(locale: str) -> dict[str, str]:
    if locale == "en":
        return {
            "subject": "CAFFÉA — Verify your email address",
            "heading": "Confirm your CAFFÉA account",
            "greeting": "Hello",
            "intro": (
                "Thank you for creating your CAFFÉA hospitality workspace. "
                "Enter the verification code below to activate your owner account:"
            ),
            "expiry": "This single-use verification code expires in 60 minutes.",
            "ignore": "If you did not request this account, you can safely ignore this email.",
        }
    if locale in ("ar", "ary"):
        return {
            "subject": "CAFFÉA — تأكيد بريدك الإلكتروني",
            "heading": "تأكيد حسابك على CAFFÉA",
            "greeting": "مرحباً",
            "intro": (
                "شكراً لإنشاء مساحة مقهاك على CAFFÉA. "
                "أدخل رمز التحقق أدناه لتفعيل حساب المالك الخاص بك:"
            ),
            "expiry": "هذا الرمز صالح للاستخدام مرة واحدة فقط وتنتهي صلاحيته خلال 60 دقيقة.",
            "ignore": "إذا لم تطلب إنشاء هذا الحساب، يمكنك تجاهل هذه الرسالة بأمان.",
        }
    return {
        "subject": "CAFFÉA — Vérifiez votre adresse e-mail",
        "heading": "Confirmez votre espace CAFFÉA",
        "greeting": "Bonjour",
        "intro": (
            "Merci d'avoir créé votre espace propriétaire CAFFÉA. "
            "Saisissez le code de vérification ci-dessous pour activer votre compte :"
        ),
        "expiry": "Ce code à usage unique expire dans 60 minutes.",
        "ignore": "Si vous n'êtes pas à l'origine de cette inscription, ignorez cet e-mail.",
    }


def _password_reset_copy(locale: str) -> dict[str, str]:
    if locale == "en":
        return {
            "subject": "CAFFÉA — Password recovery",
            "heading": "Reset your CAFFÉA password",
            "greeting": "Hello",
            "intro": (
                "A password recovery request was received for your account. "
                "Use the single-use code below to set a new password:"
            ),
            "expiry": "This single-use recovery code expires in 30 minutes.",
            "ignore": "If you did not request a password reset, your account remains secure.",
        }
    if locale in ("ar", "ary"):
        return {
            "subject": "CAFFÉA — استعادة كلمة المرور",
            "heading": "إعادة تعيين كلمة مرور CAFFÉA",
            "greeting": "مرحباً",
            "intro": (
                "تم استلام طلب لإعادة تعيين كلمة مرور حسابك. "
                "استخدم الرمز أدناه لتعيين كلمة مرور جديدة:"
            ),
            "expiry": "هذا الرمز صالح لمدة 30 دقيقة وللاستخدام مرة واحدة فقط.",
            "ignore": "إذا لم تطلب ذلك، يمكنك تجاهل هذه الرسالة وحسابك آمن.",
        }
    return {
        "subject": "CAFFÉA — Récupération de mot de passe",
        "heading": "Réinitialisez votre mot de passe CAFFÉA",
        "greeting": "Bonjour",
        "intro": (
            "Une demande de réinitialisation de mot de passe a été effectuée pour votre compte. "
            "Utilisez le code à usage unique ci-dessous :"
        ),
        "expiry": "Ce code à usage unique expire dans 30 minutes.",
        "ignore": "Si vous n'êtes pas à l'origine de cette demande, ignorez cet e-mail.",
    }


def _render_branded_html(
    *,
    heading: str,
    greeting: str,
    full_name: str,
    intro: str,
    token: str,
    expiry: str,
    ignore: str,
    is_rtl: bool,
) -> str:
    safe_name = html.escape(full_name)
    safe_heading = html.escape(heading)
    safe_intro = html.escape(intro)
    safe_token = html.escape(token)
    safe_expiry = html.escape(expiry)
    safe_ignore = html.escape(ignore)
    direction = "rtl" if is_rtl else "ltr"
    align = "right" if is_rtl else "left"

    body_style = (
        "margin:0;padding:32px 16px;background-color:#F6F1EA;"
        "font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;color:#1D1410;"
    )
    card_style = (
        "max-width:560px;margin:0 auto;background:#FFFFFF;"
        "border-radius:18px;border:1px solid #E8D9C5;overflow:hidden;"
    )
    header_style = (
        f"background:#260D06;padding:24px 28px;text-align:{align};"
        "border-bottom:2px solid #C8924C;"
    )
    brand_style = "font-size:20px;font-weight:700;letter-spacing:0.22em;color:#F3ECE1;"
    box_style = (
        "margin:0 0 20px;padding:16px 20px;background:#FBF7F1;"
        "border:1px solid #C8924C;border-radius:12px;text-align:center;"
    )
    code_style = (
        "font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:15px;"
        "font-weight:700;letter-spacing:0.06em;color:#260D06;word-break:break-all;"
    )

    return f"""<!DOCTYPE html>
<html lang="fr" dir="{direction}">
<body style="{body_style}">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="{card_style}">
    <tr>
      <td style="{header_style}">
        <span style="{brand_style}">CAFFÉA</span>
      </td>
    </tr>
    <tr>
      <td style="padding:28px;text-align:{align};">
        <h1 style="margin:0 0 12px;font-size:22px;color:#260D06;">{safe_heading}</h1>
        <p style="margin:0 0 14px;font-size:15px;line-height:1.6;color:#463932;">
          {html.escape(greeting)} <strong>{safe_name}</strong>,
        </p>
        <p style="margin:0 0 20px;font-size:15px;line-height:1.6;color:#463932;">
          {safe_intro}
        </p>
        <div style="{box_style}">
          <code style="{code_style}">{safe_token}</code>
        </div>
        <p style="margin:0 0 10px;font-size:13px;color:#6E5C52;">{safe_expiry}</p>
        <p style="margin:0;font-size:12px;color:#8D7B70;">{safe_ignore}</p>
      </td>
    </tr>
  </table>
</body>
</html>"""


async def _send_via_resend(
    *,
    settings: Settings,
    to_email: str,
    subject: str,
    html_body: str,
    text_body: str,
) -> EmailDeliveryStatus:
    assert settings.resend_api_key is not None
    api_key = settings.resend_api_key.get_secret_value().strip()
    try:
        async with httpx.AsyncClient(timeout=settings.email_timeout_seconds) as client:
            response = await client.post(
                "https://api.resend.com/emails",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "from": settings.email_from,
                    "to": [to_email],
                    "reply_to": settings.email_reply_to or settings.email_from,
                    "subject": subject,
                    "html": html_body,
                    "text": text_body,
                },
            )
            if 200 <= response.status_code < 300:
                logger.info(
                    "Transactional email dispatched via Resend (status=%s)",
                    response.status_code,
                )
                return "sent"
            logger.warning("Resend rejected transactional email (status=%s)", response.status_code)
            return "failed"
    except httpx.HTTPError:
        logger.warning("Network error while dispatching transactional email via Resend")
        return "failed"


def _send_via_smtp_sync(
    *,
    settings: Settings,
    to_email: str,
    subject: str,
    html_body: str,
    text_body: str,
) -> EmailDeliveryStatus:
    assert settings.smtp_host is not None
    msg = EmailMessage()
    msg["From"] = settings.email_from
    msg["To"] = to_email
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)
    sender_domain = parseaddr(settings.email_from)[1].rpartition("@")[2] or "caffea.local"
    msg["Message-ID"] = make_msgid(domain=sender_domain)
    msg["Reply-To"] = settings.email_reply_to or settings.email_from
    msg["Auto-Submitted"] = "auto-generated"
    msg["X-Auto-Response-Suppress"] = "All"
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")

    try:
        if settings.smtp_port == 465 and settings.smtp_use_tls:
            with smtplib.SMTP_SSL(
                settings.smtp_host, settings.smtp_port, timeout=settings.email_timeout_seconds
            ) as server:
                if settings.smtp_username and settings.smtp_password is not None:
                    server.login(settings.smtp_username, settings.smtp_password.get_secret_value())
                server.send_message(msg)
        else:
            with smtplib.SMTP(
                settings.smtp_host, settings.smtp_port, timeout=settings.email_timeout_seconds
            ) as server:
                if settings.smtp_use_tls:
                    server.starttls()
                if settings.smtp_username and settings.smtp_password is not None:
                    server.login(settings.smtp_username, settings.smtp_password.get_secret_value())
                server.send_message(msg)
        logger.info("Transactional email dispatched via SMTP")
        return "sent"
    except (smtplib.SMTPException, OSError):
        logger.warning("Failed to dispatch transactional email via SMTP")
        return "failed"


async def _dispatch_email(
    *,
    settings: Settings,
    to_email: str,
    subject: str,
    html_body: str,
    text_body: str,
) -> EmailDeliveryStatus:
    provider = resolve_email_provider(settings)
    if provider == "disabled":
        if settings.app_env in ("development", "test"):
            return "dev_bypass"
        logger.info("Transactional email skipped: no email provider configured")
        return "not_configured"
    if provider == "resend":
        return await _send_via_resend(
            settings=settings,
            to_email=to_email,
            subject=subject,
            html_body=html_body,
            text_body=text_body,
        )
    return await asyncio.to_thread(
        _send_via_smtp_sync,
        settings=settings,
        to_email=to_email,
        subject=subject,
        html_body=html_body,
        text_body=text_body,
    )


async def send_verification_email(
    *,
    settings: Settings,
    to_email: str,
    full_name: str,
    token: str,
    locale: str = "fr",
) -> EmailDeliveryStatus:
    """Send a localized single-use email verification message."""
    copy = _verification_copy(locale)
    text_body = (
        f"{copy['greeting']} {full_name},\n\n"
        f"{copy['intro']}\n\n"
        f"{token}\n\n"
        f"{copy['expiry']}\n"
        f"{copy['ignore']}\n"
    )
    html_body = _render_branded_html(
        heading=copy["heading"],
        greeting=copy["greeting"],
        full_name=full_name,
        intro=copy["intro"],
        token=token,
        expiry=copy["expiry"],
        ignore=copy["ignore"],
        is_rtl=locale in ("ar", "ary"),
    )
    return await _dispatch_email(
        settings=settings,
        to_email=to_email,
        subject=copy["subject"],
        html_body=html_body,
        text_body=text_body,
    )


async def send_password_reset_email(
    *,
    settings: Settings,
    to_email: str,
    full_name: str,
    token: str,
    locale: str = "fr",
) -> EmailDeliveryStatus:
    """Send a localized single-use password recovery message."""
    copy = _password_reset_copy(locale)
    text_body = (
        f"{copy['greeting']} {full_name},\n\n"
        f"{copy['intro']}\n\n"
        f"{token}\n\n"
        f"{copy['expiry']}\n"
        f"{copy['ignore']}\n"
    )
    html_body = _render_branded_html(
        heading=copy["heading"],
        greeting=copy["greeting"],
        full_name=full_name,
        intro=copy["intro"],
        token=token,
        expiry=copy["expiry"],
        ignore=copy["ignore"],
        is_rtl=locale in ("ar", "ary"),
    )
    return await _dispatch_email(
        settings=settings,
        to_email=to_email,
        subject=copy["subject"],
        html_body=html_body,
        text_body=text_body,
    )


async def send_notification_email(
    *,
    settings: Settings,
    to_email: str,
    full_name: str,
    title: str,
    body: str,
    severity: str = "info",
    locale: str = "fr",
) -> EmailDeliveryStatus:
    """Send a localized CAFFÉA operational/automation owner notification email."""
    greeting = (
        "Hello"
        if locale == "en"
        else "مرحباً"
        if locale in ("ar", "ary")
        else "Bonjour"
    )
    footer = (
        "Open your CAFFÉA dashboard to review or approve actions."
        if locale == "en"
        else "افتح لوحة تحكم CAFFÉA لمراجعة التفاصيل أو اعتماد الإجراءات."
        if locale in ("ar", "ary")
        else "Ouvrez votre espace CAFFÉA pour consulter les détails ou valider une action."
    )
    subject = f"CAFFÉA [{severity.upper()}] — {title}"
    text_body = f"{greeting} {full_name},\n\n{title}\n\n{body}\n\n{footer}\n"
    html_body = _render_branded_html(
        heading=title,
        greeting=greeting,
        full_name=full_name,
        intro=body,
        token=severity.upper(),
        expiry=footer,
        ignore=settings.public_app_url,
        is_rtl=locale in ("ar", "ary"),
    )
    return await _dispatch_email(
        settings=settings,
        to_email=to_email,
        subject=subject,
        html_body=html_body,
        text_body=text_body,
    )
