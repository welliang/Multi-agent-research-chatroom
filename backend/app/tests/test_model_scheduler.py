from types import SimpleNamespace

from app.core.model_scheduler import ModelScheduler


def test_doubao_responses_uses_base_adapter_not_hermes():
    model = SimpleNamespace(
        provider="openai_responses",
        base_url="https://ark.cn-beijing.volces.com/api/v3",
        model_name="doubao-seed-2-0-lite-260428",
        version_label="doubao",
    )

    assert ModelScheduler._should_use_hermes(model) is False


def test_openai_responses_can_still_use_hermes():
    model = SimpleNamespace(
        provider="openai_responses",
        base_url="https://api.openai.com/v1",
        model_name="gpt-5.4-mini",
        version_label="openai",
    )

    assert ModelScheduler._should_use_hermes(model) is True


def test_native_attachment_requests_skip_hermes_text_bridge():
    model = SimpleNamespace(
        provider="qwen",
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        model_name="qwen-vl-plus",
        version_label="qwen",
    )
    request = SimpleNamespace(native_input_blocks=[{"type": "input_image", "image_url": "data:image/png;base64,UE5H"}])

    assert ModelScheduler._should_use_hermes(model, request) is False
