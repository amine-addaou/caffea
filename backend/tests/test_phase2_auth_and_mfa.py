"""Integration tests for registration, email verify, CSRF, MFA, lockout, and password reset."""

from __future__ import annotations

import os
import secrets

import pyotp
import pytest
from httpx import AsyncClient

requires_live_pg = pytest.mark.skipif(
    os.environ.get("RUN_PG_TESTS") != "1",
    reason="Set RUN_PG_TESTS=1 with live PostgreSQL 18 to execute database integration tests.",
)


def _unique_email(prefix: str) -> str:
    return f"{prefix}.{secrets.token_hex(6)}@cafe-test.ma"


@requires_live_pg
async def test_full_auth_csrf_mfa_and_password_reset_lifecycle(
    api_client: AsyncClient,
) -> None:
    email = _unique_email("owner")
    password = "CafeOwner!Strong2026"

    # 1. Weak password rejected
    weak = await api_client.post(
        "/api/v1/auth/register",
        json={"full_name": "Amine Test", "email": email, "password": "short"},
    )
    assert weak.status_code == 422

    # 2. Successful registration + single-use email verification
    reg = await api_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Amine Test",
            "email": email,
            "password": password,
            "preferred_ui_locale": "fr",
            "preferred_ai_locale": "ary",
            "country": "MA",
        },
    )
    assert reg.status_code == 201
    reg_body = reg.json()
    assert reg_body["email_verified"] is False
    verif_token = reg_body["dev_verification_token"]
    assert verif_token

    # Re-registering an unverified account refreshes cleanly and invalidates prior token
    refreshed = await api_client.post(
        "/api/v1/auth/register",
        json={"full_name": "Amine Test", "email": email, "password": password},
    )
    assert refreshed.status_code == 201
    new_verif_token = refreshed.json()["dev_verification_token"]
    assert new_verif_token and new_verif_token != verif_token

    # Old token is invalidated; fresh token verifies once; replay fails
    old_try = await api_client.post("/api/v1/auth/verify-email", json={"token": verif_token})
    assert old_try.status_code == 400
    v1 = await api_client.post("/api/v1/auth/verify-email", json={"token": new_verif_token})
    assert v1.status_code == 200
    v2 = await api_client.post("/api/v1/auth/verify-email", json={"token": new_verif_token})
    assert v2.status_code == 400

    # Duplicate registration against a VERIFIED account is strictly rejected (409)
    dup = await api_client.post(
        "/api/v1/auth/register",
        json={"full_name": "Duplicate", "email": email, "password": password},
    )
    assert dup.status_code == 409

    # 3. Login establishes HttpOnly cookie + CSRF token
    login = await api_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200
    csrf_token = login.json()["csrf_token"]
    assert csrf_token
    assert "aci_session" in api_client.cookies

    # 4. State-changing cookie request WITHOUT X-CSRF-Token is blocked
    no_csrf = await api_client.post("/api/v1/auth/mfa/setup")
    assert no_csrf.status_code == 403

    # 5. MFA setup & confirmation
    mfa_setup = await api_client.post(
        "/api/v1/auth/mfa/setup",
        headers={"X-CSRF-Token": csrf_token},
    )
    assert mfa_setup.status_code == 200
    mfa_secret = mfa_setup.json()["secret"]
    recovery_codes = mfa_setup.json()["recovery_codes"]
    assert len(recovery_codes) == 8

    bad_mfa = await api_client.post(
        "/api/v1/auth/mfa/confirm",
        json={"code": "000000"},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert bad_mfa.status_code == 400

    totp_now = pyotp.TOTP(mfa_secret).now()
    good_mfa = await api_client.post(
        "/api/v1/auth/mfa/confirm",
        json={"code": totp_now},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert good_mfa.status_code == 200

    # 6. Logout revokes session immediately
    out = await api_client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf_token})
    assert out.status_code == 200
    me_after_logout = await api_client.get("/api/v1/auth/me")
    assert me_after_logout.status_code == 401

    # 7. Login with MFA enabled demands code, then accepts valid TOTP or single-use recovery code
    mfa_challenge = await api_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert mfa_challenge.status_code == 200
    assert mfa_challenge.json()["status"] == "mfa_required"

    mfa_login = await api_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password, "mfa_code": recovery_codes[0]},
    )
    assert mfa_login.status_code == 200
    assert mfa_login.json()["status"] == "authenticated"
    csrf_after_mfa = mfa_login.json()["csrf_token"]

    # Reusing the same recovery code must fail
    replay_recovery = await api_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password, "mfa_code": recovery_codes[0]},
    )
    assert replay_recovery.status_code == 401

    # 8. Password reset revokes ALL active sessions immediately
    reset_req = await api_client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": email},
    )
    assert reset_req.status_code == 200
    reset_token = reset_req.json()["dev_reset_token"]
    assert reset_token

    # Non-existent email returns identical 200 response (no user enumeration)
    ghost_req = await api_client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "nobody-exists@cafe-test.ma"},
    )
    assert ghost_req.status_code == 200
    assert ghost_req.json()["dev_reset_token"] is None

    new_password = "NewCafePassword!2027"
    reset_confirm = await api_client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": reset_token, "new_password": new_password},
    )
    assert reset_confirm.status_code == 200

    # Prior session must now be rejected (401)
    revoked_me = await api_client.get(
        "/api/v1/auth/me",
        headers={"X-CSRF-Token": csrf_after_mfa},
    )
    assert revoked_me.status_code == 401

    # Login succeeds with new password + TOTP
    relogin = await api_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": new_password, "mfa_code": pyotp.TOTP(mfa_secret).now()},
    )
    assert relogin.status_code == 200
    assert relogin.json()["status"] == "authenticated"


@requires_live_pg
async def test_repeated_failed_logins_trigger_lockout(api_client: AsyncClient) -> None:
    email = _unique_email("lockout")
    password = "ValidPassword!2026"
    reg = await api_client.post(
        "/api/v1/auth/register",
        json={"full_name": "Lockout Target", "email": email, "password": password},
    )
    assert reg.status_code == 201

    for _ in range(5):
        resp = await api_client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "WrongPassword!2026"},
        )
        assert resp.status_code == 401

    locked = await api_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert locked.status_code == 429
    assert locked.json()["code"] == "account_temporarily_locked"


@requires_live_pg
async def test_registration_security_guards_and_resend_verification(
    api_client: AsyncClient,
) -> None:
    email = _unique_email("resend")
    password = "CafeOwner!Secure2026"

    # 1. Password confirmation mismatch rejected
    mismatch = await api_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Karim Owner",
            "email": email,
            "password": password,
            "password_confirm": "DifferentPass!2026",
        },
    )
    assert mismatch.status_code == 422

    # 2. Anti-bot honeypot filled rejected
    bot = await api_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Bot Account",
            "email": email,
            "password": password,
            "password_confirm": password,
            "website": "https://spam.example",
        },
    )
    assert bot.status_code == 422

    # 3. Valid registration with matching confirmation
    reg = await api_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Karim Owner",
            "email": email,
            "password": password,
            "password_confirm": password,
            "preferred_ui_locale": "fr",
            "country": "MA",
            "timezone": "Africa/Casablanca",
        },
    )
    assert reg.status_code == 201
    token_1 = reg.json()["dev_verification_token"]
    assert token_1

    # 4. Resend invalidates previous unused token and mints a fresh one
    resend = await api_client.post(
        "/api/v1/auth/verify-email/resend",
        json={"email": email},
    )
    assert resend.status_code == 200
    token_2 = resend.json()["dev_verification_token"]
    assert token_2
    assert token_2 != token_1

    # Prior token must be rejected now
    old_verify = await api_client.post("/api/v1/auth/verify-email", json={"token": token_1})
    assert old_verify.status_code == 400

    # Fresh token succeeds
    new_verify = await api_client.post("/api/v1/auth/verify-email", json={"token": token_2})
    assert new_verify.status_code == 200

    # 5. Resending for already-verified or unknown email leaks nothing (zero enumeration)
    resend_verified = await api_client.post(
        "/api/v1/auth/verify-email/resend",
        json={"email": email},
    )
    assert resend_verified.status_code == 200
    assert resend_verified.json()["dev_verification_token"] is None

    resend_unknown = await api_client.post(
        "/api/v1/auth/verify-email/resend",
        json={"email": "unknown-owner@cafe-test.ma"},
    )
    assert resend_unknown.status_code == 200
    assert resend_unknown.json()["dev_verification_token"] is None
