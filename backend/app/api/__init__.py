from .billing_routes import billing_bp
from .chat_routes import chat_bp
from .conversation_routes import conversation_bp
from .data_routes import data_bp
from .diagnostic_routes import diagnostic_bp
from .file_routes import file_bp
from .log_routes import log_bp
from .model_routes import model_bp
from .template_routes import template_bp
from .tool_routes import tool_bp
from .workspace_routes import workspace_bp


def register_api(app):
    app.register_blueprint(model_bp, url_prefix="/api/v1/models")
    app.register_blueprint(chat_bp, url_prefix="/api/v1/chat")
    app.register_blueprint(conversation_bp, url_prefix="/api/v1/conversations")
    app.register_blueprint(file_bp, url_prefix="/api/v1/files")
    app.register_blueprint(workspace_bp, url_prefix="/api/v1/workspaces")
    app.register_blueprint(template_bp, url_prefix="/api/v1/templates")
    app.register_blueprint(log_bp, url_prefix="/api/v1/logs")
    app.register_blueprint(tool_bp, url_prefix="/api/v1/tools")
    app.register_blueprint(diagnostic_bp, url_prefix="/api/v1/diagnostics")
    app.register_blueprint(billing_bp, url_prefix="/api/v1/billing")
    app.register_blueprint(data_bp, url_prefix="/api/v1/data")

    @app.get("/api/v1/health")
    def health():
        return {
            "success": True,
            "code": "OK",
            "message": "success",
            "data": {"status": "ok", "service": app.config["APP_NAME"]},
            "request_id": "health",
        }
