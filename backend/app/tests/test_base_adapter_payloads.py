from types import SimpleNamespace

from app.adapters.base_adapter import BaseModelAdapter, ModelRequest


def test_doubao_responses_payload_uses_input_text_blocks():
    adapter = BaseModelAdapter("test-secret")
    model = SimpleNamespace(
        provider="openai_responses",
        base_url="https://ark.cn-beijing.volces.com/api/v3",
        model_name="doubao-seed-2-0-lite-260428",
        version_label="doubao",
    )
    request = ModelRequest(
        request_id="req_1",
        conversation_id="conv_1",
        message_id="msg_1",
        model_id="model_1",
        provider="openai_responses",
        model_name=model.model_name,
        messages=[{"role": "user", "content": "what do you see?"}],
        system_prompt="answer briefly",
        thinking_mode="off",
    )

    payload = adapter.build_payload(request, model)

    assert payload["model"] == "doubao-seed-2-0-lite-260428"
    assert payload["input"][0]["content"] == [{"type": "input_text", "text": "answer briefly"}]
    assert payload["input"][1]["content"] == [{"type": "input_text", "text": "what do you see?"}]
    assert payload["tools"] == [{"type": "web_search"}]
    assert "reasoning" not in payload


def test_doubao_responses_payload_attaches_native_image_block():
    adapter = BaseModelAdapter("test-secret")
    model = SimpleNamespace(
        provider="openai_responses",
        base_url="https://ark.cn-beijing.volces.com/api/v3",
        model_name="doubao-seed-2-0-lite-260428",
        version_label="doubao",
    )
    request = ModelRequest(
        request_id="req_1",
        conversation_id="conv_1",
        message_id="msg_1",
        model_id="model_1",
        provider="openai_responses",
        model_name=model.model_name,
        messages=[{"role": "user", "content": "what is in this image?"}],
        native_input_blocks=[
            {
                "type": "input_image",
                "filename": "chart.png",
                "media_type": "image/png",
                "data": "UE5H",
                "image_url": "data:image/png;base64,UE5H",
            }
        ],
        thinking_mode="off",
    )

    payload = adapter.build_payload(request, model)

    content = payload["input"][0]["content"]
    assert content[0] == {"type": "input_text", "text": "what is in this image?"}
    assert content[1] == {"type": "input_image", "image_url": "data:image/png;base64,UE5H"}
    assert payload["tools"] == [{"type": "web_search"}]
    assert "reasoning" not in payload


def test_openai_responses_payload_attaches_native_file_block():
    adapter = BaseModelAdapter("test-secret")
    model = SimpleNamespace(
        provider="openai_responses",
        base_url="https://api.openai.com/v1",
        model_name="gpt-4.1",
        version_label="openai",
    )
    request = ModelRequest(
        request_id="req_1",
        conversation_id="conv_1",
        message_id="msg_1",
        model_id="model_1",
        provider="openai_responses",
        model_name=model.model_name,
        messages=[{"role": "user", "content": "summarize this paper"}],
        native_input_blocks=[
            {
                "type": "input_file",
                "filename": "paper.pdf",
                "file_data": "data:application/pdf;base64,JVBERi0xLjQK",
            }
        ],
        thinking_mode="off",
    )

    payload = adapter.build_payload(request, model)

    content = payload["input"][0]["content"]
    assert content[0] == {"type": "input_text", "text": "summarize this paper"}
    assert content[1]["type"] == "input_file"
    assert content[1]["filename"] == "paper.pdf"
    assert content[1]["file_data"].startswith("data:application/pdf;base64,")
    assert payload["tools"] == [{"type": "web_search_preview"}]


def test_qwen_chat_payload_attaches_native_image_url_block():
    adapter = BaseModelAdapter("test-secret")
    model = SimpleNamespace(
        provider="qwen",
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        model_name="qwen-vl-plus",
        version_label="qwen",
    )
    request = ModelRequest(
        request_id="req_1",
        conversation_id="conv_1",
        message_id="msg_1",
        model_id="model_1",
        provider="qwen",
        model_name=model.model_name,
        messages=[{"role": "user", "content": "describe the chart"}],
        native_input_blocks=[{"type": "input_image", "image_url": "data:image/png;base64,UE5H"}],
        thinking_mode="off",
    )

    payload = adapter.build_payload(request, model)

    content = payload["messages"][0]["content"]
    assert content[0] == {"type": "text", "text": "describe the chart"}
    assert content[1] == {"type": "image_url", "image_url": {"url": "data:image/png;base64,UE5H"}}
    assert payload["enable_thinking"] is False
    assert payload["enable_search"] is True
    assert payload["search_options"]["enable_source"] is True


def test_zai_chat_payload_attaches_native_image_url_block():
    adapter = BaseModelAdapter("test-secret")
    model = SimpleNamespace(
        provider="openai_compatible",
        base_url="https://api.z.ai/api/paas/v4",
        model_name="glm-5v",
        version_label="zai",
    )
    request = ModelRequest(
        request_id="req_1",
        conversation_id="conv_1",
        message_id="msg_1",
        model_id="model_1",
        provider="openai_compatible",
        model_name=model.model_name,
        messages=[{"role": "user", "content": "read this image"}],
        native_input_blocks=[{"type": "input_image", "image_url": "data:image/jpeg;base64,SlBH"}],
        thinking_mode="off",
    )

    payload = adapter.build_payload(request, model)

    content = payload["messages"][0]["content"]
    assert content[0] == {"type": "text", "text": "read this image"}
    assert content[1] == {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,SlBH"}}
    assert payload["tools"][0]["type"] == "web_search"
    assert payload["tools"][0]["web_search"]["enable"] is True


def test_moonshot_chat_payload_attaches_native_image_and_uses_completion_token_key():
    adapter = BaseModelAdapter("test-secret")
    model = SimpleNamespace(
        provider="openai_compatible",
        base_url="https://api.moonshot.cn/v1",
        model_name="kimi-k2.6",
        version_label="moonshot",
    )
    request = ModelRequest(
        request_id="req_1",
        conversation_id="conv_1",
        message_id="msg_1",
        model_id="model_1",
        provider="openai_compatible",
        model_name=model.model_name,
        messages=[{"role": "user", "content": "what is shown?"}],
        native_input_blocks=[{"type": "input_image", "image_url": "data:image/webp;base64,V0VCUA=="}],
        thinking_mode="off",
    )

    payload = adapter.build_payload(request, model)

    content = payload["messages"][0]["content"]
    assert content[1] == {"type": "image_url", "image_url": {"url": "data:image/webp;base64,V0VCUA=="}}
    assert "max_tokens" not in payload
    assert payload["max_completion_tokens"] == 4096
    assert payload["thinking"] == {"type": "disabled"}
    assert payload["tools"] == [{"type": "builtin_function", "function": {"name": "$web_search"}}]


def test_anthropic_payload_attaches_image_and_pdf_document_blocks():
    adapter = BaseModelAdapter("test-secret")
    model = SimpleNamespace(
        provider="anthropic",
        base_url="https://api.anthropic.com/v1",
        model_name="claude-sonnet-4-5",
        version_label="anthropic",
    )
    request = ModelRequest(
        request_id="req_1",
        conversation_id="conv_1",
        message_id="msg_1",
        model_id="model_1",
        provider="anthropic",
        model_name=model.model_name,
        messages=[{"role": "user", "content": "review these materials"}],
        system_prompt="be concise",
        native_input_blocks=[
            {"type": "input_image", "filename": "chart.png", "media_type": "image/png", "data": "UE5H", "image_url": "data:image/png;base64,UE5H"},
            {"type": "input_document", "filename": "paper.pdf", "media_type": "application/pdf", "data": "JVBERg=="},
        ],
        thinking_mode="off",
    )

    payload = adapter.build_payload(request, model)

    content = payload["messages"][0]["content"]
    assert payload["system"] == "be concise"
    assert content[0] == {"type": "text", "text": "review these materials"}
    assert content[1]["type"] == "image"
    assert content[1]["source"] == {"type": "base64", "media_type": "image/png", "data": "UE5H"}
    assert content[2]["type"] == "document"
    assert content[2]["title"] == "paper.pdf"
    assert content[2]["source"]["media_type"] == "application/pdf"
    assert payload["tools"] == [{"type": "web_search_20250305", "name": "web_search", "max_uses": 5}]


def test_gemini_payload_attaches_inline_data_parts():
    adapter = BaseModelAdapter("test-secret")
    model = SimpleNamespace(
        provider="gemini",
        base_url="https://generativelanguage.googleapis.com/v1beta",
        model_name="gemini-3.5-flash",
        version_label="gemini",
    )
    request = ModelRequest(
        request_id="req_1",
        conversation_id="conv_1",
        message_id="msg_1",
        model_id="model_1",
        provider="gemini",
        model_name=model.model_name,
        messages=[{"role": "user", "content": "summarize"}],
        system_prompt="answer in bullets",
        native_input_blocks=[
            {"type": "input_file", "filename": "paper.pdf", "media_type": "application/pdf", "data": "JVBERg=="}
        ],
        thinking_mode="off",
    )

    payload = adapter.build_payload(request, model)

    parts = payload["contents"][0]["parts"]
    assert payload["system_instruction"] == {"parts": [{"text": "answer in bullets"}]}
    assert parts[0] == {"text": "summarize"}
    assert parts[1] == {"inline_data": {"mime_type": "application/pdf", "data": "JVBERg=="}}
    assert payload["tools"] == [{"google_search": {}}]


def test_deepseek_payload_does_not_claim_native_web_search():
    adapter = BaseModelAdapter("test-secret")
    model = SimpleNamespace(
        provider="deepseek",
        base_url="https://api.deepseek.com",
        model_name="deepseek-v4-flash",
        version_label="deepseek",
    )
    request = ModelRequest(
        request_id="req_1",
        conversation_id="conv_1",
        message_id="msg_1",
        model_id="model_1",
        provider="deepseek",
        model_name=model.model_name,
        messages=[{"role": "user", "content": "联网搜索今天的新闻"}],
        thinking_mode="off",
    )

    payload = adapter.build_payload(request, model)

    assert "tools" not in payload
    assert "enable_search" not in payload
    assert adapter.web_search_metadata(request, model) is None


def test_native_provider_headers_and_endpoints():
    adapter = BaseModelAdapter("test-secret")
    anthropic = SimpleNamespace(provider="anthropic", base_url="https://api.anthropic.com", model_name="claude-sonnet-4-5")
    gemini = SimpleNamespace(provider="gemini", base_url="https://generativelanguage.googleapis.com", model_name="gemini-3.5-flash")

    assert adapter.endpoint_for(anthropic) == "https://api.anthropic.com/v1/messages"
    assert adapter.headers_for(anthropic, "sk-ant")["x-api-key"] == "sk-ant"
    assert adapter.endpoint_for(gemini) == "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash:generateContent"
    assert adapter.headers_for(gemini, "gm-key")["x-goog-api-key"] == "gm-key"


def test_anthropic_and_gemini_response_parsers():
    adapter = BaseModelAdapter("test-secret")
    anthropic = SimpleNamespace(provider="anthropic", base_url="https://api.anthropic.com/v1", model_name="claude-sonnet-4-5", version_label="anthropic")
    gemini = SimpleNamespace(provider="gemini", base_url="https://generativelanguage.googleapis.com/v1beta", model_name="gemini-3.5-flash", version_label="gemini")

    assert adapter.parse_response_data({"content": [{"type": "text", "text": "Claude OK"}]}, anthropic)["content"] == "Claude OK"
    assert adapter.parse_response_data({"candidates": [{"content": {"parts": [{"text": "Gemini OK"}]}}]}, gemini)["content"] == "Gemini OK"


def test_openai_reasoning_extraction_collects_all_summary_parts():
    adapter = BaseModelAdapter("test-secret")
    model = SimpleNamespace(
        provider="openai_responses",
        base_url="https://api.openai.com/v1",
        model_name="gpt-5.4-mini",
        version_label="openai",
    )
    data = {
        "output": [
            {"type": "message", "content": [{"type": "output_text", "text": "answer"}]},
            {"type": "reasoning", "summary": [{"text": "step one"}, {"text": "step two"}]},
            {"type": "reasoning", "summary": []},
        ]
    }

    parsed = adapter.parse_response_data(data, model)

    assert parsed["content"] == "answer"
    assert "step one" in parsed["reasoning_summary"]
    assert "step two" in parsed["reasoning_summary"]


def test_moonshot_keeps_user_thinking_when_enabled():
    adapter = BaseModelAdapter("test-secret")
    model = SimpleNamespace(
        provider="openai_compatible",
        base_url="https://api.moonshot.cn/v1",
        model_name="kimi-k2.6",
        version_label="moonshot",
    )
    request = ModelRequest(
        request_id="req_1",
        conversation_id="conv_1",
        message_id="msg_1",
        model_id="model_1",
        provider="openai_compatible",
        model_name=model.model_name,
        messages=[{"role": "user", "content": "今天的研究进展"}],
        thinking_mode="on",
    )

    payload = adapter.build_payload(request, model)

    assert payload["thinking"] == {"type": "enabled"}
    assert payload["tools"] == [{"type": "builtin_function", "function": {"name": "$web_search"}}]


def test_doubao_responses_parser_drops_reasoning_summary():
    adapter = BaseModelAdapter("test-secret")
    model = SimpleNamespace(
        provider="openai_responses",
        base_url="https://ark.cn-beijing.volces.com/api/v3",
        model_name="doubao-seed-2-0-lite-260428",
        version_label="doubao",
    )
    data = {
        "output": [
            {"type": "message", "content": [{"type": "output_text", "text": "OK"}]},
            {"type": "reasoning", "summary": [{"text": "OK"}]},
        ]
    }

    parsed = adapter.parse_response_data(data, model)

    assert parsed["content"] == "OK"
    assert parsed["reasoning_summary"] == ""
