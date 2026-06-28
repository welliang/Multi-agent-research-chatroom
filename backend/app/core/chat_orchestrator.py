import json
import re

from flask import current_app

from app.adapters.base_adapter import BaseModelAdapter, ModelRequest, ModelResponse
from app.core.context_budget import estimate_tokens, fit_text, input_budget, pack_sections
from app.core.mention_parser import MentionParser
from app.core.model_scheduler import ModelScheduler
from app.core.open_discussion_controller import OpenDiscussionController, choose_judge_model
from app.core.permission_guard import PermissionGuard
from app.core.thinking_policy import ThinkingPolicy
from app.extensions import db
from app.models.db_models import AutoComment, Message, ModelConfig
from app.services.conversation_service import ConversationService
from app.services.conversation_memory_service import ConversationMemoryService
from app.services.retrieval_service import RetrievalService
from app.services.file_service import FileService
from app.services.image_generation_service import ImageGenerationError, ImageGenerationService
from app.services.log_service import LogService
from app.services.model_capability_service import ModelCapabilityService
from app.services.model_service import ModelService
from app.services.template_service import TemplateService
from app.services.web_search_service import WebSearchService


VALID_DISCUSSION_MODES = {"direct", "open_chat", "converge"}

TASK_MODE_POLICIES = {
    "chat": {
        "label": "普通对话",
        "default_discussion_mode": "direct",
        "thinking_task_type": "chat",
        "instruction": "",
    },
    "research": {
        "label": "开放研究讨论",
        "default_discussion_mode": "open_chat",
        "thinking_task_type": "review",
        "instruction": "任务目标：围绕用户话题展开开放研究讨论，优先提出观点、证据需求、反例、可验证路径和后续问题。",
    },
    "synthesis": {
        "label": "收敛迭代",
        "default_discussion_mode": "converge",
        "thinking_task_type": "methodology",
        "instruction": "任务目标：把多位模型的意见迭代成更好的统一方案，保留关键分歧、证据缺口和可执行下一步。",
    },
    "report": {
        "label": "研究报告",
        "default_discussion_mode": "converge",
        "thinking_task_type": "review",
        "instruction": "任务目标：生成结构化研究报告。请包含标题、摘要、问题背景、证据/材料分析、方法、结论、局限与下一步建议。",
    },
    "slides": {
        "label": "PPT 大纲",
        "default_discussion_mode": "converge",
        "thinking_task_type": "review",
        "instruction": "任务目标：生成可转成 PPT 的页面级大纲。请按页输出，每页包含标题、核心要点、建议图表或视觉元素。",
    },
    "table": {
        "label": "表格分析",
        "default_discussion_mode": "converge",
        "thinking_task_type": "experiment",
        "instruction": "任务目标：生成适合表格化的分析结果。请优先输出 Markdown 表格，并补充字段含义、判断标准和不确定性。",
    },
    "image": {
        "label": "文生图",
        "default_discussion_mode": "direct",
        "thinking_task_type": "chat",
        "instruction": "任务目标：进行图像生成。请把用户需求理解为图像提示词，必要时参考本轮上传图片或材料。",
    },
}

TASK_MODE_ALIASES = {
    "image_generation": "image",
    "picture": "image",
    "ppt": "slides",
    "presentation": "slides",
    "spreadsheet": "table",
}

CHAT_RESPONSE_STYLE_POLICIES = {
    "quick": {
        "label": "速答",
        "instruction": "回复参数：速答。请优先给出直接结论和必要理由，避免展开长篇背景，适合快速确认方向。",
    },
    "standard": {
        "label": "标准",
        "instruction": "回复参数：标准。请给出清晰结论、关键依据和可执行建议，保持结构化但不过度铺陈。",
    },
    "thorough": {
        "label": "详解",
        "instruction": "回复参数：详解。请展开分析链路、假设、证据需求、风险和下一步，适合需要深入理解的问题。",
    },
}

CONVERGENCE_DEPTH_POLICIES = {
    "calibrate": {
        "label": "校准",
        "instruction": "收敛参数：校准。请轻量修订已有观点，优先纠偏、补缺口和明确不确定性，不要完全推翻原结构。",
    },
    "refine": {
        "label": "深修",
        "instruction": "收敛参数：深修。请系统整合前文观点，合并重复内容，处理分歧，并输出更完整、更稳健的方案。",
    },
    "rebuild": {
        "label": "重构",
        "instruction": "收敛参数：重构。请在保留关键证据和约束的前提下重新组织方案，可重排结构、替换框架并给出最终版本。",
    },
}


class ChatOrchestrator:
    def __init__(self):
        self.parser = MentionParser()
        self.guard = PermissionGuard()
        self.thinking_policy = ThinkingPolicy()

    def send(self, payload):
        requested_model = ModelService.get_available_model(payload.get("model_id"))
        default_model = requested_model or ModelService.default_model()
        conversation = ConversationService.ensure_conversation(
            payload.get("conversation_id"),
            default_model_id=(default_model.id if default_model else None),
        )
        raw_text = payload.get("raw_text", "").strip()
        task_mode = self._normalize_task_mode(payload.get("task_mode"))
        discussion_mode = self._normalize_discussion_mode(payload.get("discussion_mode"), task_mode)
        chat_response_style = self._normalize_chat_response_style(payload.get("chat_response_style"))
        convergence_depth = self._normalize_convergence_depth(payload.get("convergence_depth"))
        speech_depth = payload.get("speech_depth") or "deep"
        discussion_round_limit = payload.get("discussion_round_limit") or 12
        mode_tuning_meta = self._mode_tuning_meta(task_mode, chat_response_style, convergence_depth)
        task_policy = TASK_MODE_POLICIES[task_mode]
        thinking_task_type = payload.get("task_type") or task_policy["thinking_task_type"]
        model_dicts = ModelService.list_models()
        parse_result = self.parser.parse(raw_text, model_dicts, default_model.id if default_model else conversation.default_model_id)
        self._apply_explicit_targets(parse_result, payload.get("target_model_ids") or [], model_dicts)
        template = TemplateService.get_template(payload.get("template_id"))
        prompt_text = self._task_prompt(self._merge_template(parse_result.clean_text or raw_text, template), task_mode, chat_response_style, convergence_depth)
        file_ids = payload.get("file_ids") or []
        FileService.attach_files_to_conversation(file_ids, conversation.id)
        file_bundle = FileService.context_bundle_for_files(file_ids, prompt_text)
        file_context = file_bundle.get("context", "")
        file_evidence_meta = self._file_evidence_meta(file_bundle)
        web_search_bundle = WebSearchService.context_bundle_for_prompt(parse_result.clean_text or raw_text)
        web_evidence_meta = self._web_search_meta(web_search_bundle)
        web_search_context = web_search_bundle.get("context", "")
        attachment_meta = self._file_attachment_meta(file_ids)

        user_message = ConversationService.add_message(
            conversation.id,
            "user",
            raw_text,
            "user",
            meta={
                "clean_text": parse_result.clean_text,
                "template_id": payload.get("template_id"),
                "file_ids": file_ids,
                "attachments": attachment_meta,
                "task_mode": task_mode,
                "discussion_mode": discussion_mode,
                **mode_tuning_meta,
                "speech_depth": speech_depth,
                "discussion_round_limit": discussion_round_limit,
                **file_evidence_meta,
                **web_evidence_meta,
            },
        )
        ConversationMemoryService.absorb_message(user_message)
        ConversationMemoryService.maybe_compress(conversation.id, self._make_summarizer(default_model))

        responses = []
        if parse_result.unknown_mentions or parse_result.disabled_mentions:
            responses.extend(self._mention_errors(conversation.id, user_message.id, parse_result))

        scheduler = ModelScheduler(current_app.config["API_KEY_ENCRYPTION_SECRET"])
        target_ids = self._resolve_target_ids(parse_result, model_dicts, default_model.id if default_model else None, discussion_mode)
        loop_target_ids = target_ids
        if discussion_mode == "open_chat" and len(target_ids) > 1:
            responses.extend(
                self._run_open_discussion(
                    payload,
                    scheduler,
                    conversation.id,
                    user_message.id,
                    prompt_text,
                    task_mode,
                    task_policy,
                    thinking_task_type,
                    file_context,
                    file_evidence_meta,
                    web_search_context,
                    web_evidence_meta,
                    file_ids,
                    target_ids,
                    default_model,
                    speech_depth,
                    discussion_round_limit,
                )
            )
            loop_target_ids = []
        open_transcript = []
        for turn_index, model_id in enumerate(loop_target_ids, start=1):
            model = ModelConfig.query.get(model_id)
            ok, code, message = self.guard.validate_model_call(model)
            if not ok:
                error_response = self._error_message(conversation.id, user_message.id, model, code, message)
                responses.append(error_response)
                continue
            thinking = self.thinking_policy.resolve(
                model,
                payload.get("thinking_override", model.thinking_mode),
                thinking_task_type,
            )
            turn_prompt = self._discussion_prompt(prompt_text, discussion_mode, task_mode, model, open_transcript, turn_index, len(target_ids))
            image_response = self._try_image_generation(
                conversation.id,
                user_message.id,
                model,
                turn_prompt,
                thinking,
                file_ids,
                {
                    "task_mode": task_mode,
                    "task_label": task_policy["label"],
                    "discussion_mode": discussion_mode,
                    **mode_tuning_meta,
                    "speech_depth": speech_depth,
                    "discussion_round_limit": discussion_round_limit,
                    "turn_index": turn_index,
                    "turn_count": len(target_ids),
                    **file_evidence_meta,
                    **web_evidence_meta,
                },
                image_model=payload.get("image_model", ""),
                size=payload.get("size"),
                max_images=payload.get("max_images"),
                output_format=payload.get("output_format", "png"),
                response_format=payload.get("response_format", "b64_json"),
                watermark=bool(payload.get("watermark", False)),
                web_search=bool(payload.get("web_search", False)),
                sequential_image_generation=payload.get("sequential_image_generation"),
            )
            if image_response:
                responses.append(image_response)
                open_transcript.append({"model": model.display_name, "content": image_response.get("content", "")})
                continue
            history = self._compose_messages(conversation.id, turn_prompt, model, payload, mode="direct", exclude_message_id=user_message.id)
            model_file_context = self._model_file_context(file_context, web_search_context, model)
            model_response = scheduler.run_model(conversation.id, user_message.id, model, history, thinking, model_file_context, file_ids)
            usage_meta = self._usage_meta(model_response)
            message_row = ConversationService.add_message(
                conversation.id,
                "assistant",
                model_response.content if model_response.status == "completed" else model_response.error_message,
                "assistant" if model_response.status == "completed" else "error",
                model_id=model.id,
                status=model_response.status,
                parent_message_id=user_message.id,
                reasoning_summary=model_response.reasoning_summary,
                meta={
                    "duration_ms": model_response.duration_ms,
                    "thinking": thinking,
                    "request_id": model_response.request_id,
                    "error_code": model_response.error_code,
                    "usage": usage_meta,
                    "adapter": (model_response.metadata or {}).get("adapter", "legacy"),
                    "runtime": model_response.metadata or {},
                    "task_mode": task_mode,
                    "task_label": task_policy["label"],
                    "discussion_mode": discussion_mode,
                    **mode_tuning_meta,
                    "speech_depth": speech_depth,
                    "discussion_round_limit": discussion_round_limit,
                    "turn_index": turn_index,
                    "turn_count": len(target_ids),
                    **file_evidence_meta,
                    **web_evidence_meta,
                },
            )
            if model_response.content:
                open_transcript.append({"model": model.display_name, "content": model_response.content})
            ConversationMemoryService.absorb_message(message_row)
            LogService.log_tool(
                "model_call",
                {"model_id": model.id, "provider": model.provider, "thinking": thinking["effective_thinking_mode"]},
                model_response.content[:240] if model_response.content else model_response.error_message,
                "success" if model_response.status == "completed" else "error",
                conversation.id,
                message_row.id,
                model_response.error_code,
                model_response.error_message,
                model_response.duration_ms,
            )
            responses.append(message_row.public_dict())

        if current_app.config["ENABLE_AUTO_COMMENT"]:
            responses.extend(self._auto_comment(payload, conversation.id, user_message.id, target_ids, responses))

        return {
            "conversation_id": conversation.id,
            "user_message": user_message.public_dict(),
            "model_responses": responses,
            "parse": parse_result.__dict__,
        }

    def stream(self, payload):
        try:
            requested_model = ModelService.get_available_model(payload.get("model_id"))
            default_model = requested_model or ModelService.default_model()
            conversation = ConversationService.ensure_conversation(
                payload.get("conversation_id"),
                default_model_id=(default_model.id if default_model else None),
            )
            raw_text = payload.get("raw_text", "").strip()
            task_mode = self._normalize_task_mode(payload.get("task_mode"))
            discussion_mode = self._normalize_discussion_mode(payload.get("discussion_mode"), task_mode)
            chat_response_style = self._normalize_chat_response_style(payload.get("chat_response_style"))
            convergence_depth = self._normalize_convergence_depth(payload.get("convergence_depth"))
            speech_depth = payload.get("speech_depth") or "deep"
            discussion_round_limit = payload.get("discussion_round_limit") or 12
            mode_tuning_meta = self._mode_tuning_meta(task_mode, chat_response_style, convergence_depth)
            task_policy = TASK_MODE_POLICIES[task_mode]
            thinking_task_type = payload.get("task_type") or task_policy["thinking_task_type"]
            model_dicts = ModelService.list_models()
            parse_result = self.parser.parse(raw_text, model_dicts, default_model.id if default_model else conversation.default_model_id)
            self._apply_explicit_targets(parse_result, payload.get("target_model_ids") or [], model_dicts)
            template = TemplateService.get_template(payload.get("template_id"))
            prompt_text = self._task_prompt(self._merge_template(parse_result.clean_text or raw_text, template), task_mode, chat_response_style, convergence_depth)
            file_ids = payload.get("file_ids") or []
            FileService.attach_files_to_conversation(file_ids, conversation.id)
            file_bundle = FileService.context_bundle_for_files(file_ids, prompt_text)
            file_context = file_bundle.get("context", "")
            file_evidence_meta = self._file_evidence_meta(file_bundle)
            web_search_bundle = WebSearchService.context_bundle_for_prompt(parse_result.clean_text or raw_text)
            web_evidence_meta = self._web_search_meta(web_search_bundle)
            web_search_context = web_search_bundle.get("context", "")
            attachment_meta = self._file_attachment_meta(file_ids)

            user_message = ConversationService.add_message(
                conversation.id,
                "user",
                raw_text,
                "user",
                meta={
                    "clean_text": parse_result.clean_text,
                    "template_id": payload.get("template_id"),
                    "file_ids": file_ids,
                    "attachments": attachment_meta,
                    "task_mode": task_mode,
                    "discussion_mode": discussion_mode,
                    **mode_tuning_meta,
                    "speech_depth": speech_depth,
                    "discussion_round_limit": discussion_round_limit,
                    **file_evidence_meta,
                    **web_evidence_meta,
                },
            )
            ConversationMemoryService.absorb_message(user_message)
            ConversationMemoryService.maybe_compress(conversation.id, self._make_summarizer(default_model))

            yield self._stream_event("conversation", {"conversation_id": conversation.id})
            yield self._stream_event("user_message", user_message.public_dict())

            responses = []
            if parse_result.unknown_mentions or parse_result.disabled_mentions:
                mention_errors = self._mention_errors(conversation.id, user_message.id, parse_result)
                responses.extend(mention_errors)
                for message in mention_errors:
                    yield self._stream_event("assistant_completed", {"message": message})

            scheduler = ModelScheduler(current_app.config["API_KEY_ENCRYPTION_SECRET"])
            target_ids = self._resolve_target_ids(parse_result, model_dicts, default_model.id if default_model else None, discussion_mode)
            loop_target_ids = target_ids
            if discussion_mode == "open_chat" and len(target_ids) > 1:
                for event in self._stream_open_discussion(
                    payload,
                    scheduler,
                    responses,
                    conversation.id,
                    user_message.id,
                    prompt_text,
                    task_mode,
                    task_policy,
                    thinking_task_type,
                    file_context,
                    file_evidence_meta,
                    web_search_context,
                    web_evidence_meta,
                    file_ids,
                    target_ids,
                    default_model,
                    speech_depth,
                    discussion_round_limit,
                ):
                    yield event
                loop_target_ids = []
            open_transcript = []
            turn_count = len(loop_target_ids)
            for index, model_id in enumerate(loop_target_ids, start=1):
                model = ModelConfig.query.get(model_id)
                temp_message_id = f"stream_{model_id or 'unknown'}_{index}"
                model_name = model.display_name if model else ""
                yield self._stream_event(
                    "assistant_started",
                    {
                        "temp_message_id": temp_message_id,
                        "model_id": model_id,
                        "model_name": model_name,
                        "task_mode": task_mode,
                        "task_label": task_policy["label"],
                        "discussion_mode": discussion_mode,
                        **mode_tuning_meta,
                        "speech_depth": speech_depth,
                        "discussion_round_limit": discussion_round_limit,
                        "turn_index": index,
                        "turn_count": turn_count,
                    },
                )

                ok, code, message = self.guard.validate_model_call(model)
                if not ok:
                    error_response = self._error_message(conversation.id, user_message.id, model, code, message)
                    responses.append(error_response)
                    yield self._stream_event("assistant_completed", {"temp_message_id": temp_message_id, "message": error_response})
                    continue

                thinking = self.thinking_policy.resolve(
                    model,
                    payload.get("thinking_override", model.thinking_mode),
                    thinking_task_type,
                )
                yield self._stream_event(
                    "assistant_metadata",
                    {
                        "temp_message_id": temp_message_id,
                        "thinking": thinking,
                        "task_mode": task_mode,
                        "task_label": task_policy["label"],
                        "discussion_mode": discussion_mode,
                        **mode_tuning_meta,
                        "speech_depth": speech_depth,
                        "discussion_round_limit": discussion_round_limit,
                        "turn_index": index,
                        "turn_count": turn_count,
                        **file_evidence_meta,
                        **web_evidence_meta,
                    },
                )

                turn_prompt = self._discussion_prompt(prompt_text, discussion_mode, task_mode, model, open_transcript, index, turn_count)
                image_response = self._try_image_generation(
                    conversation.id,
                    user_message.id,
                    model,
                    turn_prompt,
                    thinking,
                    file_ids,
                    {
                        "task_mode": task_mode,
                        "task_label": task_policy["label"],
                        "discussion_mode": discussion_mode,
                        **mode_tuning_meta,
                        "speech_depth": speech_depth,
                        "discussion_round_limit": discussion_round_limit,
                        "turn_index": index,
                        "turn_count": turn_count,
                        **file_evidence_meta,
                        **web_evidence_meta,
                    },
                    image_model=payload.get("image_model", ""),
                    size=payload.get("size"),
                    max_images=payload.get("max_images"),
                    output_format=payload.get("output_format", "png"),
                    response_format=payload.get("response_format", "b64_json"),
                    watermark=bool(payload.get("watermark", False)),
                    web_search=bool(payload.get("web_search", False)),
                    sequential_image_generation=payload.get("sequential_image_generation"),
                )
                if image_response:
                    responses.append(image_response)
                    if image_response.get("content"):
                        open_transcript.append({"model": model.display_name, "content": image_response["content"]})
                    yield self._stream_event("assistant_completed", {"temp_message_id": temp_message_id, "message": image_response})
                    continue
                history = self._compose_messages(conversation.id, turn_prompt, model, payload, mode="direct", exclude_message_id=user_message.id)
                result_payload = None
                model_file_context = self._model_file_context(file_context, web_search_context, model)
                for event in scheduler.stream_model_events(conversation.id, user_message.id, model, history, thinking, model_file_context, file_ids):
                    event_name = (event or {}).get("event", "message")
                    data = (event or {}).get("data") or {}
                    if event_name == "lifecycle":
                        yield self._stream_event("lifecycle", {"temp_message_id": temp_message_id, "event": data})
                    elif event_name == "delta":
                        yield self._stream_event("delta", {"temp_message_id": temp_message_id, **data})
                    elif event_name == "result":
                        result_payload = data
                    elif event_name != "done":
                        yield self._stream_event("runtime_event", {"temp_message_id": temp_message_id, "event": event_name, "data": data})

                model_response = self._model_response_from_payload(result_payload, model)
                message_row = self._persist_model_response(
                    conversation.id,
                    user_message.id,
                    model,
                    model_response,
                    thinking,
                    {
                        "task_mode": task_mode,
                        "task_label": task_policy["label"],
                        "discussion_mode": discussion_mode,
                        **mode_tuning_meta,
                        "speech_depth": speech_depth,
                        "discussion_round_limit": discussion_round_limit,
                        "turn_index": index,
                        "turn_count": turn_count,
                        **file_evidence_meta,
                        **web_evidence_meta,
                    },
                )
                response_dict = message_row.public_dict()
                responses.append(response_dict)
                if model_response.content:
                    open_transcript.append({"model": model.display_name, "content": model_response.content})
                yield self._stream_event("assistant_completed", {"temp_message_id": temp_message_id, "message": response_dict})

            if current_app.config["ENABLE_AUTO_COMMENT"]:
                comments = self._auto_comment(payload, conversation.id, user_message.id, target_ids, responses)
                responses.extend(comments)
                for message in comments:
                    yield self._stream_event("assistant_completed", {"message": message})

            yield self._stream_event(
                "done",
                {
                    "conversation_id": conversation.id,
                    "parse": parse_result.__dict__,
                    "response_count": len(responses),
                },
            )
        except Exception as error:
            current_app.logger.exception("Streaming chat failed: %s", error)
            yield self._stream_event("error", {"message": str(error)})
            yield self._stream_event("done", {"error": True})

    def _run_open_discussion(
        self,
        payload,
        scheduler,
        conversation_id,
        user_message_id,
        prompt_text,
        task_mode,
        task_policy,
        thinking_task_type,
        file_context,
        file_evidence_meta,
        web_search_context,
        web_evidence_meta,
        file_ids,
        target_ids,
        default_model,
        speech_depth,
        discussion_round_limit,
    ):
        responses = []
        active_models, model_errors = self._discussion_models_with_errors(conversation_id, user_message_id, target_ids)
        responses.extend(model_errors)
        if not active_models:
            return responses

        controller = OpenDiscussionController(prompt_text, speech_depth, discussion_round_limit)
        single_model_fallback = len(active_models) == 1
        judge_model = self._discussion_judge_model(active_models, default_model)
        latest_judge = None

        while active_models:
            stop, _reason = controller.should_stop(latest_judge)
            if stop:
                break

            model, action = controller.select_next_speaker(active_models)
            if not model:
                break
            turn_index = len(controller.state.turns) + 1
            thinking = self.thinking_policy.resolve(
                model,
                payload.get("thinking_override", model.thinking_mode),
                thinking_task_type,
            )
            base_meta = {
                "task_mode": task_mode,
                "task_label": task_policy["label"],
                "discussion_mode": "open_chat",
                "speech_depth": controller.profile.depth,
                "speech_depth_label": controller.profile.label,
                "discussion_round_limit": controller.round_limit,
                "discussion_action": action,
                "turn_index": turn_index,
                "turn_count": controller.round_limit,
                **file_evidence_meta,
                **web_evidence_meta,
            }
            turn_prompt = controller.build_turn_prompt(model, action)
            image_response = self._try_image_generation(
                conversation_id,
                user_message_id,
                model,
                turn_prompt,
                thinking,
                file_ids,
                base_meta,
                image_model=payload.get("image_model", ""),
                size=payload.get("size"),
                max_images=payload.get("max_images"),
                output_format=payload.get("output_format", "png"),
                response_format=payload.get("response_format", "b64_json"),
                watermark=bool(payload.get("watermark", False)),
                web_search=bool(payload.get("web_search", False)),
                sequential_image_generation=payload.get("sequential_image_generation"),
            )
            if image_response:
                responses.append(image_response)
                controller.update_after_turn(model, image_response.get("content", ""), action)
                if single_model_fallback:
                    break
                latest_judge = self._maybe_run_discussion_judge(
                    payload,
                    scheduler,
                    conversation_id,
                    user_message_id,
                    controller,
                    judge_model,
                )
                continue

            history = self._compose_messages(conversation_id, turn_prompt, model, payload, mode="open", exclude_message_id=user_message_id)
            model_file_context = self._model_file_context(file_context, web_search_context, model)
            model_response = scheduler.run_model(conversation_id, user_message_id, model, history, thinking, model_file_context, file_ids)
            if model_response.status == "completed":
                controller.update_after_turn(model, model_response.content, action)
            else:
                active_models = [candidate for candidate in active_models if candidate.id != model.id]

            message_row = self._persist_model_response(
                conversation_id,
                user_message_id,
                model,
                model_response,
                thinking,
                {
                    **base_meta,
                    "discussion_state": controller.state.public_dict(),
                },
            )
            responses.append(message_row.public_dict())

            if single_model_fallback:
                break
            if model_response.status != "completed" and not active_models:
                break

            latest_judge = self._maybe_run_discussion_judge(
                payload,
                scheduler,
                conversation_id,
                user_message_id,
                controller,
                judge_model,
            )

        return responses

    def _stream_open_discussion(
        self,
        payload,
        scheduler,
        responses,
        conversation_id,
        user_message_id,
        prompt_text,
        task_mode,
        task_policy,
        thinking_task_type,
        file_context,
        file_evidence_meta,
        web_search_context,
        web_evidence_meta,
        file_ids,
        target_ids,
        default_model,
        speech_depth,
        discussion_round_limit,
    ):
        active_models, model_errors = self._discussion_models_with_errors(conversation_id, user_message_id, target_ids)
        responses.extend(model_errors)
        for message in model_errors:
            yield self._stream_event("assistant_completed", {"message": message})
        if not active_models:
            return

        controller = OpenDiscussionController(prompt_text, speech_depth, discussion_round_limit)
        single_model_fallback = len(active_models) == 1
        judge_model = self._discussion_judge_model(active_models, default_model)
        latest_judge = None

        while active_models:
            stop, reason = controller.should_stop(latest_judge)
            if stop:
                yield self._stream_event(
                    "runtime_event",
                    {
                        "event": "discussion_stopped",
                        "data": {"reason": reason, "discussion_state": controller.state.public_dict()},
                    },
                )
                break

            model, action = controller.select_next_speaker(active_models)
            if not model:
                break
            turn_index = len(controller.state.turns) + 1
            temp_message_id = f"open_discussion_{model.id}_{turn_index}"
            thinking = self.thinking_policy.resolve(
                model,
                payload.get("thinking_override", model.thinking_mode),
                thinking_task_type,
            )
            base_meta = {
                "task_mode": task_mode,
                "task_label": task_policy["label"],
                "discussion_mode": "open_chat",
                "speech_depth": controller.profile.depth,
                "speech_depth_label": controller.profile.label,
                "discussion_round_limit": controller.round_limit,
                "discussion_action": action,
                "turn_index": turn_index,
                "turn_count": controller.round_limit,
                **file_evidence_meta,
                **web_evidence_meta,
            }
            yield self._stream_event(
                "assistant_started",
                {
                    "temp_message_id": temp_message_id,
                    "model_id": model.id,
                    "model_name": model.display_name,
                    **base_meta,
                },
            )
            yield self._stream_event(
                "assistant_metadata",
                {
                    "temp_message_id": temp_message_id,
                    "thinking": thinking,
                    **base_meta,
                    "discussion_state": controller.state.public_dict(),
                },
            )

            turn_prompt = controller.build_turn_prompt(model, action)
            image_response = self._try_image_generation(
                conversation_id,
                user_message_id,
                model,
                turn_prompt,
                thinking,
                file_ids,
                base_meta,
                image_model=payload.get("image_model", ""),
                size=payload.get("size"),
                max_images=payload.get("max_images"),
                output_format=payload.get("output_format", "png"),
                response_format=payload.get("response_format", "b64_json"),
                watermark=bool(payload.get("watermark", False)),
                web_search=bool(payload.get("web_search", False)),
                sequential_image_generation=payload.get("sequential_image_generation"),
            )
            if image_response:
                responses.append(image_response)
                controller.update_after_turn(model, image_response.get("content", ""), action)
                yield self._stream_event("assistant_completed", {"temp_message_id": temp_message_id, "message": image_response})
                if single_model_fallback:
                    break
                latest_judge = self._maybe_run_discussion_judge(
                    payload,
                    scheduler,
                    conversation_id,
                    user_message_id,
                    controller,
                    judge_model,
                )
                if latest_judge:
                    yield self._stream_event(
                        "runtime_event",
                        {"temp_message_id": temp_message_id, "event": "discussion_judge", "data": latest_judge},
                    )
                continue

            history = self._compose_messages(conversation_id, turn_prompt, model, payload, mode="open", exclude_message_id=user_message_id)
            result_payload = None
            model_file_context = self._model_file_context(file_context, web_search_context, model)
            for event in scheduler.stream_model_events(conversation_id, user_message_id, model, history, thinking, model_file_context, file_ids):
                event_name = (event or {}).get("event", "message")
                data = (event or {}).get("data") or {}
                if event_name == "lifecycle":
                    yield self._stream_event("lifecycle", {"temp_message_id": temp_message_id, "event": data})
                elif event_name == "delta":
                    yield self._stream_event("delta", {"temp_message_id": temp_message_id, **data})
                elif event_name == "result":
                    result_payload = data
                elif event_name != "done":
                    yield self._stream_event("runtime_event", {"temp_message_id": temp_message_id, "event": event_name, "data": data})

            model_response = self._model_response_from_payload(result_payload, model)
            if model_response.status == "completed":
                controller.update_after_turn(model, model_response.content, action)
            else:
                active_models = [candidate for candidate in active_models if candidate.id != model.id]

            message_row = self._persist_model_response(
                conversation_id,
                user_message_id,
                model,
                model_response,
                thinking,
                {
                    **base_meta,
                    "discussion_state": controller.state.public_dict(),
                },
            )
            response_dict = message_row.public_dict()
            responses.append(response_dict)
            yield self._stream_event("assistant_completed", {"temp_message_id": temp_message_id, "message": response_dict})

            if single_model_fallback:
                break
            latest_judge = self._maybe_run_discussion_judge(
                payload,
                scheduler,
                conversation_id,
                user_message_id,
                controller,
                judge_model,
            )
            if latest_judge:
                stop, reason = controller.should_stop(latest_judge)
                yield self._stream_event(
                    "runtime_event",
                    {
                        "temp_message_id": temp_message_id,
                        "event": "discussion_judge",
                        "data": {"decision": latest_judge, "stop": stop, "reason": reason},
                    },
                )

    def _discussion_models_with_errors(self, conversation_id, user_message_id, target_ids):
        models = []
        errors = []
        for model_id in target_ids:
            model = ModelConfig.query.get(model_id)
            ok, code, message = self.guard.validate_model_call(model)
            if ok:
                models.append(model)
            else:
                errors.append(self._error_message(conversation_id, user_message_id, model, code, message))
        return models, errors

    def _discussion_judge_model(self, active_models, default_model):
        candidates = list(active_models)
        if default_model and all(model.id != default_model.id for model in candidates):
            ok, _code, _message = self.guard.validate_model_call(default_model)
            if ok:
                candidates.append(default_model)
        return choose_judge_model(candidates, default_model.id if default_model else None)

    def _maybe_run_discussion_judge(self, payload, scheduler, conversation_id, user_message_id, controller, judge_model):
        if not judge_model or not controller.should_run_judge():
            return None
        thinking = self.thinking_policy.resolve(
            judge_model,
            payload.get("thinking_override", judge_model.thinking_mode),
            "review",
        )
        history = self._compose_messages(conversation_id, controller.build_judge_prompt(), judge_model, payload, mode="open")
        model_response = scheduler.run_model(conversation_id, user_message_id, judge_model, history, thinking, "", [])
        status = "success" if model_response.status == "completed" else "error"
        LogService.log_tool(
            "discussion_judge",
            {"model_id": judge_model.id, "provider": judge_model.provider, "thinking": thinking["effective_thinking_mode"]},
            model_response.content[:240] if model_response.content else model_response.error_message,
            status,
            conversation_id,
            user_message_id,
            model_response.error_code,
            model_response.error_message,
            model_response.duration_ms,
        )
        if model_response.status != "completed" or not model_response.content:
            return None
        return controller.record_judge_decision(model_response.content)

    def _try_image_generation(
        self,
        conversation_id,
        user_message_id,
        model,
        prompt_text,
        thinking,
        file_ids,
        extra_meta=None,
        image_model="",
        size=None,
        max_images=None,
        output_format="png",
        response_format="b64_json",
        watermark=False,
        web_search=False,
        sequential_image_generation=None,
    ):
        task_mode = (extra_meta or {}).get("task_mode")
        discussion_mode = (extra_meta or {}).get("discussion_mode")
        if not model or not self._is_image_generation_task(task_mode, prompt_text, discussion_mode):
            return None
        capability = ModelCapabilityService.capability_for_model(model)
        if not capability["outputs"].get("image_generation"):
            return None
        try:
            result = ImageGenerationService.generate(
                model.id,
                prompt_text,
                image_model=image_model,
                size=size or ("2048x2048" if capability["provider_family"] == "doubao" else "1024x1024"),
                file_ids=file_ids,
                max_images=max_images or self._image_generation_count_from_prompt(prompt_text),
                output_format=output_format,
                response_format=response_format,
                watermark=watermark,
                web_search=web_search,
                sequential_image_generation=sequential_image_generation,
            )
        except ImageGenerationError as error:
            response = ModelResponse(
                request_id="",
                model_id=model.id,
                status="error",
                error_code=error.code,
                error_message=error.message,
            )
            return self._persist_model_response(conversation_id, user_message_id, model, response, thinking, extra_meta).public_dict()

        content = self._image_generation_content(result)
        response = ModelResponse(
            request_id="",
            model_id=model.id,
            status="completed",
            content=content,
            duration_ms=result.get("duration_ms", 0),
            metadata={
                "adapter": "image_generation",
                "image_generation": {
                    "provider_family": result.get("provider_family"),
                    "image_model": result.get("image_model"),
                    "size": result.get("size"),
                    "response_format": result.get("response_format"),
                    "output_format": result.get("output_format"),
                    "reference_image_count": result.get("reference_image_count"),
                    "sequential_image_generation": result.get("sequential_image_generation"),
                    "web_search": result.get("web_search"),
                    "watermark": result.get("watermark"),
                },
                "output_artifacts": result.get("outputs", []),
            },
        )
        row = self._persist_model_response(conversation_id, user_message_id, model, response, thinking, extra_meta)
        LogService.log_tool(
            "image_generation",
            {"model_id": model.id, "image_model": result.get("image_model"), "size": result.get("size"), "file_ids": file_ids or []},
            f"generated {len(result.get('outputs', []))} image file(s)",
            "success",
            conversation_id,
            row.id,
            duration_ms=result.get("duration_ms", 0),
        )
        return row.public_dict()

    @staticmethod
    def _is_image_generation_intent(text: str):
        normalized = (text or "").lower()
        # Require a STRONG generation verb next to an image noun. The bare
        # single-char verbs 生/做/出 were dropped because they false-fire on
        # ordinary requests like "做一个流程图说明" / "出一版方案".
        image_noun = r"(图片|图像|照片|海报|插画|壁纸|头像|配图|示意图|图标|logo)"
        verb = r"(生成|画一|画个|画张|画一张|绘制|绘一|制作|创建|做一张|做一幅|做一个|来一张|来一幅)"
        patterns = [
            rf"{verb}.{{0,12}}{image_noun}",
            rf"{image_noun}.{{0,12}}{verb}",
            r"(generate|create|draw|make|render)\s+\w*\s*(an?\s+)?(image|picture|photo|poster|illustration|logo)",
        ]
        return any(re.search(pattern, normalized) for pattern in patterns)

    @staticmethod
    def _is_image_generation_task(task_mode: str | None, text: str, discussion_mode: str | None = None):
        normalized_task_mode = (task_mode or "").strip().lower()
        normalized_discussion_mode = (discussion_mode or "").strip().lower()
        if normalized_task_mode == "image":
            return True
        if normalized_task_mode and normalized_task_mode != "chat":
            return False
        if normalized_discussion_mode and normalized_discussion_mode != "direct":
            return False
        return ChatOrchestrator._is_image_generation_intent(text)

    @staticmethod
    def _image_generation_count_from_prompt(text: str):
        normalized = text or ""
        number_match = re.search(r"(\d{1,2})\s*(张|幅|个|images?|pictures?)", normalized, flags=re.IGNORECASE)
        if number_match:
            return min(max(int(number_match.group(1)), 1), 15)
        if re.search(r"(一组|组图|多张|系列|set of images|multiple images)", normalized, flags=re.IGNORECASE):
            return 4
        return 1

    @staticmethod
    def _image_generation_content(result):
        outputs = result.get("outputs") or []
        if not outputs:
            return "图像生成已完成，但没有收到可下载文件。"
        lines = [
            f"已调用 {result.get('image_model')} 生成图片，并保存到本地结果：",
            "",
        ]
        for output in outputs:
            url = f"/api/v1/tools/outputs/download?path={output['relative_path']}"
            lines.append(f"![{output['file_name']}]({url})")
            lines.append(f"[下载 {output['file_name']}]({url})")
            lines.append("")
        return "\n".join(lines).strip()

    def _compose_messages(self, conversation_id, turn_prompt, model, payload, *, mode="direct", exclude_message_id=None):
        """Build the model message list, sized to the model's context window.

        mode="direct": personalization + distilled memory (no flattened recent
        snippets) as a system message, then a budgeted window of REAL prior turns
        as native user/assistant messages, then the current prompt.

        mode="open"/"judge": personalization-only system + the current prompt. The
        open-discussion blackboard (and judge state) are already embedded in
        turn_prompt, so we do NOT also inject ConversationMemory (avoids the old
        double-memory: blackboard + shared summary of the same turns).
        """
        config = current_app.config
        max_context = getattr(model, "max_context", 32768) if model else 32768
        max_output = getattr(model, "default_max_output", 4096) if model else 4096
        budget = input_budget(max_context, max_output)
        prompt_tokens = estimate_tokens(turn_prompt)

        # Tier 1 — distilled long-term memory (rolling summary + fact/decision/
        # question cards). Recency is carried separately (working window / blackboard).
        summary_block = ConversationMemoryService.summary_block(conversation_id, exclude_message_id)

        # Tier 2 — long-term retrieval: relevant OLDER turns/file-chunks for this query.
        retrieval_block = ""
        if mode in ("direct", "open") and config.get("ENABLE_RETRIEVAL_MEMORY", True):
            try:
                snippets = RetrievalService.retrieve(
                    conversation_id,
                    turn_prompt,
                    exclude_message_ids=[exclude_message_id] if exclude_message_id else [],
                    token_budget=int(budget * 0.20),
                    top_k=int(config.get("RETRIEVAL_TOP_K", 6)),
                    candidate_limit=int(config.get("RETRIEVAL_CANDIDATE_LIMIT", 60)),
                )
                retrieval_block = RetrievalService.render(snippets)
            except Exception:
                retrieval_block = ""

        personalization = self._personalization_context(payload)
        # Pack the system sections into ~55% of the input budget, by priority.
        packed = pack_sections(
            int(budget * 0.55),
            [
                {"text": personalization, "cap_ratio": 0.15},
                {"text": summary_block, "cap_ratio": 0.30},
                {"text": retrieval_block, "cap_ratio": 0.20},
            ],
        )
        system_text = "\n\n".join(part for part in packed if part).strip()

        messages = []
        if system_text:
            messages.append({"role": "system", "content": system_text})

        # Tier 3 — verbatim working window of REAL recent turns as native messages.
        # Only for direct mode; in open/judge the blackboard already carries recency.
        if mode == "direct":
            remaining = budget - estimate_tokens(system_text) - prompt_tokens
            if remaining > 200:
                messages.extend(self._recent_real_turns(conversation_id, remaining, exclude_message_id))

        messages.append({"role": "user", "content": turn_prompt})
        return messages

    def _make_summarizer(self, model):
        """Build a summarizer callable backed by the given model (the conversation
        default). Uses the legacy provider adapter directly — a plain compression
        call needs no agent loop/tools, so this stays cheap and side-effect free."""
        if not model:
            return None
        try:
            ok, _code, _message = self.guard.validate_model_call(model)
        except Exception:
            ok = False
        if not ok:
            return None
        secret = current_app.config["API_KEY_ENCRYPTION_SECRET"]
        adapter = BaseModelAdapter(secret)
        max_summary_tokens = int(current_app.config.get("MEMORY_SUMMARY_MAX_TOKENS", 1200))

        def summarize(previous_summary, transcript):
            instruction = (
                "你是会话记忆压缩器。把【已有摘要】和【新增对话】整合成一份简洁、忠实、可审计的中文阶段摘要，"
                "覆盖：研究目标与背景、关键事实与证据、已形成的结论/决策、仍未解决的问题、重要分歧与下一步。"
                "保留可回溯的消息编号[msg_xxx]；不要编造，不要复述寒暄；只输出摘要正文。"
            )
            user_prompt = f"【已有摘要】\n{previous_summary or '（暂无）'}\n\n【新增对话】\n{transcript}\n\n请输出更新后的阶段摘要："
            request = ModelRequest(
                request_id="",
                conversation_id="",
                message_id="",
                model_id=model.id,
                provider=model.provider,
                model_name=model.model_name,
                messages=[{"role": "system", "content": instruction}, {"role": "user", "content": user_prompt}],
                temperature=0.2,
                max_output_tokens=max(512, max_summary_tokens),
                thinking_mode="off",
                timeout_seconds=min(getattr(model, "timeout_seconds", 60) or 60, 60),
            )
            response = adapter.chat(request, model)
            return response.content if response.status == "completed" else ""

        return summarize

    @staticmethod
    def _recent_real_turns(conversation_id, token_budget, exclude_message_id=None):
        rows = (
            Message.query.filter(
                Message.conversation_id == conversation_id,
                Message.status == "completed",
                Message.message_type.in_(["user", "assistant", "model_comment"]),
            )
            .order_by(Message.created_at.desc())
            .limit(24)
            .all()
        )
        per_turn_cap = max(200, token_budget // 4)
        selected = []
        used = 0
        for row in rows:  # newest first
            if exclude_message_id and row.id == exclude_message_id:
                continue
            content = (row.content or "").strip()
            if not content:
                continue
            role = "user" if row.role == "user" else "assistant"
            name = row.model.display_name if row.model else None
            text = f"【{name}】{content}" if role == "assistant" and name else content
            text = fit_text(text, per_turn_cap)
            tokens = estimate_tokens(text)
            if selected and used + tokens > token_budget:
                break
            selected.append({"role": role, "content": text})
            used += tokens
            if used >= token_budget:
                break
        selected.reverse()
        return selected

    @staticmethod
    def _personalization_context(payload):
        raw = (payload or {}).get("personalization_context") or ""
        if not isinstance(raw, str):
            return ""
        normalized = raw.strip()
        if not normalized:
            return ""
        return normalized[:2400]

    @staticmethod
    def _file_evidence_meta(file_bundle):
        return {
            "file_quality": file_bundle.get("quality", []) if file_bundle else [],
            "evidence_citations": file_bundle.get("citations", []) if file_bundle else [],
        }

    @staticmethod
    def _web_search_meta(web_search_bundle):
        metadata = (web_search_bundle or {}).get("metadata") or {}
        if not metadata:
            return {}
        return {"web_search": metadata}

    @staticmethod
    def _model_file_context(file_context, web_search_context, model):
        contexts = []
        if file_context:
            contexts.append(file_context)
        if web_search_context and ChatOrchestrator._should_inject_external_web_context(model):
            contexts.append(web_search_context)
        merged = "\n\n".join(contexts)
        if not merged:
            return ""
        # File context is already capped upstream (MAX_FILE_CONTEXT_CHARS). Only
        # apply a (generous) budget-based safety trim for genuinely small-window
        # models so the evidence can't crowd out the question; large-window models
        # are never trimmed here.
        max_context = getattr(model, "max_context", 32768) if model else 32768
        max_output = getattr(model, "default_max_output", 4096) if model else 4096
        return fit_text(merged, int(input_budget(max_context, max_output) * 0.6))

    @staticmethod
    def _should_inject_external_web_context(model):
        if not model:
            return False
        try:
            capability = ModelCapabilityService.capability_for_model(model)
            return not bool(capability.get("outputs", {}).get("web_search"))
        except Exception:
            # On lookup failure, do NOT inject external search context: avoids
            # force-feeding duplicate/contradictory search instructions to a model
            # that may already search natively.
            return False

    @staticmethod
    def _file_attachment_meta(file_ids):
        if not file_ids:
            return []
        from app.models.db_models import FileRecord

        ordered_ids = list(dict.fromkeys(file_ids))
        rows = FileRecord.query.filter(FileRecord.id.in_(ordered_ids)).all()
        rows_by_id = {row.id: row for row in rows}
        attachments = []
        for file_id in ordered_ids:
            row = rows_by_id.get(file_id)
            if not row:
                continue
            attachments.append(
                {
                    "file_id": row.id,
                    "file_name": row.file_name,
                    "file_type": row.file_type,
                    "file_size": row.file_size,
                    "parsed_status": row.parsed_status,
                }
            )
        return attachments

    def _merge_template(self, text, template):
        if not template:
            return text
        return f"{template.prompt}\n\n输出格式：{template.output_format}\n\n用户输入：\n{text}"

    @staticmethod
    def _normalize_task_mode(task_mode):
        value = (task_mode or "chat").strip().lower()
        value = TASK_MODE_ALIASES.get(value, value)
        return value if value in TASK_MODE_POLICIES else "chat"

    @staticmethod
    def _normalize_discussion_mode(discussion_mode, task_mode):
        requested = (discussion_mode or "").strip().lower()
        requested = requested if requested in VALID_DISCUSSION_MODES else ""
        default_mode = TASK_MODE_POLICIES.get(task_mode, TASK_MODE_POLICIES["chat"])["default_discussion_mode"]
        if not requested:
            return default_mode
        # NOTE: research/synthesis/report tasks intentionally coerce a single
        # "direct" pick into their multi-agent default (this is the product's
        # interactive-discussion design, pinned by test_task_modes). Users who
        # want a single straight answer should use task_mode="chat".
        if requested == "direct" and default_mode != "direct":
            return default_mode
        return requested

    @staticmethod
    def _normalize_chat_response_style(value):
        key = str(value or "standard").strip().lower()
        return key if key in CHAT_RESPONSE_STYLE_POLICIES else "standard"

    @staticmethod
    def _normalize_convergence_depth(value):
        key = str(value or "refine").strip().lower()
        return key if key in CONVERGENCE_DEPTH_POLICIES else "refine"

    @staticmethod
    def _mode_tuning_meta(task_mode, chat_response_style, convergence_depth):
        if task_mode == "chat":
            policy = CHAT_RESPONSE_STYLE_POLICIES[chat_response_style]
            return {
                "chat_response_style": chat_response_style,
                "chat_response_style_label": policy["label"],
            }
        if task_mode == "synthesis":
            policy = CONVERGENCE_DEPTH_POLICIES[convergence_depth]
            return {
                "convergence_depth": convergence_depth,
                "convergence_depth_label": policy["label"],
            }
        return {}

    @staticmethod
    def _task_prompt(prompt_text, task_mode, chat_response_style="standard", convergence_depth="refine"):
        policy = TASK_MODE_POLICIES.get(task_mode, TASK_MODE_POLICIES["chat"])
        instructions = []
        base_instruction = policy.get("instruction") or ""
        if base_instruction:
            instructions.append(base_instruction)
        if task_mode == "chat":
            instructions.append(CHAT_RESPONSE_STYLE_POLICIES[chat_response_style]["instruction"])
        elif task_mode == "synthesis":
            instructions.append(CONVERGENCE_DEPTH_POLICIES[convergence_depth]["instruction"])
        instruction = "\n".join(instructions)
        if not instruction:
            return prompt_text
        return f"{instruction}\n\n用户原始任务：\n{prompt_text}"

    def _resolve_target_ids(self, parse_result, model_dicts, default_model_id, discussion_mode):
        if discussion_mode == "direct":
            return parse_result.target_model_ids[:4]
        explicit_targets = parse_result.is_all_models or bool(parse_result.mentioned_aliases)
        if explicit_targets and parse_result.target_model_ids:
            return parse_result.target_model_ids[:4]
        enabled_ids = [model["model_id"] for model in model_dicts if model.get("enabled") and model.get("has_api_key")]
        if enabled_ids:
            return enabled_ids[:4]
        return parse_result.target_model_ids[:4] or ([default_model_id] if default_model_id else [])

    def _apply_explicit_targets(self, parse_result, target_model_ids, model_dicts):
        target_model_ids = [str(model_id) for model_id in target_model_ids if str(model_id or "").strip()]
        if not target_model_ids:
            return parse_result

        model_by_id = {model["model_id"]: model for model in model_dicts}
        parse_result.target_model_ids = []
        parse_result.mentioned_aliases = []
        parse_result.unknown_mentions = []
        parse_result.disabled_mentions = []

        if "__all__" in target_model_ids:
            parse_result.is_all_models = True
            parse_result.mentioned_aliases = ["全部模型"]
            parse_result.target_model_ids = [model["model_id"] for model in model_dicts if model.get("enabled") and model.get("has_api_key")]
            return parse_result

        parse_result.is_all_models = False
        for model_id in target_model_ids:
            model = model_by_id.get(model_id)
            if not model:
                parse_result.unknown_mentions.append(model_id)
                continue
            label = model.get("display_name") or model.get("model_name") or model_id
            parse_result.mentioned_aliases.append(label)
            if model.get("enabled") and model.get("has_api_key"):
                if model_id not in parse_result.target_model_ids:
                    parse_result.target_model_ids.append(model_id)
            else:
                parse_result.disabled_mentions.append(label)
        return parse_result

    def _discussion_prompt(self, prompt_text, discussion_mode, task_mode, model, open_transcript, turn_index, turn_count=1):
        if discussion_mode == "direct":
            return prompt_text
        transcript = self._transcript_text(open_transcript)
        task_label = TASK_MODE_POLICIES.get(task_mode, TASK_MODE_POLICIES["chat"])["label"]
        if discussion_mode == "converge":
            mode_instruction = (
                "当前是收敛迭代模式。请基于用户话题、上传文件证据和前面模型发言，更新一个更好的版本。"
                "输出时聚焦：1. 已形成的共识；2. 仍有分歧或缺证据处；3. 你对方案的具体修订。"
            )
        else:
            mode_instruction = (
                "当前是开放聊天模式。请像科研讨论中的一个独立模型参与者一样发言，回应前面模型的关键观点，"
                "提出补充、反例、证据需求或新的研究路径。"
            )
        return (
            f"{mode_instruction}\n"
            "禁止引入虚构人设；你只能控制本次输出内容，不要声称拥有长期个人身份或人格。\n"
            f"任务模式：{task_label}；当前发言模型：{model.display_name if model else '未知模型'}；本轮顺序：第 {turn_index}/{turn_count} 位。\n\n"
            f"用户任务：\n{prompt_text}\n\n"
            f"本轮此前模型发言：\n{transcript or '暂无，当前是本轮第一位发言者。'}\n\n"
            "请给出你的本轮发言。"
        )

    @staticmethod
    def _transcript_text(open_transcript):
        lines = []
        for item in open_transcript[-6:]:
            content = " ".join((item.get("content") or "").split())
            if len(content) > 900:
                content = content[:900] + "..."
            lines.append(f"- {item.get('model')}: {content}")
        return "\n".join(lines)

    def _persist_model_response(self, conversation_id, user_message_id, model, model_response, thinking, extra_meta=None):
        usage_meta = self._usage_meta(model_response)
        message_row = ConversationService.add_message(
            conversation_id,
            "assistant",
            model_response.content if model_response.status == "completed" else model_response.error_message,
            "assistant" if model_response.status == "completed" else "error",
            model_id=model.id,
            status=model_response.status,
            parent_message_id=user_message_id,
            reasoning_summary=model_response.reasoning_summary,
            meta={
                "duration_ms": model_response.duration_ms,
                "thinking": thinking,
                "request_id": model_response.request_id,
                "error_code": model_response.error_code,
                "usage": usage_meta,
                "adapter": (model_response.metadata or {}).get("adapter", "legacy"),
                "runtime": model_response.metadata or {},
                **(extra_meta or {}),
            },
        )
        ConversationMemoryService.absorb_message(message_row)
        LogService.log_tool(
            "model_call",
            {"model_id": model.id, "provider": model.provider, "thinking": thinking["effective_thinking_mode"]},
            model_response.content[:240] if model_response.content else model_response.error_message,
            "success" if model_response.status == "completed" else "error",
            conversation_id,
            message_row.id,
            model_response.error_code,
            model_response.error_message,
            model_response.duration_ms,
        )
        return message_row

    @staticmethod
    def _usage_meta(model_response):
        input_tokens = int(model_response.input_tokens or 0)
        output_tokens = int(model_response.output_tokens or 0)
        if not output_tokens and model_response.content:
            output_tokens = max(1, len(model_response.content) // 4)
        return {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": input_tokens + output_tokens,
            "estimated": input_tokens == 0 or int(model_response.output_tokens or 0) == 0,
            "cost_estimate_usd": float(model_response.cost_estimate or 0.0),
        }

    def _model_response_from_payload(self, payload, model):
        payload = payload or {}
        status = payload.get("status") or "error"
        return ModelResponse(
            request_id=payload.get("request_id") or "",
            model_id=payload.get("model_id") or model.id,
            status=status,
            content=payload.get("content") or "",
            reasoning_summary=payload.get("reasoning_summary") or "",
            raw_response=payload.get("raw_response") or {},
            input_tokens=payload.get("input_tokens") or 0,
            output_tokens=payload.get("output_tokens") or 0,
            duration_ms=payload.get("duration_ms") or 0,
            error_code=payload.get("error_code") or ("" if status == "completed" else "MODEL_STREAM_EMPTY"),
            error_message=payload.get("error_message") or ("" if status == "completed" else "Model returned no stream result."),
            metadata=payload.get("metadata") or {},
        )

    @staticmethod
    def _stream_event(event_name, data):
        return f"event: {event_name}\ndata: {json.dumps(data or {}, ensure_ascii=False, separators=(',', ':'))}\n\n"

    def _mention_errors(self, conversation_id, user_message_id, parse_result):
        messages = []
        if parse_result.unknown_mentions:
            content = "以下模型尚未接入，不能调用：" + "、".join(parse_result.unknown_mentions)
            messages.append(ConversationService.add_message(conversation_id, "system", content, "error", status="error", parent_message_id=user_message_id).public_dict())
        if parse_result.disabled_mentions:
            content = "以下模型已配置但当前未启用：" + "、".join(parse_result.disabled_mentions)
            messages.append(ConversationService.add_message(conversation_id, "system", content, "error", status="error", parent_message_id=user_message_id).public_dict())
        return messages

    def _error_message(self, conversation_id, user_message_id, model, code, message):
        display = model.display_name if model else "未知模型"
        row = ConversationService.add_message(
            conversation_id,
            "assistant",
            f"{display} 无法调用：{message}",
            "error",
            model_id=model.id if model else None,
            status="error",
            parent_message_id=user_message_id,
            meta={"error_code": code},
        )
        return row.public_dict()

    def _auto_comment(self, payload, conversation_id, user_message_id, target_ids, existing_responses):
        mode = payload.get("auto_comment_mode", "silent")
        if mode == "silent" or not existing_responses:
            return []
        latest = next(
            (item for item in reversed(existing_responses) if item.get("content") and item.get("status") == "completed"),
            None,
        )
        if not latest:
            return []
        available = ModelService.available_model_rows(exclude_ids=target_ids)
        limit = 1 if mode == "occasional" else 2
        scheduler = ModelScheduler(current_app.config["API_KEY_ENCRYPTION_SECRET"])
        base_answer = fit_text(latest.get("content", ""), 1200)
        comments = []
        for model in available[:limit]:
            ok, _code, _message = self.guard.validate_model_call(model)
            if not ok:
                continue
            thinking = self.thinking_policy.resolve(
                model, payload.get("thinking_override", model.thinking_mode), "review"
            )
            critique_prompt = (
                "你是独立评审模型。请对下面这条回答做简短补充复核（不超过 200 字），"
                "聚焦：证据来源是否充分、是否有可验证步骤、潜在风险或反例。不要复述原文，只给增量。\n\n"
                f"待复核回答：\n{base_answer}"
            )
            history = self._compose_messages(conversation_id, critique_prompt, model, payload, mode="open")
            model_response = scheduler.run_model(conversation_id, user_message_id, model, history, thinking, "", [])
            if model_response.status != "completed" or not model_response.content:
                continue
            row = ConversationService.add_message(
                conversation_id,
                "assistant",
                model_response.content,
                "model_comment",
                model_id=model.id,
                status="completed",
                parent_message_id=user_message_id,
                reasoning_summary=model_response.reasoning_summary,
                meta={
                    "trigger_reason": "independent_review",
                    "comment_mode": mode,
                    "usage": self._usage_meta(model_response),
                    "adapter": (model_response.metadata or {}).get("adapter", "legacy"),
                },
            )
            db.session.add(
                AutoComment(
                    conversation_id=conversation_id,
                    main_message_id=latest.get("message_id"),
                    comment_message_id=row.id,
                    comment_model_id=model.id,
                    trigger_reason="independent_review",
                )
            )
            db.session.commit()
            ConversationMemoryService.absorb_message(row)
            comments.append(row.public_dict())
        return comments
