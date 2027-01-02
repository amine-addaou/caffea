"""Tests for Telegram Pro operational dispatch and QR menu active offer discounts."""

from __future__ import annotations

import uuid
from decimal import Decimal
from types import SimpleNamespace

import httpx
import pytest
from pydantic import SecretStr

from app.core.config import Settings
from app.core.errors import AppError
from app.integrations import telegram_dispatch
from app.schemas.phase4 import PublicOfferSummary
from app.services.operations_service import _resolve_public_order_offer


def _offer(
    *,
    name: str = "Happy Hour",
    discount: str = "20",
    promo_code: str | None = None,
    segment: str = "all_opted_in",
) -> PublicOfferSummary:
    return PublicOfferSummary(
        id=uuid.uuid4(),
        name=name,
        headline=name,
        message_body="Offre spéciale café",
        promo_code=promo_code,
        discount_percent=Decimal(discount),
        target_segment=segment,
        starts_at=None,
        ends_at=None,
        conditions_note=None,
    )


def test_telegram_dispatch_helpers_format_urls_usernames_and_chat_ids() -> None:
    assert telegram_dispatch.normalize_telegram_username("@Barista_Ali") == "Barista_Ali"
    assert (
        telegram_dispatch.normalize_telegram_username("https://t.me/Cafe_Team_1") == "Cafe_Team_1"
    )
    assert telegram_dispatch.normalize_telegram_username("ab") is None

    assert telegram_dispatch.format_international_digits("06 12 34 56 78") == "212612345678"
    assert telegram_dispatch.format_international_digits("+212612345678") == "212612345678"
    assert telegram_dispatch.format_international_digits("123") is None

    assert telegram_dispatch.parse_chat_id("123456789") == 123456789
    assert telegram_dispatch.parse_chat_id("-1001987654321") == -1001987654321
    assert telegram_dispatch.parse_chat_id("abc") is None
    assert telegram_dispatch.parse_chat_id(True) is None

    url_user = telegram_dispatch.build_telegram_url(
        message="Table T-04 prête", username="@serveur_ahmed", phone="+212600000000"
    )
    assert url_user is not None and url_user.startswith("https://t.me/serveur_ahmed?text=")

    url_phone = telegram_dispatch.build_telegram_url(
        message="Table T-04 prête", phone="0612345678"
    )
    assert url_phone is not None and url_phone.startswith("https://t.me/+212612345678?text=")

    url_handle_in_phone = telegram_dispatch.build_telegram_url(
        message="SAV Espresso", phone="@sav_maroc_tech"
    )
    assert url_handle_in_phone is not None and url_handle_in_phone.startswith(
        "https://t.me/sav_maroc_tech?text="
    )


async def test_telegram_dispatch_send_text_and_daily_report_format(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(
        _env_file=None,
        app_env="test",
        telegram_bot_token=SecretStr("123456789:ABCDEF_test_token_12345"),
    )
    assert telegram_dispatch.is_bot_push_configured(settings) is True

    sent_payloads: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "api.telegram.org"
        assert request.url.path.endswith("/sendMessage")
        sent_payloads.append(dict(request.headers))
        return httpx.Response(200, json={"ok": True, "result": {"message_id": 42}})

    real_async_client = httpx.AsyncClient

    def client_factory(*, timeout: float, follow_redirects: bool) -> httpx.AsyncClient:
        return real_async_client(
            transport=httpx.MockTransport(handler),
            timeout=timeout,
            follow_redirects=follow_redirects,
        )

    monkeypatch.setattr(httpx, "AsyncClient", client_factory)
    ok = await telegram_dispatch.send_telegram_text(settings, 987654321, "Test CAFFÉA Telegram")
    assert ok is True
    assert len(sent_payloads) == 1

    fake_report = SimpleNamespace(
        cafe_name="Café Atlas",
        report_date="2027-01-02",
        opening_hours_label="07:00 - 23:00",
        total_revenue="3450.00",
        currency="MAD",
        orders_count=84,
        qr_orders_count=31,
        pos_orders_count=53,
        cancelled_orders_count=1,
        average_ticket="41.07",
        people_entries_today=142,
        peak_occupancy=28,
        reservations_total=9,
        reservations_seated=8,
        low_stock_count=2,
        critical_stock_count=1,
        staff_on_time=5,
        shifts_scheduled=5,
        loyalty_points_awarded=340,
        average_rating_today="4.8",
        top_products=[SimpleNamespace(name="Latte", quantity=29, revenue="870.00")],
        recommendations_fr=["Réapprovisionner le lait d'avoine avant demain matin."],
    )
    summary = telegram_dispatch.format_daily_report_telegram_text(
        fake_report, dashboard_url="https://caffea-ma.vercel.app/fr/dashboard"
    )
    assert "Café Atlas" in summary
    assert "3450.00 MAD" in summary
    assert "Latte" in summary


def test_qr_offer_resolution_automatic_promo_code_and_segment_guards() -> None:
    auto_20 = _offer(
        name="Happy Hour -20%", discount="20", promo_code=None, segment="all_opted_in"
    )
    code_25 = _offer(
        name="Code Ramadan", discount="25", promo_code="RAMADAN25", segment="all_opted_in"
    )
    vip_30 = _offer(name="VIP Club", discount="30", promo_code="VIP30", segment="vip_gold")

    # Automatic public offer applies when no code is passed (code-gated offers stay excluded)
    name, pct = _resolve_public_order_offer(
        [auto_20, code_25, vip_30], promo_code=None, loyalty_cust=None
    )
    assert (name, pct) == ("Happy Hour -20%", 20)

    # Explicit promo code matches case-insensitively
    name, pct = _resolve_public_order_offer(
        [auto_20, code_25], promo_code=" ramadan25 ", loyalty_cust=None
    )
    assert (name, pct) == ("Code Ramadan", 25)

    # Unknown promo code raises 422 invalid_promo_code
    with pytest.raises(AppError) as exc_invalid:
        _resolve_public_order_offer([auto_20, code_25], promo_code="NOPE", loyalty_cust=None)
    assert exc_invalid.value.code == "invalid_promo_code"

    # VIP promo code rejects non-VIP guest
    with pytest.raises(AppError) as exc_vip:
        _resolve_public_order_offer([vip_30], promo_code="VIP30", loyalty_cust=None)
    assert exc_vip.value.code == "offer_segment_ineligible"

    # VIP customer passes VIP segment guard
    vip_customer = SimpleNamespace(loyalty_tier="gold", visits_count=6)
    name, pct = _resolve_public_order_offer(
        [vip_30],
        promo_code="VIP30",
        loyalty_cust=vip_customer,  # type: ignore[arg-type]
    )
    assert (name, pct) == ("VIP Club", 30)
