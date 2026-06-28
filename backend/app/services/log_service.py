from app.extensions import db
from app.models.db_models import SystemLog, ToolCall


class LogService:
    @staticmethod
    def log_event(event_type, message, payload=None, level="info"):
        row = SystemLog(level=level, event_type=event_type, message=message, payload=payload or {})
        db.session.add(row)
        db.session.commit()
        return row

    @staticmethod
    def log_tool(tool_name, input_args=None, output_summary="", status="success", conversation_id=None, message_id=None, error_code="", error_message="", duration_ms=0):
        row = ToolCall(
            conversation_id=conversation_id,
            message_id=message_id,
            tool_name=tool_name,
            input_args=input_args or {},
            output_summary=output_summary,
            status=status,
            error_code=error_code,
            error_message=error_message,
            duration_ms=duration_ms,
        )
        db.session.add(row)
        db.session.commit()
        return row

    @staticmethod
    def list_logs(limit=80):
        rows = SystemLog.query.order_by(SystemLog.created_at.desc()).limit(limit).all()
        tools = ToolCall.query.order_by(ToolCall.created_at.desc()).limit(limit).all()
        return {
            "system_logs": [row.public_dict() for row in rows],
            "tool_calls": [row.public_dict() for row in tools],
        }
