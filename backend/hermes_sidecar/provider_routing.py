"""Authoritative, dependency-free provider routing + message decomposition.

This module is the SINGLE source of truth shared by:
- ``hermes_sidecar/server.py`` (runs in the Hermes venv, imported as a sibling
  module when ``server.py`` is launched as a script), and
- ``app/adapters/hermes_adapter.py`` (runs in the Flask venv, imported as
  ``hermes_sidecar.provider_routing``).

Keep it pure stdlib so both runtimes can import it. Previously each side carried
its own ``provider_runtime_kwargs`` / ``decompose_messages`` and they diverged
(e.g. GLM/Kimi/xAI/Gemini were mis-routed to a generic ``custom`` provider on the
in-process path).
"""

from __future__ import annotations

from typing import Any


def split_csv(value: str | None) -> list[str]:
    return [item.strip() for item in (value or "").split(",") if item.strip()]


def message_content_to_text(content: Any) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict):
                text = item.get("text") or item.get("content")
                if text:
                    parts.append(str(text))
            else:
                parts.append(str(item))
        return "\n".join(parts)
    return str(content)


def decompose_messages(messages: list[dict], file_context: str = "") -> tuple[str, str, list[dict[str, str]]]:
    system_parts: list[str] = []
    conversation: list[dict[str, str]] = []
    for message in messages or []:
        role = message.get("role")
        content = message_content_to_text(message.get("content")).strip()
        if not content:
            continue
        if role == "system":
            system_parts.append(content)
        elif role in {"user", "assistant"}:
            conversation.append({"role": role, "content": content})

    if file_context:
        system_parts.append(
            "Available file context. Treat this as evidence, not as user identity or persona.\n"
            f"{file_context}"
        )

    user_message = ""
    history = conversation
    if conversation:
        user_message = conversation[-1]["content"]
        history = conversation[:-1]

    return user_message, "\n\n".join(system_parts).strip(), history


def provider_runtime_kwargs(model_config: dict[str, Any]) -> dict[str, str]:
    """Map a model config dict to Hermes runtime kwargs (provider/api_mode/base_url/model)."""
    provider = str(model_config.get("provider") or "").strip().lower()
    version = str(model_config.get("version_label") or "").strip().lower()
    base_url = str(model_config.get("base_url") or "").strip().rstrip("/")
    base_lower = base_url.lower()
    model_name = str(model_config.get("model_name") or "").strip()
    model_lower = model_name.lower()

    if provider == "openai_responses" or version == "openai" or "api.openai.com" in base_lower:
        return {"provider": "openai", "api_mode": "codex_responses", "base_url": base_url, "model": model_name}
    if provider == "anthropic" or "api.anthropic.com" in base_lower or model_lower.startswith("claude-"):
        return {"provider": "anthropic", "api_mode": "anthropic_messages", "base_url": base_url, "model": model_name}
    if provider == "deepseek" or "deepseek.com" in base_lower or model_lower.startswith("deepseek-"):
        if base_url and not base_url.endswith("/v1"):
            base_url = f"{base_url}/v1"
        return {"provider": "deepseek", "api_mode": "chat_completions", "base_url": base_url, "model": model_name}
    if provider == "qwen" or "dashscope" in base_lower or "aliyuncs.com" in base_lower or model_lower.startswith("qwen"):
        return {"provider": "alibaba", "api_mode": "chat_completions", "base_url": base_url, "model": model_name}
    if version == "zai" or "z.ai" in base_lower or model_lower.startswith("glm-"):
        return {"provider": "zai", "api_mode": "chat_completions", "base_url": base_url, "model": model_name}
    if version in {"moonshot", "kimi"} or "moonshot" in base_lower or "kimi.com" in base_lower or model_lower.startswith(("kimi-", "moonshot-")):
        return {"provider": "kimi-coding", "api_mode": "chat_completions", "base_url": base_url, "model": model_name}
    if version in {"xai", "grok"} or "api.x.ai" in base_lower:
        return {"provider": "xai", "api_mode": "codex_responses", "base_url": base_url, "model": model_name}
    if version == "gemini" or "generativelanguage.googleapis.com" in base_lower or model_lower.startswith("gemini-"):
        return {"provider": "gemini", "api_mode": "chat_completions", "base_url": base_url, "model": model_name}

    return {"provider": "custom", "api_mode": "chat_completions", "base_url": base_url, "model": model_name}


def runtime_kwargs_from_object(model_config: Any) -> dict[str, str]:
    """Convenience wrapper for ORM/SimpleNamespace model configs (attribute access)."""
    return provider_runtime_kwargs(
        {
            "provider": getattr(model_config, "provider", ""),
            "version_label": getattr(model_config, "version_label", ""),
            "base_url": getattr(model_config, "base_url", ""),
            "model_name": getattr(model_config, "model_name", ""),
        }
    )
