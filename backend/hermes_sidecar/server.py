from __future__ import annotations

import argparse
import asyncio
import os
import sys
import time
import traceback
from pathlib import Path
from typing import Any

from aiohttp import web

try:  # launched as a script: provider_routing is a sibling module
    from provider_routing import decompose_messages, provider_runtime_kwargs, split_csv
except ImportError:  # imported as a package (e.g. from tests)
    from hermes_sidecar.provider_routing import decompose_messages, provider_runtime_kwargs, split_csv


MAX_LIFECYCLE_EVENTS = 80
MAX_EVENT_DETAIL_CHARS = 420
HERMES_DEBUG = str(os.getenv("HERMES_DEBUG", "false")).strip().lower() in {"true", "1", "yes", "on"}


def duration_ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)


def truthy(value: Any) -> bool:
    return str(value or "").strip().lower() in {"true", "1", "yes", "on"}


def redact(text: str, secrets: list[str]) -> str:
    result = text or ""
    for secret in secrets:
        if secret:
            result = result.replace(secret, "[redacted]")
    return result


def compact_text(value: Any, limit: int = MAX_EVENT_DETAIL_CHARS) -> str:
    text = str(value or "").strip()
    if len(text) <= limit:
        return text
    return f"{text[:limit].rstrip()}..."


class LifecycleRecorder:
    def __init__(self, on_event=None) -> None:
        self.started = time.perf_counter()
        self.events: list[dict[str, Any]] = []
        self._last_thinking = ""
        self._reasoning_chars = 0
        self._reasoning_events = 0
        self._on_event = on_event

    def add(self, event_type: str, label: str, **payload: Any) -> None:
        if len(self.events) >= MAX_LIFECYCLE_EVENTS:
            if not any(event.get("type") == "truncated" for event in self.events):
                self.events.append(
                    {
                        "event_id": f"evt_{len(self.events) + 1:03d}",
                        "type": "truncated",
                        "label": "事件过多，已截断",
                        "at_ms": duration_ms(self.started),
                    }
                )
            return
        event = {
            "event_id": f"evt_{len(self.events) + 1:03d}",
            "type": event_type,
            "label": label,
            "at_ms": duration_ms(self.started),
        }
        for key, value in payload.items():
            if isinstance(value, str):
                event[key] = compact_text(value)
            elif value is not None:
                event[key] = value
        self.events.append(event)
        if self._on_event:
            self._on_event(event)

    def thinking(self, text: str) -> None:
        text = compact_text(text)
        if not text or text == self._last_thinking:
            return
        self._last_thinking = text
        self.add("thinking", "模型思考中")

    def reasoning(self, text: str) -> None:
        text = compact_text(text)
        if not text:
            return
        self._reasoning_chars += len(text)
        if self._reasoning_events >= 3:
            return
        if self._reasoning_events == 0 or self._reasoning_chars >= (self._reasoning_events + 1) * 320:
            self._reasoning_events += 1
            self.add("reasoning", "模型组织推理")

    def tool_start(self, tool_call_id: str, tool_name: str, args: Any) -> None:
        self.add(
            "tool_started",
            f"调用工具 {tool_name}",
            tool_call_id=tool_call_id,
            tool_name=tool_name,
            detail=compact_text(args),
        )

    def tool_complete(self, tool_call_id: str, tool_name: str, _args: Any, result: Any) -> None:
        self.add(
            "tool_completed",
            f"工具完成 {tool_name}",
            tool_call_id=tool_call_id,
            tool_name=tool_name,
            detail=compact_text(result),
        )


def ensure_neutral_soul(home_dir: Path) -> None:
    home_dir.mkdir(parents=True, exist_ok=True)
    soul_path = home_dir / "SOUL.md"
    soul_path.write_text(
        "\n".join(
            [
                "You are a neutral model runtime inside a multi-agent scientific research chat system.",
                "",
                "Do not present yourself as Hermes Agent, Nous Research, or any named persona.",
                "Do not add roleplay, biography, permanent personality, or invented identity.",
                "Answer as the selected model participating in the current research workflow.",
                "Follow the user's current instructions and the MAS-provided context exactly.",
                "Use tools only when useful. Report uncertainty and limitations plainly.",
            ]
        ),
        encoding="utf-8",
    )


def build_app(args: argparse.Namespace) -> web.Application:
    hermes_root = Path(args.hermes_root).resolve()
    hermes_home = Path(args.hermes_home).resolve()
    if str(hermes_root) not in sys.path:
        sys.path.insert(0, str(hermes_root))
    os.environ["HERMES_HOME"] = str(hermes_home)
    os.environ["HERMES_AGENT_SOURCE"] = str(hermes_root)
    ensure_neutral_soul(hermes_home)

    app = web.Application(client_max_size=8 * 1024 * 1024)
    app["api_key"] = args.api_key
    app["hermes_root"] = str(hermes_root)
    app["hermes_home"] = str(hermes_home)
    app["max_iterations"] = args.max_iterations
    app["enabled_toolsets"] = split_csv(args.enabled_toolsets)
    app["disabled_toolsets"] = split_csv(args.disabled_toolsets)
    app["skip_memory"] = args.skip_memory

    async def health(_: web.Request) -> web.Response:
        return web.json_response(
            {
                "status": "ok",
                "platform": "hermes-mas-sidecar",
                "hermes_root": app["hermes_root"],
                "hermes_home": app["hermes_home"],
            }
        )

    async def chat(request: web.Request) -> web.Response:
        auth = request.headers.get("Authorization", "")
        expected = app["api_key"]
        # Fail closed: an empty/unset sidecar key must NOT mean "allow everyone".
        if not expected or auth != f"Bearer {expected}":
            return web.json_response({"error": "unauthorized"}, status=401)
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"error": "invalid_json"}, status=400)

        started = time.perf_counter()
        model_config = body.get("model_config") or {}
        api_key = str(model_config.get("api_key") or "").strip()
        request_id = str(body.get("request_id") or "")
        model_id = str(model_config.get("model_id") or body.get("model_id") or "")
        if not api_key:
            return web.json_response(
                {
                    "request_id": request_id,
                    "model_id": model_id,
                    "status": "error",
                    "error_code": "MODEL_KEY_MISSING",
                    "error_message": "Model API key is missing.",
                    "duration_ms": duration_ms(started),
                    "metadata": {"adapter": "hermes_mas_sidecar"},
                }
            )

        user_message, system_message, history = decompose_messages(
            body.get("messages") or [],
            str(body.get("file_context") or ""),
        )
        if not user_message:
            return web.json_response(
                {
                    "request_id": request_id,
                    "model_id": model_id,
                    "status": "error",
                    "error_code": "HERMES_EMPTY_USER_MESSAGE",
                    "error_message": "No user message was found for Hermes runtime.",
                    "duration_ms": duration_ms(started),
                    "metadata": {"adapter": "hermes_mas_sidecar"},
                }
            )

        try:
            result = await asyncio.to_thread(run_hermes_turn, app, body, model_config, api_key, user_message, system_message, history)
            result["duration_ms"] = duration_ms(started)
            return web.json_response(result)
        except Exception as error:
            details = redact(str(error), [api_key])
            metadata = {"adapter": "hermes_mas_sidecar"}
            if HERMES_DEBUG:
                metadata["trace"] = redact(traceback.format_exc(limit=6), [api_key])
            return web.json_response(
                {
                    "request_id": request_id,
                    "model_id": model_id,
                    "status": "error",
                    "error_code": "HERMES_SIDECAR_ERROR",
                    "error_message": details,
                    "duration_ms": duration_ms(started),
                    "metadata": metadata,
                },
                status=500,
            )

    async def chat_stream(request: web.Request) -> web.StreamResponse:
        auth = request.headers.get("Authorization", "")
        expected = app["api_key"]
        # Fail closed: an empty/unset sidecar key must NOT mean "allow everyone".
        if not expected or auth != f"Bearer {expected}":
            return web.json_response({"error": "unauthorized"}, status=401)
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"error": "invalid_json"}, status=400)

        started = time.perf_counter()
        model_config = body.get("model_config") or {}
        api_key = str(model_config.get("api_key") or "").strip()
        request_id = str(body.get("request_id") or "")
        model_id = str(model_config.get("model_id") or body.get("model_id") or "")
        user_message, system_message, history = decompose_messages(
            body.get("messages") or [],
            str(body.get("file_context") or ""),
        )

        response = web.StreamResponse(
            status=200,
            reason="OK",
            headers={
                "Content-Type": "text/event-stream; charset=utf-8",
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
            },
        )
        await response.prepare(request)

        async def send_event(name: str, payload: dict[str, Any]) -> None:
            await response.write(f"event: {name}\ndata: {json_dumps(payload)}\n\n".encode("utf-8"))

        if not api_key:
            await send_event(
                "result",
                {
                    "request_id": request_id,
                    "model_id": model_id,
                    "status": "error",
                    "error_code": "MODEL_KEY_MISSING",
                    "error_message": "Model API key is missing.",
                    "duration_ms": duration_ms(started),
                    "metadata": {"adapter": "hermes_mas_sidecar"},
                },
            )
            await response.write_eof()
            return response
        if not user_message:
            await send_event(
                "result",
                {
                    "request_id": request_id,
                    "model_id": model_id,
                    "status": "error",
                    "error_code": "HERMES_EMPTY_USER_MESSAGE",
                    "error_message": "No user message was found for Hermes runtime.",
                    "duration_ms": duration_ms(started),
                    "metadata": {"adapter": "hermes_mas_sidecar"},
                },
            )
            await response.write_eof()
            return response

        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[tuple[str, dict[str, Any] | str | None]] = asyncio.Queue()

        def enqueue(name: str, payload: dict[str, Any] | str | None) -> None:
            loop.call_soon_threadsafe(queue.put_nowait, (name, payload))

        lifecycle = LifecycleRecorder(on_event=lambda event: enqueue("lifecycle", event))

        def on_delta(delta: str | None) -> None:
            if delta:
                enqueue("delta", {"text": delta})

        async def worker() -> None:
            try:
                result = await asyncio.to_thread(
                    run_hermes_turn,
                    app,
                    body,
                    model_config,
                    api_key,
                    user_message,
                    system_message,
                    history,
                    lifecycle,
                    on_delta,
                )
                result["duration_ms"] = duration_ms(started)
                await queue.put(("result", result))
            except Exception as error:
                details = redact(str(error), [api_key])
                metadata = {"adapter": "hermes_mas_sidecar", "lifecycle_events": lifecycle.events}
                if HERMES_DEBUG:
                    metadata["trace"] = redact(traceback.format_exc(limit=6), [api_key])
                await queue.put(
                    (
                        "result",
                        {
                            "request_id": request_id,
                            "model_id": model_id,
                            "status": "error",
                            "error_code": "HERMES_SIDECAR_ERROR",
                            "error_message": details,
                            "duration_ms": duration_ms(started),
                            "metadata": metadata,
                        },
                    )
                )
            finally:
                await queue.put(("done", None))

        task = asyncio.create_task(worker())
        try:
            while True:
                name, payload = await queue.get()
                if name == "done":
                    break
                await send_event(name, payload if isinstance(payload, dict) else {"text": payload or ""})
        finally:
            if not task.done():
                task.cancel()
            await response.write_eof()
        return response

    app.router.add_get("/health", health)
    app.router.add_post("/v1/mas/chat", chat)
    app.router.add_post("/v1/mas/chat_stream", chat_stream)
    return app


def json_dumps(payload: dict[str, Any]) -> str:
    import json

    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def run_hermes_turn(
    app: web.Application,
    body: dict[str, Any],
    model_config: dict[str, Any],
    api_key: str,
    user_message: str,
    system_message: str,
    history: list[dict[str, str]],
    lifecycle: LifecycleRecorder | None = None,
    on_delta=None,
) -> dict[str, Any]:
    from run_agent import AIAgent

    runtime = provider_runtime_kwargs(model_config)
    lifecycle = lifecycle or LifecycleRecorder()
    support_tools = truthy(model_config.get("support_tools"))
    enabled_toolsets = list(body.get("enabled_toolsets") or app["enabled_toolsets"])
    disabled_toolsets = list(body.get("disabled_toolsets") or app["disabled_toolsets"])
    max_iterations = int(body.get("max_iterations") or app["max_iterations"])
    max_tokens = int(body.get("max_output_tokens") or model_config.get("default_max_output") or 4096)
    temperature = float(body.get("temperature") if body.get("temperature") is not None else model_config.get("default_temperature") or 0.7)
    conversation_id = str(body.get("conversation_id") or "")
    message_id = str(body.get("message_id") or "")
    model_id = str(model_config.get("model_id") or body.get("model_id") or "")
    lifecycle.add(
        "queued",
        "进入 Hermes MAS sidecar",
        provider=runtime["provider"],
        api_mode=runtime["api_mode"],
        model=runtime["model"],
    )

    agent = AIAgent(
        base_url=runtime["base_url"],
        api_key=api_key,
        provider=runtime["provider"],
        api_mode=runtime["api_mode"],
        model=runtime["model"],
        max_iterations=max_iterations,
        quiet_mode=True,
        verbose_logging=False,
        enabled_toolsets=enabled_toolsets if support_tools else [],
        disabled_toolsets=disabled_toolsets,
        session_id=f"{conversation_id}:{model_id}" if conversation_id and model_id else conversation_id or None,
        max_tokens=max_tokens,
        request_overrides={"temperature": temperature},
        skip_context_files=False,
        load_soul_identity=False,
        skip_memory=truthy(body.get("skip_memory")) or truthy(app["skip_memory"]),
        platform="api_server",
        gateway_session_key=f"ai-research-chat:{conversation_id}" if conversation_id else None,
        thinking_callback=lifecycle.thinking,
        reasoning_callback=lifecycle.reasoning,
        stream_delta_callback=on_delta,
        tool_start_callback=lifecycle.tool_start,
        tool_complete_callback=lifecycle.tool_complete,
    )
    result = agent.run_conversation(
        user_message,
        system_message=system_message or None,
        conversation_history=history or None,
        task_id=message_id or None,
    )
    content = result.get("final_response") or ""
    lifecycle.add(
        "completed" if content else "failed",
        "模型回复完成" if content else "模型未返回内容",
        api_calls=result.get("api_calls"),
        session_id=result.get("session_id"),
    )
    return {
        "request_id": str(body.get("request_id") or ""),
        "model_id": model_id,
        "status": "completed" if content else "error",
        "content": content,
        "reasoning_summary": "",
        "raw_response": {
            "api_calls": result.get("api_calls"),
            "completed": result.get("completed"),
            "session_id": result.get("session_id"),
        },
        "input_tokens": getattr(agent, "session_prompt_tokens", 0) or 0,
        "output_tokens": getattr(agent, "session_completion_tokens", 0) or 0,
        "error_code": "" if content else "HERMES_EMPTY_RESPONSE",
        "error_message": "" if content else "Hermes returned an empty response.",
        "metadata": {
            "adapter": "hermes_mas_sidecar",
            "provider": runtime["provider"],
            "api_mode": runtime["api_mode"],
            "model": runtime["model"],
            "lifecycle_events": lifecycle.events,
            "api_calls": result.get("api_calls"),
            "session_id": result.get("session_id"),
        },
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Hermes MAS sidecar for AI Research Chat.")
    parser.add_argument("--host", default=os.getenv("HERMES_SIDECAR_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("HERMES_SIDECAR_PORT", "8643")))
    parser.add_argument("--api-key", default=os.getenv("HERMES_SIDECAR_API_KEY", "local-hermes-sidecar-key"))
    parser.add_argument("--hermes-root", default=os.getenv("HERMES_AGENT_SOURCE", str(Path(__file__).resolve().parents[3] / "_external" / "hermes-agent")))
    parser.add_argument("--hermes-home", default=os.getenv("HERMES_HOME_DIR", str(Path(__file__).resolve().parents[1] / "data" / "hermes_home")))
    parser.add_argument("--max-iterations", type=int, default=int(os.getenv("HERMES_MAX_ITERATIONS", "30")))
    parser.add_argument("--enabled-toolsets", default=os.getenv("HERMES_ENABLED_TOOLSETS", "research"))
    parser.add_argument("--disabled-toolsets", default=os.getenv("HERMES_DISABLED_TOOLSETS", ""))
    parser.add_argument("--skip-memory", action="store_true", default=truthy(os.getenv("HERMES_SKIP_MEMORY", "false")))
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    app = build_app(args)
    web.run_app(app, host=args.host, port=args.port, print=None)


if __name__ == "__main__":
    main()
