"""Transactional email delivery service (Resend HTTPS API + standard SMTP).

Official Project Author: Amine ADDAOU

Delivers luxury, context-adapted, multilingual (FR, EN, AR, Moroccan Darija)
transactional emails with anti-spam header hygiene and strict non-disclosure
of secrets or tokens in logs.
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

# Consumer webmail domains whose Message-ID MUST NOT be forged when sending via a 3rd-party relay
_CONSUMER_MAIL_DOMAINS: frozenset[str] = frozenset(
    {
        "gmail.com",
        "googlemail.com",
        "yahoo.com",
        "yahoo.fr",
        "hotmail.com",
        "hotmail.fr",
        "outlook.com",
        "live.com",
        "icloud.com",
    }
)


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


def _resolve_safe_msgid_domain(email_from: str, smtp_host: str | None) -> str:
    """Return an aligned Message-ID domain without forging consumer webmail hosts on relays."""
    sender_domain = parseaddr(email_from)[1].rpartition("@")[2].strip().lower()
    host = (smtp_host or "").strip().lower()
    if sender_domain in _CONSUMER_MAIL_DOMAINS:
        # Only use consumer domain if actually sending through that provider's own SMTP server
        if sender_domain == "gmail.com" and host.endswith("gmail.com"):
            return sender_domain
        return host or "caffea.local"
    return sender_domain or host or "caffea.local"


def _html_lang_for_locale(locale: str) -> str:
    if locale in ("ar", "ary"):
        return "ar"
    if locale == "en":
        return "en"
    return "fr"


def _verification_copy(locale: str) -> dict[str, str]:
    if locale == "en":
        return {
            "subject": "CAFFÉA — Your account confirmation code",
            "category": "ACCOUNT VERIFICATION",
            "preheader": "Confirm your CAFFÉA owner workspace with your single-use code.",
            "heading": "Confirm your email address",
            "greeting": "Hello",
            "intro": (
                "Welcome to CAFFÉA. To activate your private café workspace and secure your "
                "owner account, enter the single-use confirmation code below:"
            ),
            "code_label": "Confirmation code",
            "expiry": "Valid for 60 minutes · Single use only.",
            "ignore": (
                "If you did not create a CAFFÉA account, you can safely ignore this message. "
                "Our team will never ask you for your password."
            ),
        }
    if locale == "ary":
        return {
            "subject": "CAFFÉA — كود تأكيد حساب المقهى ديالك",
            "category": "تأكيد الحساب",
            "preheader": "دخل هاد الكود باش تفعّل فضاء CAFFÉA ديالك.",
            "heading": "أكّد البريد الإلكتروني ديالك",
            "greeting": "مرحباً",
            "intro": (
                "مرحباً بيك فـ CAFFÉA. باش تفعّل الفضاء الخاص بالمقهى ديالك وتأمّن حسابك، "
                "دخل هاد الكود اللي كيصلح مرة وحدة فقط:"
            ),
            "code_label": "كود التأكيد",
            "expiry": "صالح لمدة 60 دقيقة · للاستعمال مرة واحدة فقط.",
            "ignore": "إلى ماشي نتا اللي درتي هاد الطلب، تجاهل هاد الرسالة وحسابك كيبقى آمن.",
        }
    if locale == "ar":
        return {
            "subject": "CAFFÉA — رمز تأكيد حسابك",
            "category": "تأكيد الحساب",
            "preheader": "استخدم الرمز أدناه لتفعيل مساحة مقهاك على CAFFÉA.",
            "heading": "تأكيد بريدك الإلكتروني",
            "greeting": "مرحباً",
            "intro": (
                "مرحباً بك في CAFFÉA. لتفعيل مساحة مقهاك الخاصة وتأمين حساب المالك، "
                "يُرجى إدخال رمز التأكيد التالي:"
            ),
            "code_label": "رمز التأكيد",
            "expiry": "صالح لمدة 60 دقيقة · للاستخدام مرة واحدة فقط.",
            "ignore": "إذا لم تطلب إنشاء هذا الحساب، يمكنك تجاهل هذه الرسالة بأمان.",
        }
    return {
        "subject": "CAFFÉA — Votre code de confirmation",
        "category": "VÉRIFICATION DE COMPTE",
        "preheader": "Confirmez votre espace café CAFFÉA avec votre code à usage unique.",
        "heading": "Confirmez votre adresse e-mail",
        "greeting": "Bonjour",
        "intro": (
            "Bienvenue sur CAFFÉA. Pour activer votre espace privé et sécuriser votre compte "
            "propriétaire, saisissez le code de confirmation à usage unique ci-dessous :"
        ),
        "code_label": "Code de confirmation",
        "expiry": "Valable 60 minutes · À usage unique.",
        "ignore": (
            "Si vous n'êtes pas à l'origine de cette inscription, vous pouvez ignorer cet e-mail. "
            "L'équipe CAFFÉA ne vous demandera jamais votre mot de passe."
        ),
    }


def _password_reset_copy(locale: str) -> dict[str, str]:
    if locale == "en":
        return {
            "subject": "CAFFÉA — Password recovery code",
            "category": "ACCOUNT SECURITY",
            "preheader": "Use this single-use code within 30 minutes to reset your password.",
            "heading": "Reset your password",
            "greeting": "Hello",
            "intro": (
                "We received a request to reset the password for your CAFFÉA account. "
                "Enter the single-use security code below to choose a new password:"
            ),
            "code_label": "Recovery code",
            "expiry": "Valid for 30 minutes · Single use only.",
            "ignore": (
                "If you did not request a password reset, ignore this message — your current "
                "password remains unchanged and your account stays protected."
            ),
        }
    if locale == "ary":
        return {
            "subject": "CAFFÉA — استرجاع كلمة السر",
            "category": "أمان الحساب",
            "preheader": "استعمل هاد الكود خلال 30 دقيقة باش تبدل كلمة السر ديالك.",
            "heading": "بدّل كلمة السر ديالك",
            "greeting": "مرحباً",
            "intro": (
                "توصلنا بطلب باش تبدّل كلمة السر ديال حسابك فـ CAFFÉA. "
                "دخل هاد الكود باش تختار كلمة سر جديدة:"
            ),
            "code_label": "كود الاسترجاع",
            "expiry": "صالح لمدة 30 دقيقة · للاستعمال مرة واحدة فقط.",
            "ignore": "إلى ما طلبتيش هاد التغيير، تجاهل الرسالة وكلمة السر ديالك كتبقى كما هي.",
        }
    if locale == "ar":
        return {
            "subject": "CAFFÉA — رمز استعادة كلمة المرور",
            "category": "أمان الحساب",
            "preheader": "استخدم هذا الرمز خلال 30 دقيقة لتعيين كلمة مرور جديدة.",
            "heading": "إعادة تعيين كلمة المرور",
            "greeting": "مرحباً",
            "intro": (
                "تلقّينا طلباً لإعادة تعيين كلمة مرور حسابك على CAFFÉA. "
                "أدخل رمز الأمان أدناه لاختيار كلمة مرور جديدة:"
            ),
            "code_label": "رمز الاستعادة",
            "expiry": "صالح لمدة 30 دقيقة · للاستخدام مرة واحدة فقط.",
            "ignore": (
                "إذا لم تطلب تغيير كلمة المرور، تجاهل هذه الرسالة وستبقى كلمة مرورك الحالية آمنة."
            ),
        }
    return {
        "subject": "CAFFÉA — Réinitialisation de votre mot de passe",
        "category": "SÉCURITÉ DU COMPTE",
        "preheader": "Utilisez ce code dans les 30 minutes pour définir un nouveau mot de passe.",
        "heading": "Réinitialisez votre mot de passe",
        "greeting": "Bonjour",
        "intro": (
            "Nous avons reçu une demande de réinitialisation du mot de passe de votre compte "
            "CAFFÉA. Saisissez le code de sécurité à usage unique ci-dessous :"
        ),
        "code_label": "Code de sécurité",
        "expiry": "Valable 30 minutes · À usage unique.",
        "ignore": (
            "Si vous n'êtes pas à l'origine de cette demande, ignorez cet e-mail : votre mot de "
            "passe actuel reste inchangé et votre compte demeure sécurisé."
        ),
    }


def _invitation_copy(locale: str, *, role_name: str, organization_name: str) -> dict[str, str]:
    if locale == "en":
        return {
            "subject": f"CAFFÉA — Invitation to join {organization_name}",
            "category": "TEAM INVITATION",
            "preheader": f"You have been invited to join {organization_name} as {role_name}.",
            "heading": f"Join {organization_name} on CAFFÉA",
            "greeting": "Hello",
            "intro": (
                f"You have been invited to join {organization_name} on CAFFÉA with the role "
                f"{role_name}. Use the personal invitation code below to activate your access:"
            ),
            "code_label": "Invitation code",
            "cta_label": "Accept invitation",
            "expiry": "Single-use personal invitation. Do not forward this code.",
            "ignore": "If you were not expecting this invitation, you can safely ignore it.",
        }
    if locale in ("ar", "ary"):
        return {
            "subject": f"CAFFÉA — دعوة للانضمام إلى {organization_name}",
            "category": "دعوة الفريق",
            "preheader": f"تمت دعوتك للانضمام إلى {organization_name} بصفتك {role_name}.",
            "heading": f"انضم إلى {organization_name} على CAFFÉA",
            "greeting": "مرحباً",
            "intro": (
                f"تمت دعوتك للانضمام إلى فريق {organization_name} على منصة CAFFÉA بدور "
                f"{role_name}. استخدم رمز الدعوة الشخصي أدناه لتفعيل حسابك:"
            ),
            "code_label": "رمز الدعوة الشخصي",
            "cta_label": "قبول الدعوة",
            "expiry": "دعوة شخصية صالحة للاستخدام مرة واحدة فقط.",
            "ignore": "إذا لم تكن تتوقع هذه الدعوة، يمكنك تجاهل هذه الرسالة بأمان.",
        }
    return {
        "subject": f"CAFFÉA — Invitation à rejoindre {organization_name}",
        "category": "INVITATION ÉQUIPE",
        "preheader": (
            f"Vous êtes invité(e) à rejoindre {organization_name} en tant que {role_name}."
        ),
        "heading": f"Rejoignez {organization_name} sur CAFFÉA",
        "greeting": "Bonjour",
        "intro": (
            f"Vous avez été invité(e) à rejoindre l'espace {organization_name} sur CAFFÉA "
            f"avec le rôle {role_name}. Utilisez votre code d'invitation personnel ci-dessous :"
        ),
        "code_label": "Code d'invitation personnel",
        "cta_label": "Accepter mon invitation",
        "expiry": "Invitation personnelle à usage unique. Ne partagez pas ce code.",
        "ignore": "Si vous n'attendiez pas cette invitation, vous pouvez ignorer cet e-mail.",
    }


def _severity_meta(severity: str, locale: str) -> tuple[str, str, str]:
    """Return (localized badge label, accent hex, soft background hex) for notifications."""
    sev = severity.strip().lower()
    if sev in ("critical", "high", "error"):
        label = (
            "Action prioritaire"
            if locale == "fr"
            else "Priority Action"
            if locale == "en"
            else "إجراء عاجل"
        )
        return label, "#A6442A", "#FDF3F0"
    if sev in ("warning", "medium"):
        label = (
            "Point d'attention"
            if locale == "fr"
            else "Attention Needed"
            if locale == "en"
            else "تنبيه تشغيلي"
        )
        return label, "#B57C32", "#FDF8EF"
    label = (
        "Briefing & Activité"
        if locale == "fr"
        else "Operations Update"
        if locale == "en"
        else "تحديث تشغيلي"
    )
    return label, "#3F6A4F", "#F2F7F4"


def _render_editorial_email_shell(
    *,
    html_lang: str,
    is_rtl: bool,
    category: str,
    preheader: str,
    heading: str,
    greeting: str,
    full_name: str,
    body_blocks_html: str,
    footer_note: str,
    accent_color: str = "#C8924C",
) -> str:
    """Render a clean, table-based luxury CAFFÉA email layout safe across all clients."""
    direction = "rtl" if is_rtl else "ltr"
    align = "right" if is_rtl else "left"
    font_family = (
        "Tahoma,Arial,'Segoe UI',sans-serif"
        if is_rtl
        else "-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"
    )
    serif_family = (
        font_family if is_rtl else "Georgia,'Times New Roman',Times,serif"
    )
    safe_category = html.escape(category)
    safe_preheader = html.escape(preheader)
    safe_heading = html.escape(heading)
    safe_greeting = html.escape(greeting)
    safe_name = html.escape(full_name)
    safe_footer = html.escape(footer_note)

    preheader_style = (
        "display:none;font-size:1px;line-height:1px;max-height:0;"
        "max-width:0;opacity:0;overflow:hidden;"
    )
    outer_style = "background-color:#F4EFE8;padding:32px 16px;"
    card_style = (
        "max-width:580px;background-color:#FFFFFF;border-radius:16px;"
        "border:1px solid #E5D7C3;overflow:hidden;"
    )
    header_style = (
        f"background-color:#260D06;padding:26px 32px;text-align:{align};"
        f"border-bottom:3px solid {accent_color};"
    )
    brand_style = (
        f"font-family:{serif_family};font-size:22px;font-weight:700;"
        "letter-spacing:0.22em;color:#F6EFE6;"
    )
    cat_style = (
        "margin-top:6px;font-size:11px;font-weight:600;letter-spacing:0.14em;"
        "color:#D6A662;text-transform:uppercase;"
    )
    h1_style = (
        f"margin:0 0 14px;font-family:{serif_family};font-size:24px;"
        "line-height:1.3;font-weight:700;color:#260D06;"
    )
    footer_td_style = (
        f"background-color:#FAF6F0;padding:20px 32px;"
        f"border-top:1px solid #EDE2D2;text-align:{align};"
    )

    return f"""<!DOCTYPE html>
<html lang="{html_lang}" dir="{direction}">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width,initial-scale=1" />
  <title>{safe_heading}</title>
</head>
<body style="margin:0;padding:0;background-color:#F4EFE8;font-family:{font_family};color:#1E1410;">
  <div style="{preheader_style}">
    {safe_preheader}
  </div>
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="{outer_style}">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0"
               style="{card_style}">
          <tr>
            <td style="{header_style}">
              <div style="{brand_style}">CAFFÉA</div>
              <div style="{cat_style}">{safe_category}</div>
            </td>
          </tr>
          <tr>
            <td style="padding:32px 32px 26px;text-align:{align};">
              <h1 style="{h1_style}">{safe_heading}</h1>
              <p style="margin:0 0 16px;font-size:15px;line-height:1.65;color:#3D2F28;">
                {safe_greeting} <strong style="color:#1E1410;">{safe_name}</strong>,
              </p>
              {body_blocks_html}
            </td>
          </tr>
          <tr>
            <td style="{footer_td_style}">
              <p style="margin:0 0 6px;font-size:12px;line-height:1.55;color:#6E5C52;">
                {safe_footer}
              </p>
              <p style="margin:0;font-size:11px;color:#9B887C;">
                CAFFÉA · Plateforme de gestion &amp; pilotage pour maisons de café
              </p>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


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
    category: str = "CAFFÉA",
    preheader: str = "",
    code_label: str = "Code",
    accent_color: str = "#C8924C",
    cta_label: str | None = None,
    cta_url: str | None = None,
    html_lang: str | None = None,
) -> str:
    """Render a luxury code-centric transactional email (verification, reset, invitation)."""
    safe_intro = html.escape(intro)
    safe_token = html.escape(token)
    safe_expiry = html.escape(expiry)
    safe_code_label = html.escape(code_label)
    lang = html_lang or ("ar" if is_rtl else "fr")

    cta_html = ""
    if cta_label and cta_url:
        cta_html = (
            f'<div style="margin:22px 0 18px;text-align:center;">'
            f'<a href="{html.escape(cta_url, quote=True)}" '
            f'style="display:inline-block;padding:13px 28px;background-color:#260D06;'
            f'color:#F6EFE6;text-decoration:none;border-radius:10px;font-size:14px;'
            f'font-weight:600;border:1px solid #C8924C;">{html.escape(cta_label)}</a>'
            f"</div>"
        )

    code_box_style = (
        f"margin:0 0 20px;background-color:#FBF7F1;"
        f"border:1px solid {accent_color};border-radius:12px;"
    )
    code_lbl_style = (
        "font-size:11px;font-weight:600;letter-spacing:0.12em;"
        "text-transform:uppercase;color:#7A6254;margin-bottom:8px;"
    )
    code_val_style = (
        "font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;"
        "font-size:18px;font-weight:700;letter-spacing:0.10em;"
        "color:#260D06;word-break:break-all;"
    )
    body_html = f"""
      <p style="margin:0 0 22px;font-size:15px;line-height:1.65;color:#4A3A32;">
        {safe_intro}
      </p>
      <table role="presentation" width="100%" cellspacing="0" cellpadding="0"
             style="{code_box_style}">
        <tr>
          <td style="padding:18px 20px;text-align:center;">
            <div style="{code_lbl_style}">{safe_code_label}</div>
            <div style="{code_val_style}">{safe_token}</div>
          </td>
        </tr>
      </table>
      {cta_html}
      <p style="margin:0;font-size:13px;line-height:1.6;color:#6E5C52;">
        {safe_expiry}
      </p>
    """
    return _render_editorial_email_shell(
        html_lang=lang,
        is_rtl=is_rtl,
        category=category,
        preheader=preheader or intro,
        heading=heading,
        greeting=greeting,
        full_name=full_name,
        body_blocks_html=body_html,
        footer_note=ignore,
        accent_color=accent_color,
    )


def _render_notification_html(
    *,
    title: str,
    greeting: str,
    full_name: str,
    body: str,
    severity: str,
    cta_label: str,
    cta_url: str,
    footer_note: str,
    locale: str,
) -> str:
    """Render a dedicated executive operational alert / daily briefing email."""
    is_rtl = locale in ("ar", "ary")
    badge_label, accent, soft_bg = _severity_meta(severity, locale)
    border_side = "border-right" if is_rtl else "border-left"
    paragraphs = [line.strip() for line in body.splitlines() if line.strip()]
    p_style = "margin:0 0 10px;font-size:14.5px;line-height:1.65;color:#2E221C;"
    formatted_body = (
        "".join(f'<p style="{p_style}">{html.escape(p)}</p>' for p in paragraphs)
        or f'<p style="{p_style}">{html.escape(body)}</p>'
    )
    pill_style = (
        f"display:inline-block;padding:5px 12px;border-radius:999px;"
        f"background-color:{soft_bg};color:{accent};border:1px solid {accent};"
        "font-size:11px;font-weight:700;letter-spacing:0.06em;text-transform:uppercase;"
    )
    panel_style = (
        f"margin:0 0 24px;padding:18px 20px;background-color:{soft_bg};"
        f"{border_side}:4px solid {accent};border-radius:10px;"
    )
    btn_style = (
        "display:inline-block;padding:13px 28px;background-color:#260D06;"
        "color:#F6EFE6;text-decoration:none;border-radius:10px;font-size:14px;"
        "font-weight:600;border:1px solid #C8924C;"
    )

    body_html = f"""
      <div style="margin:0 0 18px;">
        <span style="{pill_style}">{html.escape(badge_label)}</span>
      </div>
      <div style="{panel_style}">
        {formatted_body}
      </div>
      <div style="margin:0 0 8px;text-align:center;">
        <a href="{html.escape(cta_url, quote=True)}" style="{btn_style}">
          {html.escape(cta_label)}
        </a>
      </div>
    """
    return _render_editorial_email_shell(
        html_lang=_html_lang_for_locale(locale),
        is_rtl=is_rtl,
        category=badge_label,
        preheader=body[:120],
        heading=title,
        greeting=greeting,
        full_name=full_name,
        body_blocks_html=body_html,
        footer_note=footer_note,
        accent_color=accent,
    )


async def _send_via_resend(
    *,
    settings: Settings,
    to_email: str,
    subject: str,
    html_body: str,
    text_body: str,
    locale: str = "fr",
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
                    "headers": {
                        "Auto-Submitted": "auto-generated",
                        "X-Auto-Response-Suppress": "All",
                        "Content-Language": _html_lang_for_locale(locale),
                    },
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
    locale: str = "fr",
) -> EmailDeliveryStatus:
    assert settings.smtp_host is not None
    msg = EmailMessage()
    msg["From"] = settings.email_from
    msg["To"] = to_email
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)
    msgid_domain = _resolve_safe_msgid_domain(settings.email_from, settings.smtp_host)
    msg["Message-ID"] = make_msgid(domain=msgid_domain)
    msg["Reply-To"] = settings.email_reply_to or settings.email_from
    msg["Content-Language"] = _html_lang_for_locale(locale)
    msg["Auto-Submitted"] = "auto-generated"
    msg["X-Auto-Response-Suppress"] = "All"
    msg.set_content(text_body, subtype="plain", charset="utf-8")
    msg.add_alternative(html_body, subtype="html", charset="utf-8")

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
    locale: str = "fr",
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
            locale=locale,
        )
    return await asyncio.to_thread(
        _send_via_smtp_sync,
        settings=settings,
        to_email=to_email,
        subject=subject,
        html_body=html_body,
        text_body=text_body,
        locale=locale,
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
        f"CAFFÉA — {copy['heading']}\n\n"
        f"{copy['greeting']} {full_name},\n\n"
        f"{copy['intro']}\n\n"
        f"{copy['code_label']} : {token}\n\n"
        f"{copy['expiry']}\n\n"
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
        category=copy["category"],
        preheader=copy["preheader"],
        code_label=copy["code_label"],
        accent_color="#C8924C",
        html_lang=_html_lang_for_locale(locale),
    )
    return await _dispatch_email(
        settings=settings,
        to_email=to_email,
        subject=copy["subject"],
        html_body=html_body,
        text_body=text_body,
        locale=locale,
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
        f"CAFFÉA — {copy['heading']}\n\n"
        f"{copy['greeting']} {full_name},\n\n"
        f"{copy['intro']}\n\n"
        f"{copy['code_label']} : {token}\n\n"
        f"{copy['expiry']}\n\n"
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
        category=copy["category"],
        preheader=copy["preheader"],
        code_label=copy["code_label"],
        accent_color="#A6442A",
        html_lang=_html_lang_for_locale(locale),
    )
    return await _dispatch_email(
        settings=settings,
        to_email=to_email,
        subject=copy["subject"],
        html_body=html_body,
        text_body=text_body,
        locale=locale,
    )


async def send_employee_invitation_email(
    *,
    settings: Settings,
    to_email: str,
    role_name: str,
    organization_name: str,
    token: str,
    locale: str = "fr",
) -> EmailDeliveryStatus:
    """Send a branded single-use team invitation email with direct acceptance link."""
    copy = _invitation_copy(locale, role_name=role_name, organization_name=organization_name)
    safe_loc = locale if locale in ("fr", "en", "ar", "ary") else "fr"
    accept_url = f"{settings.public_app_url.rstrip('/')}/{safe_loc}/invitations/accept"
    recipient_label = to_email.split("@")[0]

    text_body = (
        f"CAFFÉA — {copy['heading']}\n\n"
        f"{copy['greeting']} {recipient_label},\n\n"
        f"{copy['intro']}\n\n"
        f"{copy['code_label']} : {token}\n"
        f"{copy['cta_label']} : {accept_url}\n\n"
        f"{copy['expiry']}\n"
        f"{copy['ignore']}\n"
    )
    html_body = _render_branded_html(
        heading=copy["heading"],
        greeting=copy["greeting"],
        full_name=recipient_label,
        intro=copy["intro"],
        token=token,
        expiry=copy["expiry"],
        ignore=copy["ignore"],
        is_rtl=locale in ("ar", "ary"),
        category=copy["category"],
        preheader=copy["preheader"],
        code_label=copy["code_label"],
        accent_color="#3F6A4F",
        cta_label=copy["cta_label"],
        cta_url=accept_url,
        html_lang=_html_lang_for_locale(locale),
    )
    return await _dispatch_email(
        settings=settings,
        to_email=to_email,
        subject=copy["subject"],
        html_body=html_body,
        text_body=text_body,
        locale=locale,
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
    """Send a localized, context-adapted CAFFÉA operational/automation owner email."""
    safe_loc = locale if locale in ("fr", "en", "ar", "ary") else "fr"
    dashboard_url = f"{settings.public_app_url.rstrip('/')}/{safe_loc}/dashboard"

    greeting = (
        "Hello"
        if locale == "en"
        else "مرحباً"
        if locale in ("ar", "ary")
        else "Bonjour"
    )
    cta_label = (
        "Open my CAFFÉA workspace"
        if locale == "en"
        else "افتح مساحة CAFFÉA الخاصة بي"
        if locale in ("ar", "ary")
        else "Ouvrir mon espace CAFFÉA"
    )
    footer = (
        "You are receiving this operational notification according to your CAFFÉA alert settings."
        if locale == "en"
        else "تصلك هذه الرسالة التشغيلية وفقاً لإعدادات التنبيهات المفعّلة في حسابك على CAFFÉA."
        if locale in ("ar", "ary")
        else "Vous recevez cette notification opérationnelle selon vos préférences d'alerte CAFFÉA."
    )
    subject = f"CAFFÉA — {title}"
    text_body = (
        f"CAFFÉA — {title}\n\n"
        f"{greeting} {full_name},\n\n"
        f"{body}\n\n"
        f"{cta_label} : {dashboard_url}\n\n"
        f"{footer}\n"
    )
    html_body = _render_notification_html(
        title=title,
        greeting=greeting,
        full_name=full_name,
        body=body,
        severity=severity,
        cta_label=cta_label,
        cta_url=dashboard_url,
        footer_note=footer,
        locale=locale,
    )
    return await _dispatch_email(
        settings=settings,
        to_email=to_email,
        subject=subject,
        html_body=html_body,
        text_body=text_body,
        locale=locale,
    )


async def send_custom_html_email(
    *,
    settings: Settings,
    to_email: str,
    subject: str,
    html_body: str,
    text_body: str,
    locale: str = "fr",
) -> EmailDeliveryStatus:
    """Dispatch a custom branded HTML + plain-text email through the active mail provider."""
    return await _dispatch_email(
        settings=settings,
        to_email=to_email,
        subject=subject,
        html_body=html_body,
        text_body=text_body,
        locale=locale,
    )
