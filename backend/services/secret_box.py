"""Encrypt/decrypt small secrets (API keys) at rest with Fernet.

Master key resolution:
  1. ``LOQAI_SECRETS_KEY`` (a urlsafe-base64 Fernet key) when set.
  2. Otherwise a key file is created once, with owner-only permissions where
     the OS supports them, and reused.

This protects keys in a leaked database or backup. It does NOT protect
against someone who can read both the database and the key file.

This module deliberately imports nothing from the application so it can be
tested in isolation.
"""

from __future__ import annotations

import os
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken


class SecretBoxError(Exception):
    """Raised with a message that is always safe to show to a user."""


def _load_or_create_key_file(path: Path) -> bytes:
    path = Path(path)
    if path.exists():
        data = path.read_bytes().strip()
        if not data:
            raise SecretBoxError(
                "The secrets key file is empty. Restore it from a backup or "
                "delete it and re-enter your API keys."
            )
        return data
    path.parent.mkdir(parents=True, exist_ok=True)
    key = Fernet.generate_key()
    # O_EXCL: never overwrite a key that appeared concurrently.
    try:
        fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return path.read_bytes().strip()
    with os.fdopen(fd, "wb") as handle:
        handle.write(key)
    return key


class SecretBox:
    def __init__(self, env_key: str | None, key_file: Path) -> None:
        raw = (env_key or "").strip()
        material = raw.encode() if raw else _load_or_create_key_file(key_file)
        try:
            self._fernet = Fernet(material)
        except (ValueError, TypeError) as exc:
            raise SecretBoxError(
                "The secrets key is not a valid Fernet key. Generate one with "
                "`python -c \"from cryptography.fernet import Fernet; "
                "print(Fernet.generate_key().decode())\"`."
            ) from exc

    def encrypt(self, plaintext: str) -> str:
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")

    def decrypt(self, token: str) -> str:
        try:
            return self._fernet.decrypt(token.encode("ascii")).decode("utf-8")
        except InvalidToken as exc:
            raise SecretBoxError(
                "The saved API key can no longer be decrypted (the secrets key "
                "changed or was lost). Enter the key again."
            ) from exc
