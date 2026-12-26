#!/usr/bin/env python3
"""Send a real transactional test email through the configured provider.

Usage (from the repository root or backend/):
    python scripts/test_smtp.py recipient@example.com

Reads the same environment as the FastAPI backend (.env in cwd or parent).
Never prints passwords or tokens.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "backend"))

from app.core.config import Settings  # noqa: E402
from app.services.email_service import (  # noqa: E402
    resolve_email_provider,
    send_notification_email,
)


async def _main(recipient: str) -> int:
    settings = Settings()
    provider = resolve_email_provider(settings)
    print(
        f"email_provider={provider} host={settings.smtp_host or '-'} "
        f"port={settings.smtp_port} tls={settings.smtp_use_tls} "
        f"from={settings.email_from}"
    )
    if provider == "disabled":
        print("No email provider configured (set SMTP_HOST/MAIL_SERVER or RESEND_API_KEY).")
        return 2
    status = await send_notification_email(
        settings=settings,
        to_email=recipient,
        full_name="Test CAFFÉA",
        title="Test SMTP CAFFÉA",
        body=(
            "Si vous lisez cet e-mail, l'envoi transactionnel CAFFÉA "
            "(SMTP / Gmail App Password) est opérationnel."
        ),
        severity="info",
        locale="fr",
    )
    print(f"delivery_status={status}")
    return 0 if status == "sent" else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Send a CAFFÉA SMTP test email.")
    parser.add_argument("recipient", help="Destination email address")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(_main(args.recipient)))
