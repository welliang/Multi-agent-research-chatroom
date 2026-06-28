"""Central local API-key store.

One file (config/api_keys.json) holds every key, so model_configs.json can stay
key-free. Local-first: plaintext by design (the file is gitignored). Shape:

{
  "providers": { "openai": "...", "deepseek": "...", "zai": "...", ... },
  "embedding": { "base_url": "...", "model": "embedding-3", "api_key": "..." },
  "api_auth_token": "",
  "hermes_sidecar_key": ""
}

Provider keys are matched by a model's version_label first, then its provider
field (so e.g. GLM with version_label "zai" resolves providers.zai).
"""

import json
from pathlib import Path

from flask import current_app


PLACEHOLDER_MARKERS = ("填入", "your_", "api_key", "placeholder", "replace_me", "xxxx")


def _valid(value):
    text = str(value or "").strip()
    if not text:
        return None
    lowered = text.lower()
    if any(marker in lowered for marker in PLACEHOLDER_MARKERS):
        return None
    return text


class ApiKeyStore:
    @staticmethod
    def _load() -> dict:
        try:
            if current_app.config.get("TESTING"):
                return {}
            path = Path(current_app.config.get("API_KEYS_PATH", ""))
        except Exception:
            return {}
        if not path or not path.exists():
            return {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    @staticmethod
    def providers() -> dict:
        provs = ApiKeyStore._load().get("providers")
        return provs if isinstance(provs, dict) else {}

    @staticmethod
    def resolve(provider: str = "", version_label: str = "", model_name: str = "") -> str | None:
        provs = ApiKeyStore.providers()
        if not provs:
            return None
        lowered = {str(k).lower(): v for k, v in provs.items()}
        for candidate in (version_label, provider):
            key = _valid(lowered.get(str(candidate or "").lower()))
            if key:
                return key
        return None

    @staticmethod
    def embedding() -> dict:
        emb = ApiKeyStore._load().get("embedding")
        return emb if isinstance(emb, dict) else {}

    @staticmethod
    def api_auth_token() -> str | None:
        return _valid(ApiKeyStore._load().get("api_auth_token"))

    @staticmethod
    def hermes_sidecar_key() -> str | None:
        return _valid(ApiKeyStore._load().get("hermes_sidecar_key"))
