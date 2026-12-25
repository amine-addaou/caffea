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

    # Duplicate registration rejected
    dup = await api_client.post(
        "/api/v1/auth/register",
        json={"full_name": "Duplicate", "email": email, "password": password},
    )
    assert dup.status_code == 409

    # Verify email succeeds once; replay fails
    v1 = await api_client.post("/api/v1/auth/verify-email", json={"token": verif_token})
    assert v1.status_code == 200
    v2 = await api_client.post("/api/v1/auth/verify-email", json={"token": verif_token})
    assert v2.status_code == 400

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
