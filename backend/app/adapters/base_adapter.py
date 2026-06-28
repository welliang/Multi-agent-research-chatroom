import time
from dataclasses import dataclass, field
from typing import Iterable

import requests

from app.adapters.provider_asset_adapter import ProviderAssetAdapter
from app.utils.crypto_utils import decrypt_secret


@dataclass
class ModelRequest:
    request_id: str
    conversation_id: str
    message_id: str
    model_id: str
    provider: str
    model_name: str
    messages: list[dict]
    system_prompt: str = ""
    temperature: float = 0.7
    max_output_tokens: int = 4096
    thinking_mode: str = "off"
    thinking_budget: int = 0
    tools: list[dict] = field(default_factory=list)
    file_context: str = ""
    native_input_blocks: list[dict] = field(default_factory=list)
    stream: bool = False
    timeout_seconds: int = 120
    metadata: dict = field(default_factory=dict)


@dataclass
class ModelResponse:
    request_id: str
    model_id: str
    status: str
    content: str = ""
    reasoning_summary: str = ""
    tool_calls: list[dict] = field(default_factory=list)
    raw_response: dict = field(default_factory=dict)
    input_tokens: int = 0
    output_tokens: int = 0
    cost_estimate: float = 0.0
    duration_ms: int = 0
    error_code: str = ""
    error_message: str = ""
    metadata: dict = field(default_factory=dict)


class BaseModelAdapter:
    CHAT_COMPLETION_PROVIDERS = {"openai", "deepseek", "openai_compatible", "qwen", "local_qwen"}
    SUPPORTED_PROVIDERS = CHAT_COMPLETION_PROVIDERS | {"openai_responses"}
    SUPPORTED_PROVIDERS = SUPPORTED_PROVIDERS | {"anthropic", "gemini"}
    WEB_SEARCH_FAMILIES = {"openai", "anthropic", "gemini", "qwen", "zai", "moonshot", "doubao"}
    SEARCH_INTENT_MARKERS = (
        "联网",
        "网搜索",
        "搜索",
        "检索",
        "查一下",
        "查找",
        "今天",
        "今日",
        "最新",
        "新闻",
        "实时",
        "当前",
        "现在",
        "search",
        "web",
        "internet",
        "latest",
        "today",
        "news",
        "current",
        "real-time",
    )

    def __init__(self, secret: str):
        self.secret = secret

    def test_connection(self, model_config):
        started = time.perf_counter()
        if model_config.base_url.startswith("mock://"):
            return {"status": "disabled", "duration_ms": self._duration(started), "detail": "This adapter is not available in production mode"}
        api_key = decrypt_secret(model_config.encrypted_api_key, self.secret)
        if not api_key:
            return {"status": "missing_key", "duration_ms": self._duration(started), "detail": "API Key missing"}
        if model_config.provider in self.SUPPORTED_PROVIDERS:
            try:
                payload = self.build_probe_payload(model_config)
                response = requests.post(
                    self.endpoint_for(model_config),
                    headers=self.headers_for(model_config, api_key),
                    json=payload,
                    timeout=min(model_config.timeout_seconds, 15),
                )
                return {
                    "status": "connected" if response.ok else "failed",
                    "duration_ms": self._duration(started),
                    "detail": self._response_detail(response),
                }
            except requests.RequestException as error:
                return {"status": "failed", "duration_ms": self._duration(started), "detail": str(error)}
        return {"status": "configured", "duration_ms": self._duration(started), "detail": "provider configured"}

    def chat(self, request: ModelRequest, model_config) -> ModelResponse:
        started = time.perf_counter()
        if model_config.base_url.startswith("mock://"):
            content = self._mock_answer(request, model_config)
            return ModelResponse(
                request_id=request.request_id,
                model_id=request.model_id,
                status="completed",
                content=content,
                reasoning_summary=self._mock_reasoning(request) if request.thinking_mode != "off" else "",
                duration_ms=self._duration(started),
                metadata={"adapter": "mock"},
            )

        if model_config.provider not in self.SUPPORTED_PROVIDERS:
            return ModelResponse(
                request_id=request.request_id,
                model_id=request.model_id,
                status="error",
                error_code="MODEL_PROVIDER_ERROR",
                error_message="该供应商的真实调用适配器尚未启用，可先使用 OpenAI 兼容接口。",
                duration_ms=self._duration(started),
            )

        api_key = decrypt_secret(model_config.encrypted_api_key, self.secret)
        try:
            payload = self.build_payload(request, model_config)
            response = requests.post(
                self.endpoint_for(model_config),
                headers=self.headers_for(model_config, api_key),
                json=payload,
                timeout=request.timeout_seconds,
            )
            response.raise_for_status()
            data = response.json()
            data = self._complete_builtin_web_search_if_needed(data, payload, model_config, api_key, request.timeout_seconds)
            parsed = self.parse_response_data(data, model_config)
            markdown_artifacts = ProviderAssetAdapter.ingest_markdown_artifacts(parsed["content"])
            parsed["content"] = markdown_artifacts["content"]
            output_artifacts = ProviderAssetAdapter.ingest_inline_artifacts(data, model_config, api_key)
            output_artifacts.extend(markdown_artifacts["outputs"])
            usage = self.usage_for(data, model_config)
            metadata = {}
            web_search_meta = self.web_search_metadata(request, model_config)
            if web_search_meta:
                metadata["web_search"] = web_search_meta
            if output_artifacts:
                metadata["output_artifacts"] = output_artifacts
            return ModelResponse(
                request_id=request.request_id,
                model_id=request.model_id,
                status="completed",
                content=parsed["content"],
                reasoning_summary=parsed["reasoning_summary"],
                raw_response=self.raw_response_summary(data, model_config),
                input_tokens=usage.get("prompt_tokens") or usage.get("input_tokens", 0),
                output_tokens=usage.get("completion_tokens") or usage.get("output_tokens", 0),
                duration_ms=self._duration(started),
                metadata=metadata,
            )
        except requests.RequestException as error:
            return ModelResponse(
                request_id=request.request_id,
                model_id=request.model_id,
                status="error",
                error_code="MODEL_PROVIDER_ERROR",
                error_message=str(error),
                duration_ms=self._duration(started),
            )

    def stream_chat(self, request: ModelRequest, model_config) -> Iterable[str]:
        response = self.chat(request, model_config)
        for token in response.content.split():
            yield token + " "

    def endpoint_for(self, model_config):
        base_url = model_config.base_url.rstrip("/")
        if model_config.provider == "anthropic":
            if not base_url.endswith("/v1"):
                base_url = f"{base_url}/v1"
            return f"{base_url}/messages"
        if model_config.provider == "gemini":
            if base_url.endswith("/openai"):
                base_url = base_url[: -len("/openai")]
            if not base_url.endswith(("/v1beta", "/v1")):
                base_url = f"{base_url}/v1beta"
            return f"{base_url}/models/{model_config.model_name}:generateContent"
        if model_config.provider == "openai_responses":
            return f"{base_url}/responses"
        return f"{base_url}/chat/completions"

    def headers_for(self, model_config, api_key):
        if model_config.provider == "anthropic":
            return {
                "Content-Type": "application/json",
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
            }
        if model_config.provider == "gemini":
            return {"Content-Type": "application/json", "x-goog-api-key": api_key}
        return {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

    def build_probe_payload(self, model_config):
        if model_config.provider == "anthropic":
            return {
                "model": model_config.model_name,
                "max_tokens": 16,
                "messages": [{"role": "user", "content": "ping"}],
            }
        if model_config.provider == "gemini":
            return {
                "contents": [{"role": "user", "parts": [{"text": "ping"}]}],
                "generationConfig": {"maxOutputTokens": 16, "temperature": 0},
            }
        if model_config.provider == "openai_responses":
            return {
                "model": model_config.model_name,
                "input": self._responses_input_messages([{"role": "user", "content": "ping"}], model_config),
                "max_output_tokens": 16,
            }
        return {
            "model": model_config.model_name,
            "messages": [{"role": "user", "content": "ping"}],
            "temperature": 0,
            "max_tokens": 8,
            "stream": False,
        }

    def build_payload(self, request: ModelRequest, model_config):
        messages = []
        if request.system_prompt:
            messages.append({"role": "system", "content": request.system_prompt})
        messages.extend(request.messages)
        if request.file_context:
            messages.append({"role": "system", "content": f"可用文件上下文：\n{request.file_context}"})
        family = self.provider_family(model_config)
        if model_config.provider == "anthropic":
            return self._anthropic_payload(request, model_config, messages)
        if model_config.provider == "gemini":
            return self._gemini_payload(request, model_config, messages)
        if model_config.provider == "openai_responses":
            payload = {
                "model": request.model_name,
                "input": self._responses_input_messages(messages, model_config, request.native_input_blocks),
                "temperature": request.temperature,
                "max_output_tokens": request.max_output_tokens,
            }
            effort = self._openai_reasoning_effort(request.thinking_mode)
            if effort and family != "doubao":
                payload["reasoning"] = {"effort": effort}
            self._apply_responses_web_search(payload, request, model_config)
            return payload

        chat_messages = self._chat_completion_messages(messages, request.native_input_blocks)
        payload = {
            "model": request.model_name,
            "messages": chat_messages,
            "temperature": request.temperature,
            "max_tokens": request.max_output_tokens,
            "stream": False,
        }
        if family == "deepseek":
            payload["thinking"] = {"type": "disabled" if self._is_thinking_off(request.thinking_mode) else "enabled"}
            if request.thinking_mode in {"high", "max"}:
                payload["reasoning_effort"] = request.thinking_mode
        elif family in {"zai", "moonshot"}:
            payload["thinking"] = {"type": "disabled" if self._is_thinking_off(request.thinking_mode) else "enabled"}
            if family == "moonshot":
                payload["max_completion_tokens"] = payload.pop("max_tokens")
        elif family == "qwen":
            payload["enable_thinking"] = not self._is_thinking_off(request.thinking_mode)
            if request.thinking_budget:
                payload["thinking_budget"] = request.thinking_budget
        elif family == "gemini":
            effort = self._gemini_reasoning_effort(request.thinking_mode)
            if effort:
                payload["reasoning_effort"] = effort
        self._apply_chat_web_search(payload, request, model_config, family)
        return payload

    def parse_response_data(self, data, model_config):
        if model_config.provider == "anthropic":
            return self._parse_anthropic_response(data)
        if model_config.provider == "gemini":
            return self._parse_gemini_response(data)
        if model_config.provider == "openai_responses":
            parsed = self._parse_openai_response(data)
            if self.provider_family(model_config) == "doubao":
                parsed["reasoning_summary"] = ""
            return parsed
        message = data.get("choices", [{}])[0].get("message", {})
        content = message.get("content") or ""
        reasoning_summary = (
            message.get("reasoning_content")
            or message.get("reasoning")
            or message.get("thinking")
            or ""
        )
        return {"content": content, "reasoning_summary": reasoning_summary}

    def provider_family(self, model_config):
        provider = (model_config.provider or "").lower()
        version_label = (getattr(model_config, "version_label", "") or "").lower()
        base_url = (model_config.base_url or "").lower()
        model_name = (model_config.model_name or "").lower()
        if version_label == "doubao" or model_name.startswith("doubao-") or "volces.com" in base_url or "volcengine" in base_url:
            return "doubao"
        if provider == "anthropic" or "anthropic.com" in base_url or model_name.startswith("claude-"):
            return "anthropic"
        if provider in {"deepseek", "qwen"}:
            return provider
        if provider == "openai_responses":
            return "openai"
        if "z.ai" in base_url or version_label == "zai" or model_name.startswith("glm-"):
            return "zai"
        if "dashscope.aliyuncs.com" in base_url or model_name.startswith("qwen"):
            return "qwen"
        if "moonshot" in base_url or model_name.startswith("kimi-"):
            return "moonshot"
        if "generativelanguage.googleapis.com" in base_url or model_name.startswith("gemini-"):
            return "gemini"
        if version_label == "minimax" or "minimax" in base_url or model_name.startswith("minimax"):
            return "minimax"
        if version_label == "xiaomi" or "xiaomimimo" in base_url or model_name.startswith("mimo"):
            return "xiaomi"
        return provider

    def supports_native_web_search(self, model_config):
        family = self.provider_family(model_config)
        model_name = (getattr(model_config, "model_name", "") or "").lower()
        provider = (getattr(model_config, "provider", "") or "").lower()
        if family not in self.WEB_SEARCH_FAMILIES:
            return False
        if family == "openai" and provider != "openai_responses":
            return model_name.startswith("gpt-5-search")
        if family == "qwen":
            return "qwen-long" not in model_name
        return True

    def web_search_metadata(self, request, model_config):
        if not self.supports_native_web_search(model_config):
            return None
        return {
            "enabled": True,
            "provider_family": self.provider_family(model_config),
            "forced_by_intent": self._has_search_intent(request),
        }

    def _apply_responses_web_search(self, payload, request, model_config):
        if not self.supports_native_web_search(model_config):
            return
        family = self.provider_family(model_config)
        tool_type = "web_search" if family == "doubao" else "web_search_preview"
        payload.setdefault("tools", [])
        if not any(tool.get("type") == tool_type for tool in payload["tools"]):
            payload["tools"].append({"type": tool_type})

    def _apply_chat_web_search(self, payload, request, model_config, family):
        if not self.supports_native_web_search(model_config):
            return
        force_search = self._has_search_intent(request)
        if family == "qwen":
            payload["enable_search"] = True
            search_options = {"enable_source": True}
            if force_search:
                search_options["forced_search"] = True
            payload["search_options"] = search_options
            return
        if family == "zai":
            payload["tools"] = [
                {
                    "type": "web_search",
                    "web_search": {
                        "enable": True,
                        "search_result": True,
                        "count": 5,
                        "content_size": "medium",
                    },
                }
            ]
            return
        if family == "moonshot":
            # Respect the thinking mode already chosen in build_payload; do not
            # silently disable a user-requested reasoning mode just to add search.
            payload["tools"] = [{"type": "builtin_function", "function": {"name": "$web_search"}}]

    def _complete_builtin_web_search_if_needed(self, data, payload, model_config, api_key, timeout_seconds):
        if self.provider_family(model_config) != "moonshot":
            return data
        choices = data.get("choices") or []
        if not choices:
            return data
        message = choices[0].get("message") or {}
        tool_calls = message.get("tool_calls") or []
        if not tool_calls:
            return data

        followup_payload = dict(payload)
        followup_messages = list(payload.get("messages") or [])
        assistant_message = {key: value for key, value in message.items() if key in {"role", "content", "tool_calls"}}
        assistant_message["role"] = "assistant"
        followup_messages.append(assistant_message)
        for tool_call in tool_calls:
            function = tool_call.get("function") or {}
            arguments = function.get("arguments")
            followup_messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tool_call.get("id"),
                    "name": function.get("name") or "$web_search",
                    "content": arguments if isinstance(arguments, str) else str(arguments or ""),
                }
            )
        followup_payload["messages"] = followup_messages
        followup = requests.post(
            self.endpoint_for(model_config),
            headers=self.headers_for(model_config, api_key),
            json=followup_payload,
            timeout=timeout_seconds,
        )
        followup.raise_for_status()
        return followup.json()

    def _has_search_intent(self, request):
        text_parts = [request.system_prompt or "", request.file_context or ""]
        for message in request.messages or []:
            text_parts.append(self._content_to_text(message.get("content")))
        normalized = "\n".join(text_parts).lower()
        return any(marker.lower() in normalized for marker in self.SEARCH_INTENT_MARKERS)

    def _parse_openai_response(self, data):
        if data.get("output_text"):
            content = data["output_text"]
        else:
            content_parts = []
            for item in data.get("output", []):
                if item.get("type") == "message":
                    for part in item.get("content", []):
                        if part.get("type") in {"output_text", "text"} and part.get("text"):
                            content_parts.append(part["text"])
            content = "\n".join(content_parts)
        reasoning_parts = []
        for item in data.get("output", []):
            if item.get("type") == "reasoning":
                summary = item.get("summary") or []
                for part in summary:
                    text = part.get("text") if isinstance(part, dict) else str(part)
                    if text:
                        reasoning_parts.append(text)
        return {"content": content, "reasoning_summary": "\n".join(reasoning_parts)}

    def _parse_anthropic_response(self, data):
        content_parts = []
        for part in data.get("content", []):
            if part.get("type") == "text" and part.get("text"):
                content_parts.append(part["text"])
        return {"content": "\n".join(content_parts), "reasoning_summary": ""}

    def _parse_gemini_response(self, data):
        content_parts = []
        candidates = data.get("candidates") or []
        if candidates:
            for part in candidates[0].get("content", {}).get("parts", []):
                if part.get("text"):
                    content_parts.append(part["text"])
        return {"content": "\n".join(content_parts), "reasoning_summary": ""}

    def _anthropic_payload(self, request, model_config, messages):
        system_parts = []
        anthropic_messages = []
        for message in self._attach_native_input_blocks([dict(message) for message in messages], request.native_input_blocks):
            role = message.get("role") or "user"
            if role == "system":
                text = self._content_to_text(message.get("content"))
                if text:
                    system_parts.append(text)
                continue
            if role not in {"user", "assistant"}:
                role = "user"
            content = self._content_to_anthropic_blocks(message.get("content"))
            if content:
                anthropic_messages.append({"role": role, "content": content})

        payload = {
            "model": request.model_name,
            "messages": anthropic_messages or [{"role": "user", "content": [{"type": "text", "text": "ping"}]}],
            "max_tokens": request.max_output_tokens,
            "temperature": request.temperature,
        }
        if system_parts:
            payload["system"] = "\n\n".join(system_parts)
        if self.supports_native_web_search(model_config):
            payload["tools"] = [
                {
                    "type": "web_search_20250305",
                    "name": "web_search",
                    "max_uses": 5,
                }
            ]
        return payload

    def _gemini_payload(self, request, model_config, messages):
        system_parts = []
        contents = []
        for message in self._attach_native_input_blocks([dict(message) for message in messages], request.native_input_blocks):
            role = message.get("role") or "user"
            if role == "system":
                text = self._content_to_text(message.get("content"))
                if text:
                    system_parts.append(text)
                continue
            parts = self._content_to_gemini_parts(message.get("content"))
            if parts:
                contents.append({"role": "model" if role == "assistant" else "user", "parts": parts})

        payload = {
            "contents": contents or [{"role": "user", "parts": [{"text": "ping"}]}],
            "generationConfig": {
                "temperature": request.temperature,
                "maxOutputTokens": request.max_output_tokens,
            },
        }
        if system_parts:
            payload["system_instruction"] = {"parts": [{"text": "\n\n".join(system_parts)}]}
        if self.supports_native_web_search(model_config):
            payload["tools"] = [{"google_search": {}}]
        return payload

    def _responses_input_messages(self, messages, model_config, native_input_blocks=None):
        if self.provider_family(model_config) != "doubao":
            if not native_input_blocks:
                return messages
            return self._attach_native_input_blocks([dict(message) for message in messages], native_input_blocks)

        normalized = []
        for message in messages:
            role = message.get("role") or "user"
            content = self._content_to_text(message.get("content"))
            if not content:
                continue
            normalized.append(
                {
                    "role": role,
                    "content": [
                        {
                            "type": "input_text",
                            "text": content,
                        }
                    ],
                }
            )
        return self._sanitize_doubao_responses_messages(
            self._attach_native_input_blocks(normalized, native_input_blocks or [])
        )

    def _attach_native_input_blocks(self, messages, native_input_blocks):
        if not native_input_blocks:
            return messages
        normalized = [dict(message) for message in messages]
        target_index = next(
            (index for index in range(len(normalized) - 1, -1, -1) if normalized[index].get("role") == "user"),
            None,
        )
        if target_index is None:
            normalized.append({"role": "user", "content": []})
            target_index = len(normalized) - 1

        target = dict(normalized[target_index])
        content_blocks = self._content_to_responses_blocks(target.get("content"))
        content_blocks.extend(native_input_blocks)
        target["content"] = content_blocks
        normalized[target_index] = target
        return normalized

    def _chat_completion_messages(self, messages, native_input_blocks=None):
        if not native_input_blocks:
            return messages
        chat_blocks = self._native_blocks_to_chat_completion_blocks(native_input_blocks)
        if not chat_blocks:
            return messages

        normalized = [dict(message) for message in messages]
        target_index = next(
            (index for index in range(len(normalized) - 1, -1, -1) if normalized[index].get("role") == "user"),
            None,
        )
        if target_index is None:
            normalized.append({"role": "user", "content": []})
            target_index = len(normalized) - 1

        target = dict(normalized[target_index])
        content_blocks = self._content_to_chat_completion_blocks(target.get("content"))
        content_blocks.extend(chat_blocks)
        target["content"] = content_blocks
        normalized[target_index] = target
        return normalized

    def _native_blocks_to_chat_completion_blocks(self, native_input_blocks):
        blocks = []
        for block in native_input_blocks or []:
            if block.get("type") == "input_image" and block.get("image_url"):
                blocks.append({"type": "image_url", "image_url": {"url": block["image_url"]}})
        return blocks

    def _content_to_anthropic_blocks(self, content):
        if content is None:
            return []
        if isinstance(content, list):
            blocks = []
            for item in content:
                if isinstance(item, dict) and item.get("type") == "input_image":
                    blocks.append(
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": item["media_type"],
                                "data": item["data"],
                            },
                        }
                    )
                elif isinstance(item, dict) and item.get("type") == "input_document":
                    blocks.append(
                        {
                            "type": "document",
                            "title": item.get("filename") or "document",
                            "source": {
                                "type": "base64",
                                "media_type": item["media_type"],
                                "data": item["data"],
                            },
                        }
                    )
                elif isinstance(item, dict) and item.get("type") == "input_text":
                    text = item.get("text")
                    if text:
                        blocks.append({"type": "text", "text": text})
                else:
                    text = self._content_to_text(item)
                    if text:
                        blocks.append({"type": "text", "text": text})
            return blocks
        text = self._content_to_text(content)
        return [{"type": "text", "text": text}] if text else []

    def _content_to_gemini_parts(self, content):
        if content is None:
            return []
        if isinstance(content, list):
            parts = []
            for item in content:
                if isinstance(item, dict) and item.get("type") in {"input_image", "input_file", "input_document"}:
                    parts.append(
                        {
                            "inline_data": {
                                "mime_type": item["media_type"],
                                "data": item["data"],
                            }
                        }
                    )
                elif isinstance(item, dict) and item.get("type") == "input_text":
                    text = item.get("text")
                    if text:
                        parts.append({"text": text})
                else:
                    text = self._content_to_text(item)
                    if text:
                        parts.append({"text": text})
            return parts
        text = self._content_to_text(content)
        return [{"text": text}] if text else []

    def _content_to_chat_completion_blocks(self, content):
        if content is None:
            return []
        if isinstance(content, list):
            blocks = []
            for item in content:
                if isinstance(item, dict) and item.get("type") == "image_url":
                    blocks.append(item)
                elif isinstance(item, dict) and item.get("type") == "text":
                    blocks.append(item)
                else:
                    text = self._content_to_text(item)
                    if text:
                        blocks.append({"type": "text", "text": text})
            return blocks
        text = self._content_to_text(content)
        return [{"type": "text", "text": text}] if text else []

    def _content_to_responses_blocks(self, content):
        if content is None:
            return []
        if isinstance(content, list):
            blocks = []
            for item in content:
                if isinstance(item, dict) and item.get("type"):
                    blocks.append(item)
                else:
                    text = self._content_to_text(item)
                    if text:
                        blocks.append({"type": "input_text", "text": text})
            return blocks
        text = self._content_to_text(content)
        return [{"type": "input_text", "text": text}] if text else []

    def _sanitize_doubao_responses_messages(self, messages):
        sanitized = []
        for message in messages:
            content_blocks = []
            for block in self._content_to_responses_blocks(message.get("content")):
                block_type = block.get("type")
                if block_type == "input_text":
                    text = block.get("text")
                    if text:
                        content_blocks.append({"type": "input_text", "text": str(text)})
                elif block_type == "input_image":
                    image_url = block.get("image_url")
                    if not image_url and block.get("data") and block.get("media_type"):
                        image_url = f"data:{block['media_type']};base64,{block['data']}"
                    if image_url:
                        content_blocks.append({"type": "input_image", "image_url": str(image_url)})
                else:
                    text = self._content_to_text(block)
                    if text:
                        content_blocks.append({"type": "input_text", "text": text})
            if content_blocks:
                sanitized.append({"role": message.get("role") or "user", "content": content_blocks})
        return sanitized

    def _content_to_text(self, content) -> str:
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

    def _openai_reasoning_effort(self, mode):
        if self._is_thinking_off(mode):
            return "none"
        return mode if mode in {"low", "medium", "high", "xhigh"} else "medium"

    def _gemini_reasoning_effort(self, mode):
        if self._is_thinking_off(mode):
            return "none"
        return mode if mode in {"low", "medium", "high"} else "medium"

    def _is_thinking_off(self, mode):
        return str(mode or "").lower() in {"off", "none", "disabled", "false", "0"}

    def _mock_answer(self, request: ModelRequest, model_config) -> str:
        user_text = next((message["content"] for message in reversed(request.messages) if message["role"] == "user"), "")
        context_note = "已接入文件上下文，回答会优先引用上传材料。" if request.file_context else "当前未附加文件上下文。"
        thinking_note = f"thinking 模式：{request.thinking_mode}。" if request.thinking_mode != "off" else "thinking 已关闭。"
        provider_style = {
            "openai": "我会先给出结构化结论，再列出可执行步骤。",
            "anthropic": "我会更关注表述、证据链和潜在风险。",
            "deepseek": "我会偏向代码、实验和可验证路径。",
            "gemini": "我会补充多模态或资料组织角度。",
        }.get(model_config.provider, "我会按通用科研助手方式回答。")
        return (
            f"**{model_config.display_name}**\n\n"
            f"{provider_style}\n\n"
            f"- 用户问题：{user_text or '未提供具体问题'}\n"
            f"- {context_note}\n"
            f"- {thinking_note}\n\n"
            "这是本地演示适配器生成的占位回答。配置真实 OpenAI 兼容地址和 API Key 后，系统会通过同一调度链路发起真实模型请求。"
        )

    def _mock_reasoning(self, request: ModelRequest) -> str:
        return f"已按 {request.thinking_mode} 模式整理问题、上下文和输出结构。"

    def usage_for(self, data, model_config):
        if model_config.provider == "gemini":
            usage = data.get("usageMetadata", {})
            return {
                "prompt_tokens": usage.get("promptTokenCount", 0),
                "completion_tokens": usage.get("candidatesTokenCount", 0),
            }
        return data.get("usage", {})

    def raw_response_summary(self, data, model_config):
        if model_config.provider == "gemini":
            return {"model": getattr(model_config, "model_name", "")}
        return {"id": data.get("id"), "model": data.get("model")}

    def _duration(self, started: float) -> int:
        return int((time.perf_counter() - started) * 1000)

    def _response_detail(self, response: requests.Response) -> str:
        if response.ok:
            return f"HTTP {response.status_code}"
        try:
            payload = response.json()
            message = payload.get("error", {}).get("message") or payload.get("message")
            if message:
                return f"HTTP {response.status_code}: {message}"
        except ValueError:
            pass
        return f"HTTP {response.status_code}: {response.text[:240]}"
