from flask import Blueprint, Response, request, stream_with_context

from app.core.chat_orchestrator import ChatOrchestrator
from app.utils.error_utils import api_error, api_success


chat_bp = Blueprint("chat", __name__)


@chat_bp.post("/send")
@chat_bp.post("/multi_send")
def send_message():
    payload = request.get_json(silent=True) or {}
    if not payload.get("raw_text"):
        return api_error("VALIDATION_ERROR", "消息内容不能为空")
    result = ChatOrchestrator().send(payload)
    return api_success(result)


@chat_bp.post("/send_stream")
def send_message_stream():
    payload = request.get_json(silent=True) or {}
    if not payload.get("raw_text"):
        return api_error("VALIDATION_ERROR", "消息内容不能为空")
    return Response(
        stream_with_context(ChatOrchestrator().stream(payload)),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@chat_bp.post("/stop")
def stop_generation():
    return api_success({"stopped": True})


@chat_bp.post("/ask_comment")
def ask_comment():
    return api_success({"comment_message_ids": []}, message="第一版已支持自动短评，指定模型评论将在后续增强")
