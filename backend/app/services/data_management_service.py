from datetime import datetime, timezone
from pathlib import Path

from flask import current_app

from app.models.db_models import (
    Conversation,
    ConversationMemory,
    FileChunk,
    FileRecord,
    Message,
    ModelConfig,
    SystemLog,
    TaskTemplate,
    ToolCall,
    Workspace,
)
from app.services.output_service import OutputService


class DataManagementService:
    @staticmethod
    def overview(outputs=None):
        paths = DataManagementService._managed_paths()
        files = FileRecord.query.all()
        if outputs is None:
            outputs = OutputService.list_outputs(1000)
        return {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "counts": {
                "conversations": Conversation.query.count(),
                "messages": Message.query.count(),
                "conversation_memories": ConversationMemory.query.count(),
                "models": ModelConfig.query.count(),
                "templates": TaskTemplate.query.count(),
                "files": len(files),
                "file_chunks": FileChunk.query.count(),
                "workspaces": Workspace.query.count(),
                "tool_calls": ToolCall.query.count(),
                "system_logs": SystemLog.query.count(),
                "outputs": len(outputs),
            },
            "storage": {
                key: DataManagementService._path_summary(path)
                for key, path in paths.items()
            },
            "file_status": DataManagementService._count_by(files, "parsed_status"),
            "file_types": DataManagementService._count_by(files, "file_type"),
            "output_types": DataManagementService._count_by(outputs, "file_type"),
            "latest_outputs": outputs[:8],
            "workspaces": [row.public_dict() for row in Workspace.query.order_by(Workspace.updated_at.desc()).limit(12).all()],
        }

    @staticmethod
    def export_manifest(include_messages=False):
        # Walk the outputs directory once and share it with overview() instead of
        # doing the full rglob+stat twice per export.
        outputs = OutputService.list_outputs(1000)
        payload = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "overview": DataManagementService.overview(outputs=outputs),
            "models": [row.public_dict() for row in ModelConfig.query.order_by(ModelConfig.display_name.asc()).all()],
            "workspaces": [row.public_dict(reveal_path=False) for row in Workspace.query.order_by(Workspace.updated_at.desc()).all()],
            "files": [row.public_dict() for row in FileRecord.query.order_by(FileRecord.created_at.desc()).all()],
            "outputs": outputs,
            "conversations": [row.public_dict() for row in Conversation.query.order_by(Conversation.updated_at.desc()).all()],
        }
        if include_messages:
            payload["messages"] = [row.public_dict() for row in Message.query.order_by(Message.created_at.asc()).all()]
        else:
            payload["messages"] = {
                "included": False,
                "count": Message.query.count(),
                "hint": "Append ?include_messages=true to export message content.",
            }
        return payload

    @staticmethod
    def _managed_paths():
        return {
            "data": Path(current_app.config["DATA_DIR"]),
            "database": Path(current_app.config["DATABASE_PATH"]),
            "uploads": Path(current_app.config["UPLOAD_DIR"]),
            "outputs": Path(current_app.config["OUTPUT_DIR"]),
            "logs": Path(current_app.config["LOG_DIR"]),
            "config": Path(current_app.config["CONFIG_DIR"]),
        }

    @staticmethod
    def _path_summary(path: Path):
        path = Path(path)
        if not path.exists():
            return {"path": str(path), "exists": False, "files": 0, "bytes": 0, "mb": 0.0}
        if path.is_file():
            size = path.stat().st_size
            return {"path": str(path), "exists": True, "files": 1, "bytes": size, "mb": round(size / 1024 / 1024, 3)}
        files = [item for item in path.rglob("*") if item.is_file()]
        size = sum(item.stat().st_size for item in files)
        return {"path": str(path), "exists": True, "files": len(files), "bytes": size, "mb": round(size / 1024 / 1024, 3)}

    @staticmethod
    def _count_by(rows, key):
        counts = {}
        for row in rows:
            value = row.get(key) if isinstance(row, dict) else getattr(row, key, None)
            label = str(value or "unknown").lower()
            counts[label] = counts.get(label, 0) + 1
        return dict(sorted(counts.items(), key=lambda item: (-item[1], item[0])))
