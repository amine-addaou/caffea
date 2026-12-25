"""Tests for Argon2id password hashing, opaque tokens, and TOTP MFA primitives."""

from __future__ import annotations

import pyotp
import pytest

from app.security.passwords import hash_password, verify_and_update_password, verify_password
from app.security.tokens import (
    build_totp_provisioning_uri,
    constant_time_equals,
    generate_opaque_token,
    generate_totp_secret,
    hash_token,
    verify_totp_code,
)


def test_argon2id_hash_and_verify_roundtrip() -> None:
    hashed = hash_password("StrongCafeOwnerPass!2026")
    assert hashed.startswith("$argon2id$")
    assert verify_password("StrongCafeOwnerPass!2026", hashed) is True
    assert verify_password("WrongPassword!2026", hashed) is False

    verified, upgraded = verify_and_update_password("StrongCafeOwnerPass!2026", hashed)
    assert verified is True
    assert upgraded is None


def test_empty_password_rejected() -> None:
    with pytest.raises(ValueError, match="empty"):
        hash_password("   ")


def test_opaque_token_entropy_and_sha256_hashing() -> None:
    t1 = generate_opaque_token(32)
    t2 = generate_opaque_token(32)
    assert t1 != t2
    assert len(hash_token(t1)) == 64
    assert constant_time_equals(hash_token(t1), hash_token(t1)) is True
    assert constant_time_equals(hash_token(t1), hash_token(t2)) is False

    with pytest.raises(ValueError, match="entropy"):
        generate_opaque_token(8)


def test_totp_enrollment_and_verification() -> None:
    secret = generate_totp_secret()
    uri = build_totp_provisioning_uri(secret=secret, account_email="owner@example.ma")
    assert uri.startswith("otpauth://totp/")
    assert "AI%20CAFE%20INTELLIGENCE" in uri

    valid_code = pyotp.TOTP(secret).now()
    assert verify_totp_code(secret=secret, code=valid_code) is True
    assert verify_totp_code(secret=secret, code="000000") is False
    assert verify_totp_code(secret=secret, code="abc123") is False
