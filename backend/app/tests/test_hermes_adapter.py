from types import SimpleNamespace

from app.adapters.hermes_adapter import (
    decompose_messages,
    normalize_hermes_api_base,
    normalize_sidecar_base,
    provider_runtime_kwargs,
    sidecar_chat_endpoint,
)


def test_normalize_hermes_api_base_appends_v1():
    assert normalize_hermes_api_base("http://127.0.0.1:8642") == "http://127.0.0.1:8642/v1"
    assert normalize_hermes_api_base("http://127.0.0.1:8642/v1") == "http://127.0.0.1:8642/v1"


def test_sidecar_endpoint_accepts_plain_or_v1_base():
    assert normalize_sidecar_base("http://127.0.0.1:8643/") == "http://127.0.0.1:8643"
    assert sidecar_chat_endpoint("http://127.0.0.1:8643") == "http://127.0.0.1:8643/v1/mas/chat"
    assert sidecar_chat_endpoint("http://127.0.0.1:8643/v1") == "http://127.0.0.1:8643/v1/mas/chat"


def test_provider_runtime_kwargs_maps_openai_responses():
    model = SimpleNamespace(
        provider="openai_responses",
        base_url="https://api.openai.com/v1",
        model_name="gpt-5.4-mini",
    )

    kwargs = provider_runtime_kwargs(model)

    assert kwargs["provider"] == "openai"
    assert kwargs["api_mode"] == "codex_responses"
    assert kwargs["model"] == "gpt-5.4-mini"


def test_provider_runtime_kwargs_maps_zai_compatible_endpoint():
    model = SimpleNamespace(
        provider="openai_compatible",
        base_url="https://api.z.ai/api/paas/v4",
        model_name="glm-5.1",
    )

    kwargs = provider_runtime_kwargs(model)

    # GLM/Z.AI must route to the zai runtime, not a generic "custom" passthrough.
    assert kwargs["provider"] == "zai"
    assert kwargs["api_mode"] == "chat_completions"
    assert kwargs["base_url"] == "https://api.z.ai/api/paas/v4"


def test_provider_runtime_kwargs_matches_between_object_and_dict():
    model = SimpleNamespace(
        provider="openai_compatible",
        version_label="moonshot",
        base_url="https://api.moonshot.cn/v1",
        model_name="kimi-k2.6",
    )

    from_obj = provider_runtime_kwargs(model)
    from_dict = provider_runtime_kwargs(
        {
            "provider": "openai_compatible",
            "version_label": "moonshot",
            "base_url": "https://api.moonshot.cn/v1",
            "model_name": "kimi-k2.6",
        }
    )

    assert from_obj == from_dict
    assert from_obj["provider"] == "kimi-coding"


def test_decompose_messages_keeps_system_as_ephemeral_prompt():
    user, system, history = decompose_messages(
        [
            {"role": "system", "content": "memory context"},
            {"role": "user", "content": "first"},
            {"role": "assistant", "content": "answer"},
            {"role": "user", "content": "second"},
        ],
        file_context="file note",
    )

    assert user == "second"
    assert "memory context" in system
    assert "file note" in system
    assert history == [
        {"role": "user", "content": "first"},
        {"role": "assistant", "content": "answer"},
    ]
