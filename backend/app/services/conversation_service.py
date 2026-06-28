import re
from pathlib import Path

from app.extensions import db
from app.models.db_models import AutoComment, Conversation, ConversationMemory, ConversationSetting, FileChunk, FileRecord, Message, ToolCall
from app.services.conversation_memory_service import ConversationMemoryService
from app.services.model_service import ModelService


DEFAULT_CONVERSATION_TITLES = {"新的科研会话", "鏂扮殑绉戠爺浼氳瘽"}
TITLE_MAX_CHARS = 30
SUMMARY_MAX_CHARS = 120


class ConversationService:
    @staticmethod
    def ensure_conversation(conversation_id=None, title=None, default_model_id=None):
        if conversation_id:
            conversation = Conversation.query.get(conversation_id)
            if conversation:
                return conversation
        default_model = ModelService.get_model(default_model_id) if default_model_id else ModelService.default_model()
        conversation = Conversation(
            title=title or "新的科研会话",
            default_model_id=default_model.id if default_model else None,
            chat_mode="group",
            permission_level="file_read",
        )
        db.session.add(conversation)
        db.session.flush()
        db.session.add(ConversationSetting(conversation_id=conversation.id))
        db.session.commit()
        return conversation

    @staticmethod
    def create(payload):
        return ConversationService.ensure_conversation(
            title=payload.get("title") or "新的科研会话",
            default_model_id=payload.get("default_model_id"),
        )

    @staticmethod
    def list_conversations():
        rows = Conversation.query.order_by(Conversation.updated_at.desc()).limit(50).all()
        return [ConversationService.summary_dict(row) for row in rows]

    @staticmethod
    def detail(conversation_id):
        conversation = Conversation.query.get_or_404(conversation_id)
        messages = Message.query.filter_by(conversation_id=conversation_id).order_by(Message.created_at.asc()).all()
        setting = ConversationSetting.query.filter_by(conversation_id=conversation_id).first()
        return {
            "conversation": ConversationService.summary_dict(conversation, messages),
            "messages": [message.public_dict() for message in messages],
            "memory": ConversationMemoryService.detail(conversation_id),
            "settings": {
                "thinking_mode": setting.thinking_mode if setting else "auto",
                "auto_comment_mode": setting.auto_comment_mode if setting else "silent",
                "presentation_mode": setting.presentation_mode if setting else False,
            },
        }

    @staticmethod
    def add_message(conversation_id, role, content, message_type, model_id=None, status="completed", parent_message_id=None, meta=None, reasoning_summary=""):
        message = Message(
            conversation_id=conversation_id,
            role=role,
            model_id=model_id,
            content=content,
            message_type=message_type,
            parent_message_id=parent_message_id,
            status=status,
            meta=meta or {},
            reasoning_summary=reasoning_summary,
            token_count=max(1, len(content) // 4) if content else 0,
        )
        db.session.add(message)
        if role == "user":
            conversation = db.session.get(Conversation, conversation_id)
            if conversation and ConversationService._is_default_title(conversation.title):
                conversation.title = ConversationService._make_title(content)
        db.session.commit()
        return message

    @staticmethod
    def delete(conversation_id):
        conversation = db.session.get(Conversation, conversation_id)
        if not conversation:
            return None

        files = FileRecord.query.filter_by(conversation_id=conversation_id).all()
        for file_record in files:
            try:
                if file_record.file_path:
                    Path(file_record.file_path).unlink(missing_ok=True)
            except OSError:
                pass
            FileChunk.query.filter_by(file_id=file_record.id).delete(synchronize_session=False)
            db.session.delete(file_record)

        AutoComment.query.filter_by(conversation_id=conversation_id).delete(synchronize_session=False)
        ToolCall.query.filter_by(conversation_id=conversation_id).delete(synchronize_session=False)
        ConversationMemory.query.filter_by(conversation_id=conversation_id).delete(synchronize_session=False)
        ConversationSetting.query.filter_by(conversation_id=conversation_id).delete(synchronize_session=False)
        Message.query.filter_by(conversation_id=conversation_id).delete(synchronize_session=False)
        db.session.delete(conversation)
        db.session.commit()
        return {"conversation_id": conversation_id, "deleted": True}

    @staticmethod
    def summary_dict(conversation, messages=None):
        payload = conversation.public_dict()
        messages_provided = messages is not None
        if messages is None:
            messages = (
                Message.query.filter_by(conversation_id=conversation.id)
                .order_by(Message.created_at.asc())
                .limit(8)
                .all()
            )
        title = conversation.title or ""
        first_user = next((message.content for message in messages if message.role == "user" and message.content), "")
        latest_answer = next(
            (message.content for message in reversed(messages) if message.role != "user" and message.content),
            "",
        )
        if ConversationService._is_default_title(title):
            title = ConversationService._make_title(first_user or conversation.summary or title)
        preview = ConversationService._make_preview(conversation.summary, first_user, latest_answer)
        payload.update(
            {
                "display_title": title,
                "preview_summary": preview,
                "message_count": len(messages) if messages_provided else Message.query.filter_by(conversation_id=conversation.id).count(),
            }
        )
        return payload

    @staticmethod
    def export_markdown(conversation_id):
        detail = ConversationService.detail(conversation_id)
        title = detail["conversation"].get("display_title") or detail["conversation"]["title"]
        lines = [f"# {title}", ""]
        for message in detail["messages"]:
            label = message.get("model_name") or message["role"]
            lines.extend([f"## {label}", "", message["content"], ""])
        return "\n".join(lines).strip() + "\n"

    @staticmethod
    def _is_default_title(title):
        return not title or title.strip() in DEFAULT_CONVERSATION_TITLES

    @staticmethod
    def _clean_text(text):
        normalized = re.sub(r"-\s*\[msg_[^\]]+\]\s*", "", text or "")
        normalized = re.sub(r"\b(user|assistant):\s*", "", normalized, flags=re.IGNORECASE)
        normalized = re.sub(r"用户:\s*", "", normalized)
        normalized = re.sub(r"\s+", " ", normalized).strip()
        return normalized

    @staticmethod
    def _make_title(text):
        cleaned = ConversationService._clean_text(text)
        if not cleaned:
            return "未命名会话"
        sentence = re.split(r"[。！？!?；;\n]", cleaned, maxsplit=1)[0].strip() or cleaned
        return sentence[:TITLE_MAX_CHARS] + ("..." if len(sentence) > TITLE_MAX_CHARS else "")

    @staticmethod
    def _make_preview(summary, first_user, latest_answer):
        parts = []
        if first_user:
            parts.append(f"问：{ConversationService._clean_text(first_user)}")
        if latest_answer:
            parts.append(f"答：{ConversationService._clean_text(latest_answer)}")
        if not parts and summary:
            parts.append(ConversationService._clean_text(summary))
        preview = " / ".join(part for part in parts if part)
        return preview[:SUMMARY_MAX_CHARS] + ("..." if len(preview) > SUMMARY_MAX_CHARS else "")
