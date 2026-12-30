"""Phase 12 live PG 18 tests: subscriptions, entitlements, webhooks, and data preservation."""

from __future__ import annotations

import json
import os
import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.dependencies import reset_rate_limiter
from app.core.config import get_settings
from app.database.session import dispose_engine, tenant_scoped_session
from app.main import app
from app.services.billing_service import compute_webhook_signature

pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.skipif(
        os.getenv("RUN_PG_TESTS") != "1",
        reason="Set RUN_PG_TESTS=1 against a migrated PostgreSQL 18 DB to run Phase 12 tests.",
    ),
]


async def _register_cafe(
    client: AsyncClient, *, email: str, cafe_name: str
) -> dict[str, str]:
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "full_name": f"Owner {cafe_name}",
            "email": email,
            "password": "StrongPassword!2026#Billing",
            "preferred_locale": "fr",
            "country": "MA",
            "timezone": "Africa/Casablanca",
        },
    )
    assert reg.status_code == 201, reg.text
    verify = await client.post(
        "/api/v1/auth/verify-email",
        json={"token": reg.json()["dev_verification_token"]},
    )
    assert verify.status_code == 200
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword!2026#Billing"},
    )
    assert login.status_code == 200
    csrf = str(login.json()["csrf_token"])

    org_resp = await client.post(
        "/api/v1/organizations",
        json={"name": cafe_name, "currency": "MAD"},
        headers={"X-CSRF-Token": csrf},
    )
    assert org_resp.status_code == 201, org_resp.text
    org_id = str(org_resp.json()["id"])

    branches = await client.get("/api/v1/branches")
    assert branches.status_code == 200
    branch_id = str(branches.json()[0]["id"])
    return {"csrf": csrf, "org_id": org_id, "branch_id": branch_id}


async def test_phase12_subscriptions_entitlements_webhooks_and_rls() -> None:
    reset_rate_limiter()
    await dispose_engine()
    suffix = uuid.uuid4().hex[:8]
    transport = ASGITransport(app=app)

    async with AsyncClient(transport=transport, base_url="http://localhost") as owner_a:
        ctx_a = await _register_cafe(
            owner_a, email=f"bill_a_{suffix}@example.com", cafe_name=f"Cafe Billing A {suffix}"
        )
        headers_a = {"X-CSRF-Token": ctx_a["csrf"]}

        # 1. Public plan catalog shows the approved monthly prices (MAD, excluding VAT)
        catalog_resp = await owner_a.get("/api/v1/billing/plans")
        assert catalog_resp.status_code == 200
        catalog = catalog_resp.json()
        assert len(catalog["plans"]) == 6
        assert {
            p["plan_code"]: (p["pricing_status"], p["monthly_price_mad"]) for p in catalog["plans"]
        } == {
            "trial": ("validated", "0"),
            "basic": ("validated", "199"),
            "professional": ("validated", "399"),
            "advanced_ai": ("validated", "799"),
            "multi_branch": ("validated", "1499"),
            "enterprise": ("on_request", None),
        }

        # 2. New café automatically has a 14-day trial subscription with data preservation locked
        sub_resp = await owner_a.get("/api/v1/billing/subscription")
        assert sub_resp.status_code == 200, sub_resp.text
        sub_data = sub_resp.json()
        assert sub_data["subscription"]["plan_code"] == "trial"
        assert sub_data["subscription"]["status"] == "trialing"
        assert sub_data["subscription"]["data_preservation_locked"] is True
        assert sub_data["usage"]["active_branches"] == 1

        # 3. Switch to `basic` plan (max_branches=1, smart_vision_enabled=False) -> enforces quotas!
        switch_basic = await owner_a.post(
            "/api/v1/billing/subscription/plan",
            json={
                "plan_code": "basic",
                "billing_cycle": "monthly",
                "payment_provider": "manual_invoice",
                "addon_modules": [],
                "idempotency_key": f"plan-basic-{suffix}",
            },
            headers=headers_a,
        )
        assert switch_basic.status_code == 200, switch_basic.text
        assert switch_basic.json()["entitlements"]["max_branches"] == 1
        assert switch_basic.json()["entitlements"]["smart_vision_enabled"] is False

        # Creating a 2nd branch is strictly rejected (402 entitlement_limit_reached)
        blocked_branch = await owner_a.post(
            "/api/v1/branches",
            json={"name": "Second Branch", "code": "BR02", "city": "Rabat"},
            headers=headers_a,
        )
        assert blocked_branch.status_code == 402
        assert blocked_branch.json()["code"] == "entitlement_limit_reached"

        # Registering a camera on `basic` is strictly rejected (402 entitlement_module_disabled)
        blocked_cam = await owner_a.post(
            "/api/v1/vision/cameras",
            json={
                "branch_id": ctx_a["branch_id"],
                "name": "Door Cam",
                "location_label": "Entrance",
            },
            headers=headers_a,
        )
        assert blocked_cam.status_code == 402
        assert blocked_cam.json()["code"] == "entitlement_module_disabled"

        # 4. Upgrade to `professional` with `smart_vision` add-on -> branch creation succeeds!
        switch_pro = await owner_a.post(
            "/api/v1/billing/subscription/plan",
            json={
                "plan_code": "professional",
                "billing_cycle": "annual",
                "payment_provider": "cmi_morocco",
                "addon_modules": ["smart_vision"],
                "idempotency_key": f"plan-pro-{suffix}",
            },
            headers=headers_a,
        )
        assert switch_pro.status_code == 200
        assert switch_pro.json()["entitlements"]["max_branches"] == 3
        assert switch_pro.json()["entitlements"]["smart_vision_enabled"] is True

        ok_branch = await owner_a.post(
            "/api/v1/branches",
            json={"name": "Rabat Agdal", "code": "RBT01", "city": "Rabat"},
            headers=headers_a,
        )
        assert ok_branch.status_code == 201, ok_branch.text

        # 5. Unconfigured external payment provider (CMI) reports honest `provider_unconfigured`
        chk1 = await owner_a.post(
            "/api/v1/billing/checkout",
            json={
                "plan_code": "professional",
                "billing_cycle": "monthly",
                "payment_provider": "cmi_morocco",
                "currency": "MAD",
                "idempotency_key": f"chk-cmi-{suffix}",
            },
            headers=headers_a,
        )
        assert chk1.status_code == 201
        assert chk1.json()["status"] == "provider_unconfigured"
        assert chk1.json()["idempotent_replay"] is False

        # Replaying same idempotency key does NOT duplicate billing event
        chk2 = await owner_a.post(
            "/api/v1/billing/checkout",
            json={
                "plan_code": "professional",
                "billing_cycle": "monthly",
                "payment_provider": "cmi_morocco",
                "currency": "MAD",
                "idempotency_key": f"chk-cmi-{suffix}",
            },
            headers=headers_a,
        )
        assert chk2.status_code == 201
        assert chk2.json()["idempotent_replay"] is True
        assert chk2.json()["billing_event_id"] == chk1.json()["billing_event_id"]

        # 6. Grace period & suspension preserve 100% of café data while blocking new expansion
        susp = await owner_a.post(
            "/api/v1/billing/subscription/lifecycle",
            json={
                "target_status": "suspended",
                "reason": "Grace period elapsed pending bank transfer settlement",
                "idempotency_key": f"life-susp-{suffix}",
            },
            headers=headers_a,
        )
        assert susp.status_code == 200
        assert susp.json()["subscription"]["status"] == "suspended"

        # Existing branches are still readable (ZERO silent data deletion!)
        read_branches = await owner_a.get("/api/v1/branches")
        assert read_branches.status_code == 200
        assert len(read_branches.json()) == 2

        # Creating a 3rd branch while suspended returns 402 subscription_suspended_read_only
        susp_block = await owner_a.post(
            "/api/v1/branches",
            json={"name": "Marrakech Gueliz", "code": "RAK01"},
            headers=headers_a,
        )
        assert susp_block.status_code == 402
        assert susp_block.json()["code"] == "subscription_suspended_read_only"

        # 7. Verified HMAC-SHA256 webhook reactivates subscription, rejects forged sig & raw PAN
        settings = get_settings()
        wh_secret = (
            settings.billing_webhook_secret.get_secret_value()
            if settings.billing_webhook_secret is not None
            else settings.secret_key.get_secret_value()
        )
        wh_body_dict = {
            "organization_id": ctx_a["org_id"],
            "provider": "cmi_morocco",
            "event_type": "payment_succeeded",
            "idempotency_key": f"wh-paid-{suffix}",
            "amount": "950.00",
            "currency": "MAD",
            "external_subscription_ref": "cmi_sub_tok_9821",
            "metadata": {"invoice_ref": "INV-2026-001"},
        }
        wh_bytes = json.dumps(wh_body_dict).encode("utf-8")
        valid_sig = compute_webhook_signature(wh_bytes, wh_secret)

        async with AsyncClient(transport=transport, base_url="http://localhost") as wh_client:
            # Missing / invalid signature rejected (401)
            bad_sig = await wh_client.post(
                "/api/v1/billing/webhooks",
                content=wh_bytes,
                headers={"Content-Type": "application/json", "X-Billing-Signature": "forged"},
            )
            assert bad_sig.status_code == 401

            # Raw card PAN/CVV strictly rejected (422)
            raw_card_bytes = json.dumps(
                {**wh_body_dict, "metadata": {"card_number": "4111111111111111"}}
            ).encode("utf-8")
            raw_card_resp = await wh_client.post(
                "/api/v1/billing/webhooks",
                content=raw_card_bytes,
                headers={
                    "Content-Type": "application/json",
                    "X-Billing-Signature": compute_webhook_signature(raw_card_bytes, wh_secret),
                },
            )
            assert raw_card_resp.status_code == 422

            # Valid signed webhook succeeds & reactivates subscription
            ok_wh = await wh_client.post(
                "/api/v1/billing/webhooks",
                content=wh_bytes,
                headers={
                    "Content-Type": "application/json",
                    "X-Billing-Signature": f"sha256={valid_sig}",
                },
            )
            assert ok_wh.status_code == 200, ok_wh.text
            assert ok_wh.json()["subscription_status"] == "active"
            assert ok_wh.json()["idempotent_replay"] is False
            wh_event_id = ok_wh.json()["billing_event_id"]

            # Replaying same webhook is idempotent (no duplicate event)
            replay_wh = await wh_client.post(
                "/api/v1/billing/webhooks",
                content=wh_bytes,
                headers={
                    "Content-Type": "application/json",
                    "X-Billing-Signature": f"sha256={valid_sig}",
                },
            )
            assert replay_wh.status_code == 200
            assert replay_wh.json()["idempotent_replay"] is True
            assert replay_wh.json()["billing_event_id"] == wh_event_id

        # 8. DB immutability proof on billing_events & data_preservation_locked CHECK
        async with tenant_scoped_session(uuid.UUID(ctx_a["org_id"])) as db:
            with pytest.raises(SQLAlchemyError):
                await db.execute(
                    text("UPDATE billing_events SET amount = 0 WHERE id = :eid"),
                    {"eid": wh_event_id},
                )
        async with tenant_scoped_session(uuid.UUID(ctx_a["org_id"])) as db:
            with pytest.raises(SQLAlchemyError):
                await db.execute(
                    text("DELETE FROM billing_events WHERE id = :eid"),
                    {"eid": wh_event_id},
                )
        async with tenant_scoped_session(uuid.UUID(ctx_a["org_id"])) as db:
            with pytest.raises(SQLAlchemyError):
                await db.execute(
                    text("UPDATE subscriptions SET data_preservation_locked = FALSE")
                )

        # 9. RBAC & Cross-Tenant Isolation: Café B sees only its own subscription & billing events
        events_a = (await owner_a.get("/api/v1/billing/events")).json()
        assert len(events_a) >= 4

        async with AsyncClient(transport=transport, base_url="http://localhost") as owner_b:
            await _register_cafe(
                owner_b, email=f"bill_b_{suffix}@example.com", cafe_name=f"Cafe Billing B {suffix}"
            )
            events_b = (await owner_b.get("/api/v1/billing/events")).json()
            assert len(events_b) == 1
            assert events_b[0]["event_type"] == "subscription_provisioned"
            assert {e["id"] for e in events_a}.isdisjoint({e["id"] for e in events_b})

    await dispose_engine()
