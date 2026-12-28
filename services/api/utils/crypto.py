"""Encryption for secrets that have to be readable again, such as bank account numbers."""
import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from config import settings


def _box() -> Fernet:
    key = settings.encryption_key or settings.effective_secret_key
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(f"agentsetu-stored-secrets:{key}".encode()).digest()))


def encrypt(text: str) -> str:
    return _box().encrypt(text.encode()).decode()


def decrypt(stored: str) -> str | None:
    """None if the key was changed since."""
    try:
        return _box().decrypt(stored.encode()).decode()
    except InvalidToken:
        return None
