from flask import Blueprint, Response, request

from app.services.conversation_service import ConversationService
from app.services.conversation_memory_service import ConversationMemoryService
from app.utils.error_utils import api_error, api_success


conversation_bp = Blueprint("conversations", __name__)


@conversation_bp.get("")
@conversation_bp.get("/list")
def list_conversations():
    return api_success({"conversations": ConversationService.list_conversations()})


@conversation_bp.post("")
@conversation_bp.post("/create")
def create_conversation():
    payload = request.get_json(silent=True) or {}
    conversation = ConversationService.create(payload)
    return api_success({"conversation_id": conversation.id, "conversation": conversation.public_dict()})


@conversation_bp.get("/detail")
def detail():
    conversation_id = request.args.get("conversation_id")
    if not conversation_id:
        return api_error("VALIDATION_ERROR", "conversation_id 不能为空")
    return api_success(ConversationService.detail(conversation_id))


@conversation_bp.post("/delete")
def delete_conversation_post():
    payload = request.get_json(silent=True) or {}
    conversation_id = payload.get("conversation_id")
    if not conversation_id:
        return api_error("VALIDATION_ERROR", "conversation_id 不能为空")
    result = ConversationService.delete(conversation_id)
    if not result:
        return api_error("NOT_FOUND", "会话不存在", status_code=404)
    return api_success(result)


@conversation_bp.delete("/<conversation_id>")
def delete_conversation(conversation_id):
    result = ConversationService.delete(conversation_id)
    if not result:
        return api_error("NOT_FOUND", "会话不存在", status_code=404)
    return api_success(result)


@conversation_bp.get("/memory")
def memory():
    conversation_id = request.args.get("conversation_id")
    if not conversation_id:
        return api_error("VALIDATION_ERROR", "conversation_id 不能为空")
    return api_success({"memory": ConversationMemoryService.detail(conversation_id)})


@conversation_bp.get("/export_markdown")
def export_markdown():
    conversation_id = request.args.get("conversation_id")
    if not conversation_id:
        return api_error("VALIDATION_ERROR", "conversation_id 不能为空")
    content = ConversationService.export_markdown(conversation_id)
    return Response(
        content,
        mimetype="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={conversation_id}.md"},
    )
