import base64
import hashlib

from app.utils.crypto_utils import V2_PREFIX, decrypt_secret, encrypt_secret, mask_secret


def _legacy_encrypt(value: str, secret: str) -> str:
    seed = hashlib.sha256(secret.encode("utf-8")).digest()
    raw = value.encode("utf-8")
    repeats = (len(raw) // len(seed)) + 1
    key = (seed * repeats)[: len(raw)]
    cipher = bytes(b ^ key[i] for i, b in enumerate(raw))
    return base64.urlsafe_b64encode(cipher).decode("ascii")


def test_encrypt_roundtrip_uses_v2_format():
    token = encrypt_secret("sk-secret-value", "strong-secret")
    assert token and token.startswith(V2_PREFIX)
    assert token != "sk-secret-value"
    assert decrypt_secret(token, "strong-secret") == "sk-secret-value"


def test_wrong_secret_fails_to_decrypt():
    token = encrypt_secret("sk-secret-value", "secret-a")
    try:
        decrypt_secret(token, "secret-b")
    except Exception:
        return
    raise AssertionError("decrypt with wrong secret should raise")


def test_legacy_xor_values_still_decrypt():
    legacy = _legacy_encrypt("sk-old-key", "local-dev-secret")
    assert not legacy.startswith(V2_PREFIX)
    assert decrypt_secret(legacy, "local-dev-secret") == "sk-old-key"


def test_empty_values_return_none():
    assert encrypt_secret("", "s") is None
    assert encrypt_secret(None, "s") is None
    assert decrypt_secret("", "s") is None
    assert decrypt_secret(None, "s") is None


def test_mask_secret():
    assert mask_secret("sk-1234567890") == "sk-1...7890"
    assert mask_secret("short") == "****"
    assert mask_secret("") == ""
