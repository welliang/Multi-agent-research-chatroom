from flask import current_app

from app.core.context_budget import estimate_tokens, fit_text
from app.core.memory_compactor import compact_memory, render_shared_memory, truncate_text
from app.extensions import db
from app.models.db_models import Conversation, ConversationMemory, Message


SUMMARIZABLE_TYPES = ("user", "assistant", "model_comment")


class ConversationMemoryService:
    @staticmethod
    def get_or_create(conversation_id):
        memory = ConversationMemory.query.filter_by(conversation_id=conversation_id).first()
        if memory:
            return memory
        memory = ConversationMemory(conversation_id=conversation_id)
        db.session.add(memory)
        db.session.commit()
        return memory

    @staticmethod
    def absorb_message(message):
        if not message or message.status not in {"completed", "error"}:
            return None
        memory = ConversationMemoryService.get_or_create(message.conversation_id)
        state = {
            "rolling_summary": memory.rolling_summary,
            "facts": memory.facts or [],
            "decisions": memory.decisions or [],
            "open_questions": memory.open_questions or [],
        }
        next_state = compact_memory(state, ConversationMemoryService._message_dict(message))
        memory.rolling_summary = next_state["rolling_summary"]
        memory.facts = next_state["facts"]
        memory.decisions = next_state["decisions"]
        memory.open_questions = next_state["open_questions"]
        memory.last_message_id = message.id
        memory.token_estimate = next_state["token_estimate"]
        conversation = db.session.get(Conversation, message.conversation_id)
        if conversation:
            conversation.summary = memory.rolling_summary
        db.session.commit()
        return memory

    @staticmethod
    def context_for_agent(conversation_id, exclude_message_id=None, include_recent=True):
        memory = ConversationMemoryService.get_or_create(conversation_id)
        recent_dicts = []
        if include_recent:
            recent_messages = (
                Message.query.filter_by(conversation_id=conversation_id)
                .order_by(Message.created_at.desc())
                .limit(9)
                .all()
            )
            recent_messages = list(reversed(recent_messages))
            recent_dicts = [
                ConversationMemoryService._message_dict(message)
                for message in recent_messages
                if message.id != exclude_message_id
            ][-8:]
        return render_shared_memory(memory.public_dict(), recent_dicts, include_recent=include_recent)

    @staticmethod
    def summary_block(conversation_id, exclude_message_id=None):
        """Distilled memory (rolling summary + fact/decision/question cards) without
        the flattened recent snippets — recency is carried by the verbatim working
        window / discussion blackboard instead."""
        memory = ConversationMemoryService.get_or_create(conversation_id)
        return render_shared_memory(memory.public_dict(), [], include_recent=False)

    @staticmethod
    def maybe_compress(conversation_id, summarizer=None):
        """Summary-buffer compression: fold turns older than the verbatim buffer
        into the rolling summary. ``summarizer(prev_summary, transcript) -> str``
        does LLM compression; if absent/failed we fall back to a bounded concat."""
        config = current_app.config
        if summarizer is not None and not config.get("ENABLE_LLM_MEMORY_SUMMARY", True):
            summarizer = None

        memory = ConversationMemoryService.get_or_create(conversation_id)
        messages = (
            Message.query.filter(
                Message.conversation_id == conversation_id,
                Message.status == "completed",
                Message.message_type.in_(SUMMARIZABLE_TYPES),
            )
            .order_by(Message.created_at.asc())
            .all()
        )
        if len(messages) < 3:
            return memory

        buffer_tokens = int(config.get("MEMORY_BUFFER_TOKENS", 1500))
        accumulated = 0
        boundary = len(messages)
        for index in range(len(messages) - 1, -1, -1):
            accumulated += estimate_tokens(messages[index].content)
            boundary = index
            if accumulated >= buffer_tokens:
                break
        older = messages[:boundary]
        if not older:
            return memory

        start = 0
        if memory.summarized_through_message_id:
            ids = [message.id for message in older]
            if memory.summarized_through_message_id in ids:
                start = ids.index(memory.summarized_through_message_id) + 1
        pending = older[start:]
        if not pending:
            return memory
        pending_tokens = sum(estimate_tokens(message.content) for message in pending)
        if pending_tokens < int(config.get("MEMORY_MIN_SUMMARIZE_TOKENS", 800)):
            return memory

        transcript = "\n".join(
            f"[{message.id}] {ConversationMemoryService._speaker(message)}: {truncate_text(message.content, 600)}"
            for message in pending
        )
        new_summary = None
        if summarizer:
            try:
                new_summary = summarizer(memory.rolling_summary or "", transcript)
            except Exception:
                new_summary = None
        if not new_summary:
            new_summary = "\n".join(part for part in [(memory.rolling_summary or "").strip(), transcript] if part)

        summary_token_cap = int(config.get("MEMORY_SUMMARY_MAX_TOKENS", 1200))
        memory.rolling_summary = fit_text(new_summary, summary_token_cap).strip()
        memory.summarized_through_message_id = pending[-1].id
        memory.token_estimate = estimate_tokens(memory.rolling_summary)
        conversation = db.session.get(Conversation, conversation_id)
        if conversation:
            conversation.summary = memory.rolling_summary
        db.session.commit()
        return memory

    @staticmethod
    def _speaker(message):
        if message.model:
            return message.model.display_name
        return "用户" if message.role == "user" else message.role

    @staticmethod
    def detail(conversation_id):
        memory = ConversationMemoryService.get_or_create(conversation_id)
        return memory.public_dict()

    @staticmethod
    def _message_dict(message):
        return {
            "message_id": message.id,
            "conversation_id": message.conversation_id,
            "role": message.role,
            "model_id": message.model_id,
            "model_name": message.model.display_name if message.model else "",
            "speaker": message.model.display_name if message.model else ("用户" if message.role == "user" else message.role),
            "content": message.content or "",
            "message_type": message.message_type,
            "status": message.status,
            "created_at": message.created_at.isoformat() if message.created_at else "",
        }
