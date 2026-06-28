from flask import current_app

from app.adapters.base_adapter import BaseModelAdapter, ModelRequest
from app.adapters.hermes_adapter import HermesModelAdapter
from app.adapters.provider_asset_adapter import ProviderAssetAdapter
from app.models.db_models import new_id


class ModelScheduler:
    def __init__(self, secret: str):
        self.adapter = BaseModelAdapter(secret)
        self.hermes_adapter = HermesModelAdapter(secret, current_app.config)

    def run_model(self, conversation_id, user_message_id, model_config, messages, thinking, file_context="", file_ids=None):
        request = self._build_request(conversation_id, user_message_id, model_config, messages, thinking, file_context, stream=False, file_ids=file_ids)
        hermes_eligible = self._should_use_hermes(model_config, request)
        if hermes_eligible:
            hermes_response = self.hermes_adapter.chat(request, model_config)
            if hermes_response is not None:
                hermes_response.metadata = {**(hermes_response.metadata or {}), **request.metadata}
                return hermes_response
        response = self.adapter.chat(request, model_config)
        extra = {"fallback_from": "hermes_mas_sidecar"} if hermes_eligible else {}
        if extra:
            current_app.logger.warning("Hermes path produced no response for model %s; used legacy adapter.", model_config.id)
        response.metadata = {**(response.metadata or {}), **request.metadata, **extra}
        return response

    def stream_model_events(self, conversation_id, user_message_id, model_config, messages, thinking, file_context="", file_ids=None):
        request = self._build_request(conversation_id, user_message_id, model_config, messages, thinking, file_context, stream=True, file_ids=file_ids)
        emitted = False
        if self._should_use_hermes(model_config, request):
            for event in self.hermes_adapter.stream_chat(request, model_config):
                emitted = True
                yield event
        if not emitted:
            response = self.adapter.chat(request, model_config)
            response.metadata = {**(response.metadata or {}), **request.metadata}
            yield {"event": "result", "data": self._response_payload(response)}

    def _build_request(self, conversation_id, user_message_id, model_config, messages, thinking, file_context="", stream=False, file_ids=None):
        metadata = {}
        native_input_blocks = []
        if file_ids:
            native_input = ProviderAssetAdapter.build_native_model_input(model_config, file_ids)
            metadata["file_delivery_plan"] = native_input["plan"]
            native_input_blocks = native_input["content_blocks"]
        request = ModelRequest(
            request_id=new_id("request"),
            conversation_id=conversation_id,
            message_id=user_message_id,
            model_id=model_config.id,
            provider=model_config.provider,
            model_name=model_config.model_name,
            messages=messages,
            temperature=model_config.default_temperature,
            max_output_tokens=model_config.default_max_output,
            thinking_mode=thinking["effective_thinking_mode"],
            thinking_budget=thinking["thinking_budget"],
            file_context=file_context,
            native_input_blocks=native_input_blocks,
            stream=stream,
            timeout_seconds=model_config.timeout_seconds,
            metadata=metadata,
        )
        return request

    @staticmethod
    def _should_use_hermes(model_config, request=None) -> bool:
        if request and request.native_input_blocks:
            return False
        provider = (model_config.provider or "").lower()
        version_label = (getattr(model_config, "version_label", "") or "").lower()
        base_url = (model_config.base_url or "").lower()
        model_name = (model_config.model_name or "").lower()
        is_doubao = version_label == "doubao" or model_name.startswith("doubao-") or "volces.com" in base_url or "volcengine" in base_url
        return not (provider == "openai_responses" and is_doubao)

    @staticmethod
    def _response_payload(response):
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
