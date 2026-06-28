"""Encryption helpers for API keys at rest.

History:
- v1 (legacy): repeating-key XOR of sha256(secret) — NOT real encryption, kept
  only so existing database rows can still be decrypted during migration.
- v2 (current): authenticated symmetric encryption via Fernet (AES-128-CBC +
  HMAC-SHA256) with the key derived from the configured secret through scrypt.

New values are always written in v2 format (prefixed with ``v2:``). On read we
detect the format by prefix and fall back to the legacy XOR scheme for old rows.
Because models are re-imported from ``model_configs.json`` on every boot, legacy
rows are transparently re-encrypted to v2 the next time the config is loaded.
"""

import base64
import functools
import hashlib

from cryptography.fernet import Fernet

V2_PREFIX = "v2:"
DEFAULT_SECRET = "local-dev-secret"

# scrypt cost parameters. Cached per-secret so the (deliberately slow) KDF runs
# at most once per distinct secret for the whole process lifetime.
_SCRYPT_N = 2 ** 14
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_SALT = b"ai_research_chat.v2.fernet"


@functools.lru_cache(maxsize=8)
def _fernet_for(secret: str) -> Fernet:
    derived = hashlib.scrypt(
        (secret or "").encode("utf-8"),
        salt=_SCRYPT_SALT,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=32,
        maxmem=64 * 1024 * 1024,
    )
    return Fernet(base64.urlsafe_b64encode(derived))


def _legacy_key_stream(secret: str, length: int) -> bytes:
    seed = hashlib.sha256(secret.encode("utf-8")).digest()
    repeats = (length // len(seed)) + 1
    return (seed * repeats)[:length]


def _legacy_decrypt(value: str, secret: str) -> str:
    cipher = base64.urlsafe_b64decode(value.encode("ascii"))
    key = _legacy_key_stream(secret, len(cipher))
    raw = bytes(byte ^ key[index] for index, byte in enumerate(cipher))
    return raw.decode("utf-8")


def encrypt_secret(value: str | None, secret: str) -> str | None:
    if not value:
        return None
    token = _fernet_for(secret).encrypt(value.encode("utf-8")).decode("ascii")
    return f"{V2_PREFIX}{token}"


def decrypt_secret(value: str | None, secret: str) -> str | None:
    if not value:
        return None
    if value.startswith(V2_PREFIX):
        token = value[len(V2_PREFIX):].encode("ascii")
        return _fernet_for(secret).decrypt(token).decode("utf-8")
    # Legacy v1 (XOR) rows written before the v2 migration.
    return _legacy_decrypt(value, secret)


def mask_secret(value: str | None) -> str:
    if not value:
        return ""
    if len(value) <= 8:
        return "****"
    return f"{value[:4]}...{value[-4:]}"
