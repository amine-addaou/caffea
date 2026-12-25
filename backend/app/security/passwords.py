"""Argon2id password hashing and verification via pwdlib."""

from __future__ import annotations

from pwdlib import PasswordHash

_PASSWORD_HASH = PasswordHash.recommended()


def validate_password_strength(plain_password: str) -> None:
    """Enforce OWASP ASVS password complexity requirements."""
    if len(plain_password) < 10:
        raise ValueError("Password must be at least 10 characters long.")
    if len(plain_password) > 128:
        raise ValueError("Password must not exceed 128 characters.")
    if not any(ch.islower() for ch in plain_password):
        raise ValueError("Password must include at least one lowercase letter.")
    if not any(ch.isupper() for ch in plain_password):
        raise ValueError("Password must include at least one uppercase letter.")
    if not any(ch.isdigit() for ch in plain_password):
        raise ValueError("Password must include at least one number.")
    if not any(not ch.isalnum() for ch in plain_password):
        raise ValueError("Password must include at least one special character.")


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2id with OWASP-recommended parameters."""
    if not plain_password or not plain_password.strip():
        raise ValueError("Password cannot be empty or whitespace-only.")
    return _PASSWORD_HASH.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored Argon2id hash."""
    if not plain_password or not password_hash:
        return False
    return _PASSWORD_HASH.verify(plain_password, password_hash)


def verify_and_update_password(plain_password: str, password_hash: str) -> tuple[bool, str | None]:
    """Verify a password and return an upgraded hash if algorithm parameters evolved."""
    if not plain_password or not password_hash:
        return False, None
    return _PASSWORD_HASH.verify_and_update(plain_password, password_hash)
