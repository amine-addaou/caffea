"""Live PG 18 tests for Phase 10 customers, loyalty ledger, feedback & consent marketing."""

from __future__ import annotations

import os
import secrets
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.main import create_app

requires_live_pg = pytest.mark.skipif(
    os.environ.get("RUN_PG_TESTS") != "1",
    reason="Set RUN_PG_TESTS=1 with live PostgreSQL 18 to execute Phase 10 tests.",
)


async def _register_cafe(client: AsyncClient, *, name: str, org_name: str) -> tuple[str, str]:
    email = f"cx.{secrets.token_hex(6)}@cafe-cx.ma"
    password = "CxStrongPass!2026"
    assert (
        await client.post(
            "/api/v1/auth/register",
            json={"full_name": name, "email": email, "password": password},
        )
    ).status_code == 201
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200
    csrf = str(login.json()["csrf_token"])
    org = (
        await client.post(
            "/api/v1/organizations",
            json={"name": org_name, "currency": "MAD"},
            headers={"X-CSRF-Token": csrf},
        )
    ).json()
    return csrf, str(org["slug"])


@requires_live_pg
async def test_phase10_loyalty_feedback_consent_marketing_and_rls(
    test_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.core.config.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.database.session.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.dependencies.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.v1.auth.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.v1.employees.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.v1.health.get_settings", lambda: test_settings)

    app = create_app(test_settings)
    transport = ASGITransport(app=app)

    async with (
        AsyncClient(transport=transport, base_url="http://testserver") as owner_a,
        AsyncClient(transport=transport, base_url="http://testserver") as mgr_a,
        AsyncClient(transport=transport, base_url="http://testserver") as owner_b,
        AsyncClient(transport=transport, base_url="http://testserver") as guest,
    ):
        csrf_a, slug_a = await _register_cafe(owner_a, name="Amine CX", org_name="Maison Atlas")
        _, _ = await _register_cafe(owner_b, name="Owner B", org_name="Cafe Rival CX")

        # Invite Branch Manager (has products.manage to draft campaigns, lacks org.settings.manage!)
        mgr_email = f"cxmgr.{secrets.token_hex(5)}@cafe-cx.ma"
        inv = (
            await owner_a.post(
                "/api/v1/invitations",
                json={"email": mgr_email, "role_slug": "branch_manager", "all_branches": True},
                headers={"X-CSRF-Token": csrf_a},
            )
        ).json()
        assert (
            await mgr_a.post(
                "/api/v1/auth/register",
                json={
                    "full_name": "Sara Mgr",
                    "email": mgr_email,
                    "password": "MgrStrongPass!2026",
                },
            )
        ).status_code == 201
        lg = await mgr_a.post(
            "/api/v1/auth/login",
            json={"email": mgr_email, "password": "MgrStrongPass!2026"},
        )
        csrf_mgr = str(lg.json()["csrf_token"])
        assert (
            await mgr_a.post(
                "/api/v1/invitations/accept",
                json={"token": inv["dev_invitation_token"]},
                headers={"X-CSRF-Token": csrf_mgr},
            )
        ).status_code == 200

        # 1. Customers: 1 opted-in, 1 NOT opted-in -> loyalty earn/tier/overdraft protection
        c_opt = (
            await owner_a.post(
                "/api/v1/customers",
                json={"full_name": "Salma Loyal", "marketing_opt_in": True},
                headers={"X-CSRF-Token": csrf_a},
            )
        ).json()
        _ = (
            await owner_a.post(
                "/api/v1/customers",
                json={"full_name": "Karim Private", "marketing_opt_in": False},
                headers={"X-CSRF-Token": csrf_a},
            )
        ).json()

        # Earn 350 pts -> auto-upgrades from bronze -> gold!
        earn = await owner_a.post(
            f"/api/v1/customers/{c_opt['id']}/loyalty",
            json={
                "transaction_type": "earn",
                "points": 350,
                "reason": "Coffee club purchase",
                "spent_amount": "350.00",
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert earn.status_code == 201
        assert earn.json()["balance_after"] == 350

        # Reject redeeming > 350 points (422)
        over = await owner_a.post(
            f"/api/v1/customers/{c_opt['id']}/loyalty",
            json={"transaction_type": "redeem", "points": 500, "reason": "Free bag"},
            headers={"X-CSRF-Token": csrf_a},
        )
        assert over.status_code == 422

        custs = (await owner_a.get("/api/v1/customers")).json()
        salma = next(c for c in custs if c["id"] == c_opt["id"])
        assert salma["loyalty_tier"] == "gold"

        # 2. Public Guest Feedback -> automatic complaint categorization & sentiment triage
        fb_neg = await guest.post(
            f"/api/v1/public/feedback/{slug_a}",
            json={
                "rating": 2,
                "customer_name": "Guest 1",
                "comment": "Wait time was too slow during morning rush",
            },
        )
        assert fb_neg.status_code == 201
        assert fb_neg.json()["sentiment"] == "negative"
        assert fb_neg.json()["category"] == "wait_time"

        fb_pos = await guest.post(
            f"/api/v1/public/feedback/{slug_a}",
            json={"rating": 5, "comment": "Amazing espresso and warm welcome!"},
        )
        assert fb_pos.status_code == 201
        assert fb_pos.json()["sentiment"] == "positive"

        summary = (await owner_a.get("/api/v1/feedback/summary")).json()
        assert summary["total_reviews"] == 2
        assert Decimal(summary["average_rating"]) == Decimal("3.50")
        assert summary["open_complaints_count"] == 1

        resolved = await owner_a.patch(
            f"/api/v1/feedback/{fb_neg.json()['id']}",
            json={"status": "resolved", "staff_response": "Added extra opening barista."},
            headers={"X-CSRF-Token": csrf_a},
        )
        assert resolved.status_code == 200
        assert (await owner_a.get("/api/v1/feedback/summary")).json()["open_complaints_count"] == 0

        # 3. Multilingual Darija copy draft + Consent-only Audience + Owner Approval Gate
        draft = await mgr_a.post(
            "/api/v1/marketing/campaigns/draft-copy",
            json={"locale": "ary", "product_name": "Spanish Latte", "discount_percent": "20.00"},
            headers={"X-CSRF-Token": csrf_mgr},
        )
        assert draft.status_code == 200
        assert "Maison Atlas" in draft.json()["headline"]

        camp = await mgr_a.post(
            "/api/v1/marketing/campaigns",
            json={
                "name": "Weekend Latte Promo",
                "target_segment": "all_opted_in",
                "locale": "ary",
                "headline": draft.json()["headline"],
                "message_body": draft.json()["message_body"],
                "promo_code": draft.json()["suggested_promo_code"],
                "discount_percent": "20.00",
            },
            headers={"X-CSRF-Token": csrf_mgr},
        )
        assert camp.status_code == 201
        camp_id = camp.json()["id"]
        assert camp.json()["status"] == "pending_approval"
        # Strictly counts ONLY opted-in Salma (1), NEVER Karim Private!
        assert camp.json()["consented_audience_count"] == 1

        # Branch Manager cannot self-approve campaign (403); Owner approves -> active!
        assert (
            await mgr_a.post(
                f"/api/v1/marketing/campaigns/{camp_id}/decision",
                json={"decision": "approve_and_activate"},
                headers={"X-CSRF-Token": csrf_mgr},
            )
        ).status_code == 403
        act = await owner_a.post(
            f"/api/v1/marketing/campaigns/{camp_id}/decision",
            json={"decision": "approve_and_activate"},
            headers={"X-CSRF-Token": csrf_a},
        )
        assert act.status_code == 200
        assert act.json()["status"] == "active"

        # 4. Cross-tenant RLS isolation
        assert (await owner_b.get("/api/v1/customers")).json() == []
        assert (await owner_b.get("/api/v1/feedback")).json() == []
        assert (await owner_b.get("/api/v1/marketing/campaigns")).json() == []
