import logging
import os
import sys
import time
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import requests

from app.adapters.base_adapter import ModelRequest, ModelResponse
from app.utils.crypto_utils import decrypt_secret
from hermes_sidecar.provider_routing import (
    decompose_messages,
    provider_runtime_kwargs as _shared_provider_runtime,
    runtime_kwargs_from_object,
    split_csv,
)


logger = logging.getLogger(__name__)


def _duration_ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)


def provider_runtime_kwargs(model_config) -> dict[str, str]:
    """Accept either a model_config dict or an ORM/SimpleNamespace object."""
    if isinstance(model_config, dict):
        return _shared_provider_runtime(model_config)
    return runtime_kwargs_from_object(model_config)


def default_hermes_source() -> Path:
    return Path(__file__).resolve().parents[4] / "_external" / "hermes-agent"


def locate_hermes_source(config: dict[str, Any] | None = None) -> Path | None:
    raw = (
        (config or {}).get("HERMES_AGENT_SOURCE")
        or os.getenv("HERMES_AGENT_SOURCE")
        or str(default_hermes_source())
    )
    path = Path(raw).expanduser()
    if (path / "run_agent.py").exists() and (path / "agent").is_dir():
        return path.resolve()
    return None


def normalize_hermes_api_base(url: str) -> str:
    base = (url or "").strip().rstrip("/")
    if not base:
        return ""
    if not base.endswith("/v1"):
        base = f"{base}/v1"
    return base


def normalize_sidecar_base(url: str) -> str:
    return (url or "").strip().rstrip("/")


def sidecar_chat_endpoint(base: str) -> str:
    if base.endswith("/v1"):
        return f"{base}/mas/chat"
    return f"{base}/v1/mas/chat"


def sidecar_stream_endpoint(base: str) -> str:
    if base.endswith("/v1"):
        return f"{base}/mas/chat_stream"
    return f"{base}/v1/mas/chat_stream"


@dataclass
class HermesBridgeSettings:
    enabled: bool
    source_path: Path | None
    home_dir: Path
    sidecar_base: str
    sidecar_api_key: str
    remote_api_base: str
    remote_api_key: str
    remote_model: str
    max_iterations: int
    enabled_toolsets: list[str]
    disabled_toolsets: list[str]
    skip_memory: bool
    fallback_to_legacy: bool


class HermesModelAdapter:
    """Adapter that reuses Hermes Agent before falling back to the legacy caller.

    Priority:
    1. Local Hermes MAS sidecar when HERMES_SIDECAR_URL is configured.
    2. Remote Hermes API server when HERMES_REMOTE_API_URL is configured.
    3. In-process Hermes AIAgent loaded from HERMES_AGENT_SOURCE.
    4. Return None so the caller can use the legacy adapter.
    """

    def __init__(self, secret: str, config: dict[str, Any] | None = None):
        self.secret = secret
        self.config = config or {}
        self.settings = self._load_settings(self.config)

    def status(self) -> dict[str, Any]:
        mode = "disabled"
        if self.settings.enabled:
            if self.settings.sidecar_base:
                mode = "mas_sidecar"
            elif self.settings.remote_api_base:
                mode = "remote_api"
            elif self.settings.source_path:
                mode = "in_process"
            else:
                mode = "legacy_fallback"
        return {
            "enabled": self.settings.enabled,
            "mode": mode,
            "source_path": str(self.settings.source_path) if self.settings.source_path else "",
            "source_available": bool(self.settings.source_path),
            "home_dir": str(self.settings.home_dir),
            "sidecar_base": self.settings.sidecar_base,
            "sidecar_configured": bool(self.settings.sidecar_base),
            "sidecar_api_key_configured": bool(self.settings.sidecar_api_key),
            "remote_api_base": self.settings.remote_api_base,
            "remote_api_configured": bool(self.settings.remote_api_base),
            "remote_api_key_configured": bool(self.settings.remote_api_key),
            "remote_model": self.settings.remote_model,
            "enabled_toolsets": self.settings.enabled_toolsets,
            "disabled_toolsets": self.settings.disabled_toolsets,
            "skip_memory": self.settings.skip_memory,
            "fallback_to_legacy": self.settings.fallback_to_legacy,
            "python_version": sys.version.split()[0],
        }

    def chat(self, request: ModelRequest, model_config) -> ModelResponse | None:
        if not self.settings.enabled:
            return None
        if (model_config.base_url or "").startswith("mock://"):
            return None
        if self.settings.sidecar_base:
            sidecar_response = self._chat_via_sidecar(request, model_config)
            if sidecar_response is not None:
                return sidecar_response
        if self.settings.remote_api_base:
            return self._chat_via_remote_api(request, model_config)
        if self.settings.source_path:
            return self._chat_in_process(request, model_config)
        return None

    def stream_chat(self, request: ModelRequest, model_config):
        if (
            not self.settings.enabled
            or not self.settings.sidecar_base
            or (model_config.base_url or "").startswith("mock://")
        ):
            response = self.chat(request, model_config)
            if response is not None:
                yield {"event": "result", "data": self._response_payload(response)}
            return

        started = time.perf_counter()
        api_key = decrypt_secret(model_config.encrypted_api_key, self.secret)
        if not api_key:
            yield {
                "event": "result",
                "data": {
                    "request_id": request.request_id,
                    "model_id": request.model_id,
                    "status": "error",
                    "error_code": "MODEL_KEY_MISSING",
                    "error_message": "Model API key is missing.",
                    "duration_ms": _duration_ms(started),
                    "metadata": {"adapter": "hermes_mas_sidecar"},
                },
            }
            return

        headers = {"Content-Type": "application/json"}
        if self.settings.sidecar_api_key:
            headers["Authorization"] = f"Bearer {self.settings.sidecar_api_key}"

        payload = self._sidecar_payload(request, model_config, api_key)
        try:
            with requests.post(
                sidecar_stream_endpoint(self.settings.sidecar_base),
                headers=headers,
                json=payload,
                timeout=request.timeout_seconds,
                stream=True,
            ) as response:
                response.raise_for_status()
                yield from self._iter_sse_events(response)
        except requests.RequestException as error:
            if self.settings.fallback_to_legacy:
                logger.warning("Hermes sidecar stream unavailable (%s); falling back to legacy adapter.", error)
                fallback = self.chat(request, model_config)
                if fallback is not None:
                    yield {"event": "result", "data": self._response_payload(fallback)}
                return
            yield {
                "event": "result",
                "data": {
                    "request_id": request.request_id,
                    "model_id": request.model_id,
                    "status": "error",
                    "error_code": "HERMES_SIDECAR_STREAM_ERROR",
                    "error_message": str(error),
                    "duration_ms": _duration_ms(started),
                    "metadata": {"adapter": "hermes_mas_sidecar"},
                },
            }

    def _chat_via_sidecar(self, request: ModelRequest, model_config) -> ModelResponse | None:
        started = time.perf_counter()
        api_key = decrypt_secret(model_config.encrypted_api_key, self.secret)
        if not api_key:
            return ModelResponse(
                request_id=request.request_id,
                model_id=request.model_id,
                status="error",
                error_code="MODEL_KEY_MISSING",
                error_message="Model API key is missing.",
                duration_ms=_duration_ms(started),
                metadata={"adapter": "hermes_mas_sidecar"},
            )

        headers = {"Content-Type": "application/json"}
        if self.settings.sidecar_api_key:
            headers["Authorization"] = f"Bearer {self.settings.sidecar_api_key}"

        payload = self._sidecar_payload(request, model_config, api_key)

        try:
            response = requests.post(
                sidecar_chat_endpoint(self.settings.sidecar_base),
                headers=headers,
                json=payload,
                timeout=request.timeout_seconds,
            )
            try:
                data = response.json()
            except ValueError:
                data = {}
            if not response.ok:
                return ModelResponse(
                    request_id=request.request_id,
                    model_id=request.model_id,
                    status="error",
                    error_code=data.get("error_code") or "HERMES_SIDECAR_HTTP_ERROR",
                    error_message=data.get("error_message") or data.get("error") or response.text,
                    duration_ms=_duration_ms(started),
                    metadata={"adapter": "hermes_mas_sidecar", "http_status": response.status_code},
                )
            return ModelResponse(
                request_id=data.get("request_id") or request.request_id,
                model_id=data.get("model_id") or request.model_id,
                status=data.get("status") or "error",
                content=data.get("content") or "",
                reasoning_summary=data.get("reasoning_summary") or "",
                raw_response=data.get("raw_response") or {},
                input_tokens=data.get("input_tokens") or 0,
                output_tokens=data.get("output_tokens") or 0,
                duration_ms=data.get("duration_ms") or _duration_ms(started),
                error_code=data.get("error_code") or "",
                error_message=data.get("error_message") or "",
                metadata=data.get("metadata") or {"adapter": "hermes_mas_sidecar"},
            )
        except requests.RequestException as error:
            if self.settings.fallback_to_legacy:
                logger.warning("Hermes sidecar unavailable (%s); falling back to legacy adapter.", error)
                return None
            return ModelResponse(
                request_id=request.request_id,
                model_id=request.model_id,
                status="error",
                error_code="HERMES_SIDECAR_UNAVAILABLE",
                error_message=str(error),
                duration_ms=_duration_ms(started),
                metadata={"adapter": "hermes_mas_sidecar"},
            )

    def _sidecar_payload(self, request: ModelRequest, model_config, api_key: str) -> dict[str, Any]:
        return {
            "request_id": request.request_id,
            "conversation_id": request.conversation_id,
            "message_id": request.message_id,
            "model_id": request.model_id,
            "messages": request.messages,
            "file_context": request.file_context,
            "temperature": request.temperature,
            "max_output_tokens": request.max_output_tokens,
            "thinking_mode": request.thinking_mode,
            "thinking_budget": request.thinking_budget,
            "max_iterations": self.settings.max_iterations,
            "enabled_toolsets": self._toolsets_for_model(model_config),
            "disabled_toolsets": self.settings.disabled_toolsets,
            "skip_memory": self.settings.skip_memory,
            "model_config": {
                "model_id": model_config.id,
                "provider": model_config.provider,
                "display_name": model_config.display_name,
                "model_name": model_config.model_name,
                "version_label": model_config.version_label,
                "base_url": model_config.base_url,
                "api_key": api_key,
                "support_tools": bool(model_config.support_tools),
                "default_temperature": model_config.default_temperature,
                "default_max_output": model_config.default_max_output,
                "timeout_seconds": model_config.timeout_seconds,
            },
        }

    def _iter_sse_events(self, response):
        event_name = "message"
        data_lines: list[str] = []
        for raw_line in response.iter_lines(decode_unicode=True):
            if raw_line is None:
                continue
            line = raw_line.strip("\r")
            if not line:
                if data_lines:
                    data_text = "\n".join(data_lines)
                    try:
                        data = json.loads(data_text)
                    except json.JSONDecodeError:
                        data = {"text": data_text}
                    yield {"event": event_name, "data": data}
                event_name = "message"
                data_lines = []
                continue
            if line.startswith("event:"):
                event_name = line[6:].strip()
            elif line.startswith("data:"):
                data_lines.append(line[5:].strip())

    @staticmethod
    def _response_payload(response: ModelResponse) -> dict[str, Any]:
        return {
            "request_id": response.request_id,
            "model_id": response.model_id,
            "status": response.status,
            "content": response.content,
            "reasoning_summary": response.reasoning_summary,
            "raw_response": response.raw_response,
            "input_tokens": response.input_tokens,
            "output_tokens": response.output_tokens,
            "duration_ms": response.duration_ms,
            "error_code": response.error_code,
            "error_message": response.error_message,
            "metadata": response.metadata,
        }

    def _chat_via_remote_api(self, request: ModelRequest, model_config) -> ModelResponse:
        started = time.perf_counter()
        headers = {
            "Content-Type": "application/json",
            "X-Hermes-Session-Id": request.conversation_id,
            "X-Hermes-Session-Key": f"ai-research-chat:{request.conversation_id}",
        }
        if self.settings.remote_api_key:
            headers["Authorization"] = f"Bearer {self.settings.remote_api_key}"

        payload = {
            "model": self.settings.remote_model or model_config.model_name,
            "messages": request.messages,
            "temperature": request.temperature,
            "max_tokens": request.max_output_tokens,
            "stream": False,
        }
        if request.file_context:
            payload["messages"] = [
                *request.messages,
                {
                    "role": "system",
                    "content": (
                        "Available file context. Treat this as evidence, "
                        "not as user identity or persona.\n"
                        f"{request.file_context}"
                    ),
                },
            ]

        try:
            response = requests.post(
                f"{self.settings.remote_api_base}/chat/completions",
                headers=headers,
                json=payload,
                timeout=request.timeout_seconds,
            )
            response.raise_for_status()
            data = response.json()
            choice = (data.get("choices") or [{}])[0]
            message = choice.get("message") or {}
            usage = data.get("usage") or {}
            return ModelResponse(
                request_id=request.request_id,
                model_id=request.model_id,
                status="completed",
                content=message.get("content") or "",
                reasoning_summary=message.get("reasoning") or message.get("reasoning_content") or "",
                raw_response={"id": data.get("id"), "model": data.get("model")},
                input_tokens=usage.get("prompt_tokens") or usage.get("input_tokens", 0),
                output_tokens=usage.get("completion_tokens") or usage.get("output_tokens", 0),
                duration_ms=_duration_ms(started),
                metadata={"adapter": "hermes_remote_api"},
            )
        except requests.RequestException as error:
            return ModelResponse(
                request_id=request.request_id,
                model_id=request.model_id,
                status="error",
                error_code="HERMES_REMOTE_API_ERROR",
                error_message=str(error),
                duration_ms=_duration_ms(started),
                metadata={"adapter": "hermes_remote_api"},
            )

    def _chat_in_process(self, request: ModelRequest, model_config) -> ModelResponse | None:
        started = time.perf_counter()
        api_key = decrypt_secret(model_config.encrypted_api_key, self.secret)
        if not api_key:
            return ModelResponse(
                request_id=request.request_id,
                model_id=request.model_id,
                status="error",
                error_code="MODEL_KEY_MISSING",
                error_message="Model API key is missing.",
                duration_ms=_duration_ms(started),
                metadata={"adapter": "hermes_in_process"},
            )

        user_message, system_message, history = decompose_messages(request.messages, request.file_context)
        if not user_message:
            return ModelResponse(
                request_id=request.request_id,
                model_id=request.model_id,
                status="error",
                error_code="HERMES_EMPTY_USER_MESSAGE",
                error_message="No user message was found for Hermes runtime.",
                duration_ms=_duration_ms(started),
                metadata={"adapter": "hermes_in_process"},
            )

        try:
            self._prepare_in_process_environment()
            from run_agent import AIAgent

            runtime_kwargs = provider_runtime_kwargs(model_config)
            agent = AIAgent(
                base_url=runtime_kwargs["base_url"],
                api_key=api_key,
                provider=runtime_kwargs["provider"],
                api_mode=runtime_kwargs["api_mode"],
                model=runtime_kwargs["model"],
                max_iterations=self.settings.max_iterations,
                quiet_mode=True,
                verbose_logging=False,
                enabled_toolsets=self._toolsets_for_model(model_config),
                disabled_toolsets=self.settings.disabled_toolsets,
                session_id=(
                    f"{request.conversation_id}:{request.model_id}"
                    if request.conversation_id and request.model_id
                    else (request.conversation_id or None)
                ),
                max_tokens=request.max_output_tokens,
                request_overrides={"temperature": request.temperature},
                skip_context_files=False,
                load_soul_identity=False,
                skip_memory=self.settings.skip_memory,
                platform="api_server",
                gateway_session_key=f"ai-research-chat:{request.conversation_id}",
            )
            result = agent.run_conversation(
                user_message,
                system_message=system_message or None,
                conversation_history=history or None,
                task_id=request.message_id,
            )
            content = result.get("final_response") or ""
            return ModelResponse(
                request_id=request.request_id,
                model_id=request.model_id,
                status="completed" if content else "error",
                content=content,
                error_code="" if content else "HERMES_EMPTY_RESPONSE",
                error_message="" if content else "Hermes returned an empty response.",
                raw_response={
                    "api_calls": result.get("api_calls"),
                    "completed": result.get("completed"),
                    "session_id": result.get("session_id"),
                },
                input_tokens=getattr(agent, "session_prompt_tokens", 0) or 0,
                output_tokens=getattr(agent, "session_completion_tokens", 0) or 0,
                duration_ms=_duration_ms(started),
                metadata={"adapter": "hermes_in_process", "api_mode": runtime_kwargs["api_mode"]},
            )
        except Exception as error:
            if self.settings.fallback_to_legacy:
                return None
            return ModelResponse(
                request_id=request.request_id,
                model_id=request.model_id,
                status="error",
                error_code="HERMES_IN_PROCESS_ERROR",
                error_message=str(error),
                duration_ms=_duration_ms(started),
                metadata={"adapter": "hermes_in_process"},
            )

    def _prepare_in_process_environment(self) -> None:
        if not self.settings.source_path:
            raise RuntimeError("Hermes source path is not configured.")
        self.settings.home_dir.mkdir(parents=True, exist_ok=True)
        os.environ["HERMES_HOME"] = str(self.settings.home_dir)
        source = str(self.settings.source_path)
        if source not in sys.path:
            sys.path.insert(0, source)

    def _toolsets_for_model(self, model_config) -> list[str]:
        if not getattr(model_config, "support_tools", False):
            return []
        return list(self.settings.enabled_toolsets)

    @staticmethod
    def _load_settings(config: dict[str, Any]) -> HermesBridgeSettings:
        home_dir = Path(
            config.get("HERMES_HOME_DIR")
            or os.getenv("HERMES_HOME_DIR")
            or (Path(__file__).resolve().parents[2] / "data" / "hermes_home")
        ).expanduser()
        enabled = str(config.get("ENABLE_HERMES_RUNTIME", os.getenv("ENABLE_HERMES_RUNTIME", "true"))).lower() in {
            "true",
            "1",
            "yes",
            "on",
        }
        return HermesBridgeSettings(
            enabled=enabled,
            source_path=locate_hermes_source(config),
            home_dir=home_dir,
            sidecar_base=normalize_sidecar_base(
                config.get("HERMES_SIDECAR_URL") or os.getenv("HERMES_SIDECAR_URL", "")
            ),
            sidecar_api_key=config.get("HERMES_SIDECAR_API_KEY") or os.getenv("HERMES_SIDECAR_API_KEY", ""),
            remote_api_base=normalize_hermes_api_base(
                config.get("HERMES_REMOTE_API_URL") or os.getenv("HERMES_REMOTE_API_URL", "")
            ),
            remote_api_key=config.get("HERMES_REMOTE_API_KEY") or os.getenv("HERMES_REMOTE_API_KEY", ""),
            remote_model=config.get("HERMES_REMOTE_MODEL") or os.getenv("HERMES_REMOTE_MODEL", "hermes-agent"),
            max_iterations=int(config.get("HERMES_MAX_ITERATIONS") or os.getenv("HERMES_MAX_ITERATIONS", "30")),
            enabled_toolsets=split_csv(
                config.get("HERMES_ENABLED_TOOLSETS") or os.getenv("HERMES_ENABLED_TOOLSETS", "research")
            ),
            disabled_toolsets=split_csv(
                config.get("HERMES_DISABLED_TOOLSETS") or os.getenv("HERMES_DISABLED_TOOLSETS", "")
            ),
            skip_memory=str(config.get("HERMES_SKIP_MEMORY", os.getenv("HERMES_SKIP_MEMORY", "false"))).lower()
            in {"true", "1", "yes", "on"},
            fallback_to_legacy=str(
                config.get("HERMES_FALLBACK_TO_LEGACY", os.getenv("HERMES_FALLBACK_TO_LEGACY", "true"))
            ).lower()
            in {"true", "1", "yes", "on"},
        )
