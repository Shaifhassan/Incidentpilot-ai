"""Symmetric encryption for secrets at rest (OpenRouter keys, webhook signing secrets)."""

from __future__ import annotations

import base64
import hashlib
import logging

from cryptography.fernet import Fernet, InvalidToken

logger = logging.getLogger("incidentpilot.crypto")


class SecretDecryptionError(Exception):
    pass


class SecretBox:
    """Fernet (AES-128-CBC + HMAC-SHA256) wrapper.

    APP_ENCRYPTION_KEY should be a Fernet key (``Fernet.generate_key()``). Any other non-empty string is
    accepted and stretched with SHA-256, which is acceptable for high-entropy random strings only.
    """

    def __init__(self, key: str | None) -> None:
        if not key:
            logger.warning(
                "APP_ENCRYPTION_KEY not set; using an ephemeral key. Stored secrets will be unreadable after restart."
            )
            self._fernet = Fernet(Fernet.generate_key())
            self.ephemeral = True
            return
        self.ephemeral = False
        try:
            self._fernet = Fernet(key.encode() if isinstance(key, str) else key)
        except (ValueError, TypeError):
            derived = base64.urlsafe_b64encode(hashlib.sha256(key.encode()).digest())
            self._fernet = Fernet(derived)

    def encrypt(self, plaintext: str) -> str:
        return self._fernet.encrypt(plaintext.encode()).decode()

    def decrypt(self, token: str) -> str:
        try:
            return self._fernet.decrypt(token.encode()).decode()
        except InvalidToken as exc:  # wrong key or tampered value
            raise SecretDecryptionError("Stored secret cannot be decrypted with the current key") from exc


def key_hint(secret: str) -> str:
    """Non-reversible hint for displaying a configured key (last four characters only)."""
    tail = secret[-4:] if len(secret) >= 8 else ""
    return f"…{tail}" if tail else "configured"
