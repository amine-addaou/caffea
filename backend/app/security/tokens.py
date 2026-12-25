"""Opaque token generation, hashing, constant-time checks, and TOTP MFA utilities."""

from __future__ import annotations

import hashlib
import hmac
import secrets

import pyotp


def generate_opaque_token(num_bytes: int = 32) -> str:
    """Generate a URL-safe cryptographically strong random token."""
    if num_bytes < 16:
        raise ValueError("Token entropy must be at least 16 bytes (128 bits).")
    return secrets.token_urlsafe(num_bytes)


def hash_token(raw_token: str) -> str:
    """Return a SHA-256 hex digest suitable for database lookup without storing raw tokens."""
    if not raw_token:
        raise ValueError("Token cannot be empty.")
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def constant_time_equals(left: str, right: str) -> bool:
    """Compare two secrets without leaking timing side channels."""
    return hmac.compare_digest(left.encode("utf-8"), right.encode("utf-8"))


def generate_totp_secret() -> str:
    """Generate a base32-encoded TOTP secret for authenticator enrollment."""
    return pyotp.random_base32()


def build_totp_provisioning_uri(
    *, secret: str, account_email: str, issuer_name: str = "AI CAFE INTELLIGENCE"
) -> str:
    """Build an otpauth:// URI for authenticator applications."""
    return pyotp.TOTP(secret).provisioning_uri(name=account_email, issuer_name=issuer_name)


def verify_totp_code(*, secret: str, code: str, valid_window: int = 1) -> bool:
    """Verify a 6-digit RFC 6238 TOTP code with minimal clock-drift tolerance."""
    normalized = code.strip().replace(" ", "")
    if not normalized.isdigit() or len(normalized) != 6:
        return False
    return bool(pyotp.TOTP(secret).verify(normalized, valid_window=valid_window))
