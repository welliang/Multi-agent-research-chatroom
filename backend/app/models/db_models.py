import uuid
from datetime import datetime, timezone

from app.extensions import db


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def utc_now():
    return datetime.now(timezone.utc)


class TimestampMixin:
    created_at = db.Column(db.DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class ModelConfig(db.Model, TimestampMixin):
    __tablename__ = "model_configs"

    id = db.Column(db.String(64), primary_key=True, default=lambda: new_id("model"))
    provider = db.Column(db.String(64), nullable=False)
    display_name = db.Column(db.String(160), nullable=False)
    model_name = db.Column(db.String(160), nullable=False)
    version_label = db.Column(db.String(80), default="main", nullable=False)
    aliases = db.Column(db.JSON, default=list, nullable=False)
    base_url = db.Column(db.String(500), default="mock://local", nullable=False)
    encrypted_api_key = db.Column(db.Text)
    enabled = db.Column(db.Boolean, default=False, nullable=False)
    is_default = db.Column(db.Boolean, default=False, nullable=False)
    support_streaming = db.Column(db.Boolean, default=True, nullable=False)
    support_thinking = db.Column(db.Boolean, default=False, nullable=False)
    support_tools = db.Column(db.Boolean, default=False, nullable=False)
    support_files = db.Column(db.Boolean, default=False, nullable=False)
    support_vision = db.Column(db.Boolean, default=False, nullable=False)
    max_context = db.Column(db.Integer, default=32768, nullable=False)
    default_temperature = db.Column(db.Float, default=0.7, nullable=False)
    default_max_output = db.Column(db.Integer, default=4096, nullable=False)
    timeout_seconds = db.Column(db.Integer, default=120, nullable=False)
    retry_count = db.Column(db.Integer, default=1, nullable=False)
    online_status = db.Column(db.String(40), default="unknown", nullable=False)
    thinking_mode = db.Column(db.String(40), default="auto", nullable=False)
    thinking_budget = db.Column(db.Integer, default=2048, nullable=False)
    show_reasoning_summary = db.Column(db.Boolean, default=False, nullable=False)

    def public_dict(self):
        return {
            "model_id": self.id,
            "provider": self.provider,
            "display_name": self.display_name,
            "model_name": self.model_name,
            "version_label": self.version_label,
            "aliases": self.aliases or [],
            "base_url": self.base_url,
            "has_api_key": bool(self.encrypted_api_key),
            "enabled": self.enabled,
            "is_default": self.is_default,
            "support_streaming": self.support_streaming,
            "support_thinking": self.support_thinking,
            "support_tools": self.support_tools,
            "support_files": self.support_files,
            "support_vision": self.support_vision,
            "max_context": self.max_context,
            "default_temperature": self.default_temperature,
            "default_max_output": self.default_max_output,
            "timeout_seconds": self.timeout_seconds,
            "retry_count": self.retry_count,
            "online_status": self.online_status,
            "thinking_mode": self.thinking_mode,
            "thinking_budget": self.thinking_budget,
            "show_reasoning_summary": self.show_reasoning_summary,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }


class Conversation(db.Model, TimestampMixin):
    __tablename__ = "conversations"

    id = db.Column(db.String(64), primary_key=True, default=lambda: new_id("conv"))
    title = db.Column(db.String(200), nullable=False)
    default_model_id = db.Column(db.String(64), db.ForeignKey("model_configs.id"))
    chat_mode = db.Column(db.String(60), default="group", nullable=False)
    workspace_id = db.Column(db.String(64), db.ForeignKey("workspaces.id"))
    template_id = db.Column(db.String(64), db.ForeignKey("task_templates.id"))
    permission_level = db.Column(db.String(60), default="file_read", nullable=False)
    summary = db.Column(db.Text, default="")
    status = db.Column(db.String(40), default="active", nullable=False)

    default_model = db.relationship("ModelConfig", foreign_keys=[default_model_id])

    def public_dict(self):
        return {
            "conversation_id": self.id,
            "title": self.title,
            "default_model_id": self.default_model_id,
            "default_model_name": self.default_model.display_name if self.default_model else "",
            "chat_mode": self.chat_mode,
            "workspace_id": self.workspace_id,
            "template_id": self.template_id,
            "permission_level": self.permission_level,
            "summary": self.summary,
            "status": self.status,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }


class ConversationSetting(db.Model, TimestampMixin):
    __tablename__ = "conversation_settings"

    id = db.Column(db.String(64), primary_key=True, default=lambda: new_id("setting"))
    conversation_id = db.Column(db.String(64), db.ForeignKey("conversations.id"), nullable=False)
    thinking_mode = db.Column(db.String(40), default="auto", nullable=False)
    auto_comment_mode = db.Column(db.String(40), default="silent", nullable=False)
    comment_strength = db.Column(db.Integer, default=1, nullable=False)
    max_comment_models = db.Column(db.Integer, default=1, nullable=False)
    theme_mode = db.Column(db.String(40), default="dark", nullable=False)
    presentation_mode = db.Column(db.Boolean, default=False, nullable=False)
    allow_tools = db.Column(db.Boolean, default=True, nullable=False)
    allow_file_read = db.Column(db.Boolean, default=True, nullable=False)
    allow_file_write = db.Column(db.Boolean, default=False, nullable=False)
    allow_execute = db.Column(db.Boolean, default=False, nullable=False)


class ConversationMemory(db.Model, TimestampMixin):
    __tablename__ = "conversation_memories"

    id = db.Column(db.String(64), primary_key=True, default=lambda: new_id("mem"))
    conversation_id = db.Column(db.String(64), db.ForeignKey("conversations.id"), unique=True, nullable=False)
    rolling_summary = db.Column(db.Text, default="")
    facts = db.Column(db.JSON, default=list, nullable=False)
    decisions = db.Column(db.JSON, default=list, nullable=False)
    open_questions = db.Column(db.JSON, default=list, nullable=False)
    last_message_id = db.Column(db.String(64), db.ForeignKey("messages.id"))
    # Newest message id already folded into rolling_summary (summary-buffer marker).
    summarized_through_message_id = db.Column(db.String(64))
    token_estimate = db.Column(db.Integer, default=0, nullable=False)
    version = db.Column(db.Integer, default=1, nullable=False)

    def public_dict(self):
        return {
            "memory_id": self.id,
            "conversation_id": self.conversation_id,
            "rolling_summary": self.rolling_summary,
            "facts": self.facts or [],
            "decisions": self.decisions or [],
            "open_questions": self.open_questions or [],
            "last_message_id": self.last_message_id,
            "summarized_through_message_id": self.summarized_through_message_id,
            "token_estimate": self.token_estimate,
            "version": self.version,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }


class Message(db.Model, TimestampMixin):
    __tablename__ = "messages"

    id = db.Column(db.String(64), primary_key=True, default=lambda: new_id("msg"))
    conversation_id = db.Column(db.String(64), db.ForeignKey("conversations.id"), nullable=False)
    role = db.Column(db.String(40), nullable=False)
    model_id = db.Column(db.String(64), db.ForeignKey("model_configs.id"))
    content = db.Column(db.Text, default="")
    reasoning_summary = db.Column(db.Text, default="")
    message_type = db.Column(db.String(40), default="assistant", nullable=False)
    parent_message_id = db.Column(db.String(64), db.ForeignKey("messages.id"))
    status = db.Column(db.String(40), default="completed", nullable=False)
    token_count = db.Column(db.Integer, default=0, nullable=False)
    meta = db.Column("metadata", db.JSON, default=dict)

    model = db.relationship("ModelConfig", foreign_keys=[model_id])

    def public_dict(self):
        return {
            "message_id": self.id,
            "conversation_id": self.conversation_id,
            "role": self.role,
            "model_id": self.model_id,
            "model_name": self.model.display_name if self.model else "",
            "content": self.content,
            "reasoning_summary": self.reasoning_summary,
            "message_type": self.message_type,
            "parent_message_id": self.parent_message_id,
            "status": self.status,
            "metadata": self.meta or {},
            "created_at": self.created_at.isoformat(),
        }


class FileRecord(db.Model, TimestampMixin):
    __tablename__ = "files"

    id = db.Column(db.String(64), primary_key=True, default=lambda: new_id("file"))
    conversation_id = db.Column(db.String(64), db.ForeignKey("conversations.id"))
    workspace_id = db.Column(db.String(64), db.ForeignKey("workspaces.id"))
    file_name = db.Column(db.String(300), nullable=False)
    file_type = db.Column(db.String(40), nullable=False)
    file_size = db.Column(db.Integer, default=0, nullable=False)
    file_path = db.Column(db.String(800), nullable=False)
    parsed_status = db.Column(db.String(40), default="pending", nullable=False)
    summary = db.Column(db.Text, default="")
    preview_text = db.Column(db.Text, default="")
    hash_value = db.Column(db.String(128), default="")

    def public_dict(self):
        data = {
            "file_id": self.id,
            "conversation_id": self.conversation_id,
            "workspace_id": self.workspace_id,
            "file_name": self.file_name,
            "file_type": self.file_type,
            "file_size": self.file_size,
            "parsed_status": self.parsed_status,
            "summary": self.summary,
            "created_at": self.created_at.isoformat(),
        }
        try:
            from app.services.file_quality_service import FileQualityService

            data["quality"] = FileQualityService.quality_for_file(self)
        except Exception:
            data["quality"] = None
        return data


class FileChunk(db.Model, TimestampMixin):
    __tablename__ = "file_chunks"

    id = db.Column(db.String(64), primary_key=True, default=lambda: new_id("chunk"))
    file_id = db.Column(db.String(64), db.ForeignKey("files.id"), nullable=False, index=True)
    conversation_id = db.Column(db.String(64), db.ForeignKey("conversations.id"), index=True)
    chunk_index = db.Column(db.Integer, default=0, nullable=False)
    page_start = db.Column(db.Integer)
    page_end = db.Column(db.Integer)
    content = db.Column(db.Text, default="", nullable=False)
    token_estimate = db.Column(db.Integer, default=0, nullable=False)
    source_label = db.Column(db.String(240), default="")
    meta = db.Column("metadata", db.JSON, default=dict)

    def public_dict(self):
        return {
            "chunk_id": self.id,
            "file_id": self.file_id,
            "conversation_id": self.conversation_id,
            "chunk_index": self.chunk_index,
            "page_start": self.page_start,
            "page_end": self.page_end,
            "content": self.content,
            "token_estimate": self.token_estimate,
            "source_label": self.source_label,
            "metadata": self.meta or {},
            "created_at": self.created_at.isoformat(),
        }


class Embedding(db.Model):
    __tablename__ = "embeddings"

    id = db.Column(db.String(64), primary_key=True, default=lambda: new_id("emb"))
    owner_type = db.Column(db.String(32), nullable=False)  # "message" | "file_chunk"
    owner_id = db.Column(db.String(64), nullable=False)
    conversation_id = db.Column(db.String(64), index=True)
    model = db.Column(db.String(160), default="", nullable=False)
    dim = db.Column(db.Integer, default=0, nullable=False)
    vector = db.Column(db.JSON, default=list, nullable=False)
    content_hash = db.Column(db.String(64), default="", nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utc_now, nullable=False)

    __table_args__ = (db.UniqueConstraint("owner_type", "owner_id", name="uq_embedding_owner"),)


class Workspace(db.Model, TimestampMixin):
    __tablename__ = "workspaces"

    id = db.Column(db.String(64), primary_key=True, default=lambda: new_id("workspace"))
    name = db.Column(db.String(200), nullable=False)
    root_path = db.Column(db.String(800), nullable=False)
    permission_level = db.Column(db.String(60), default="file_read", nullable=False)
    allow_write = db.Column(db.Boolean, default=False, nullable=False)
    allow_execute = db.Column(db.Boolean, default=False, nullable=False)
    ignore_rules = db.Column(db.JSON, default=list, nullable=False)
    status = db.Column(db.String(40), default="active", nullable=False)

    def public_dict(self, reveal_path=False):
        display_path = self.root_path if reveal_path else mask_path(self.root_path)
        return {
            "workspace_id": self.id,
            "name": self.name,
            "root_path": display_path,
            "permission_level": self.permission_level,
            "allow_write": self.allow_write,
            "allow_execute": self.allow_execute,
            "ignore_rules": self.ignore_rules or [],
            "status": self.status,
            "created_at": self.created_at.isoformat(),
        }


def ensure_schema():
    """Idempotent lightweight migration for columns added after initial release.

    db.create_all() creates missing tables but never alters existing ones, so we
    add new columns to existing SQLite databases here.
    """
    from sqlalchemy import inspect, text

    migrations = {
        "conversation_memories": [
            ("summarized_through_message_id", "VARCHAR(64)"),
        ],
        "task_templates": [
            ("guide", "JSON"),
        ],
    }
    try:
        inspector = inspect(db.engine)
    except Exception:
        return
    for table, columns in migrations.items():
        try:
            existing = {column["name"] for column in inspector.get_columns(table)}
        except Exception:
            continue
        for name, ddl_type in columns:
            if name not in existing:
                try:
                    with db.engine.begin() as connection:
                        connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl_type}"))
                except Exception:
                    pass


def mask_path(path: str) -> str:
    if not path:
        return ""
    normalized = path.replace("\\", "/")
    parts = [part for part in normalized.split("/") if part]
    if len(parts) <= 2:
        return "***"
    return f"{parts[0]}/.../{parts[-1]}"


class ToolCall(db.Model):
    __tablename__ = "tool_calls"

    id = db.Column(db.String(64), primary_key=True, default=lambda: new_id("tool"))
    conversation_id = db.Column(db.String(64), db.ForeignKey("conversations.id"))
    message_id = db.Column(db.String(64), db.ForeignKey("messages.id"))
    tool_name = db.Column(db.String(120), nullable=False)
    input_args = db.Column(db.JSON, default=dict)
    output_summary = db.Column(db.Text, default="")
    status = db.Column(db.String(40), default="success", nullable=False)
    error_code = db.Column(db.String(80), default="")
    error_message = db.Column(db.Text, default="")
    duration_ms = db.Column(db.Integer, default=0, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utc_now, nullable=False)

    def public_dict(self):
        return {
            "tool_call_id": self.id,
            "conversation_id": self.conversation_id,
            "message_id": self.message_id,
            "tool_name": self.tool_name,
            "input_args": self.input_args or {},
            "output_summary": self.output_summary,
            "status": self.status,
            "error_code": self.error_code,
            "error_message": self.error_message,
            "duration_ms": self.duration_ms,
            "created_at": self.created_at.isoformat(),
        }


class AutoComment(db.Model):
    __tablename__ = "auto_comments"

    id = db.Column(db.String(64), primary_key=True, default=lambda: new_id("comment"))
    conversation_id = db.Column(db.String(64), db.ForeignKey("conversations.id"), nullable=False)
    main_message_id = db.Column(db.String(64), db.ForeignKey("messages.id"), nullable=False)
    comment_message_id = db.Column(db.String(64), db.ForeignKey("messages.id"), nullable=False)
    comment_model_id = db.Column(db.String(64), db.ForeignKey("model_configs.id"), nullable=False)
    trigger_reason = db.Column(db.String(120), default="alternative_solution")
    accepted_by_user = db.Column(db.Boolean, default=False, nullable=False)
    ignored_by_user = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utc_now, nullable=False)


class TaskTemplate(db.Model, TimestampMixin):
    __tablename__ = "task_templates"

    id = db.Column(db.String(64), primary_key=True, default=lambda: new_id("template"))
    name = db.Column(db.String(160), nullable=False)
    scenario = db.Column(db.String(300), default="")
    prompt = db.Column(db.Text, nullable=False)
    output_format = db.Column(db.Text, default="")
    default_model_id = db.Column(db.String(64), db.ForeignKey("model_configs.id"))
    allow_tools = db.Column(db.Boolean, default=False, nullable=False)
    allow_file_read = db.Column(db.Boolean, default=True, nullable=False)
    allow_file_write = db.Column(db.Boolean, default=False, nullable=False)
    example_input = db.Column(db.Text, default="")
    example_output = db.Column(db.Text, default="")
    # Guided-tour metadata: {summary, recommended_task_mode, steps[], inputs[],
    # input_template, tips[]} — powers the one-click template guide in the UI.
    guide = db.Column(db.JSON, default=dict)

    def public_dict(self):
        return {
            "template_id": self.id,
            "name": self.name,
            "scenario": self.scenario,
            "prompt": self.prompt,
            "output_format": self.output_format,
            "default_model_id": self.default_model_id,
            "allow_tools": self.allow_tools,
            "allow_file_read": self.allow_file_read,
            "allow_file_write": self.allow_file_write,
            "example_input": self.example_input or "",
            "example_output": self.example_output or "",
            "guide": self.guide or {},
        }


class SystemLog(db.Model):
    __tablename__ = "system_logs"

    id = db.Column(db.String(64), primary_key=True, default=lambda: new_id("log"))
    level = db.Column(db.String(40), default="info", nullable=False)
    event_type = db.Column(db.String(120), nullable=False)
    message = db.Column(db.Text, default="")
    payload = db.Column(db.JSON, default=dict)
    created_at = db.Column(db.DateTime(timezone=True), default=utc_now, nullable=False)

    def public_dict(self):
        return {
            "log_id": self.id,
            "level": self.level,
            "event_type": self.event_type,
            "message": self.message,
            "payload": self.payload or {},
            "created_at": self.created_at.isoformat(),
        }
