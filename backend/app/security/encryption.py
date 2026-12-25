"""Authenticated symmetric encryption for sensitive fields stored at rest (e.g., TOTP secrets)."""

from __future__ import annotations

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken


def _derive_fernet_key(secret_key: str) -> bytes:
    digest = hashlib.sha256(f"aci-field-encryption-v1:{secret_key}".encode()).digest()
    return base64.urlsafe_b64encode(digest)


def encrypt_secret(plaintext: str, *, master_secret: str) -> str:
    """Encrypt a sensitive string using authenticated Fernet (AES-128-CBC + HMAC-SHA256)."""
    fernet = Fernet(_derive_fernet_key(master_secret))
    return fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")


def decrypt_secret(ciphertext: str, *, master_secret: str) -> str:
    """Decrypt a previously encrypted sensitive field."""
    fernet = Fernet(_derive_fernet_key(master_secret))
    try:
        return fernet.decrypt(ciphertext.encode("ascii")).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Unable to decrypt protected secret field.") from exc
