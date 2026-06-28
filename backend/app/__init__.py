from flask import Flask, request
from flask_cors import CORS

from .api import register_api
from .config import Config, ensure_directories, is_loopback_host
from .extensions import db
from .services.model_service import ModelService
from .services.template_service import TemplateService
from .utils.crypto_utils import DEFAULT_SECRET
from .utils.error_utils import api_error


def _cors_origins(raw):
    value = str(raw or "").strip()
    if not value or value == "*":
        return "*"
    return [item.strip() for item in value.split(",") if item.strip()]


def _install_security(app):
    @app.before_request
    def _require_api_token():
        if app.config.get("TESTING"):
            return None
        path = request.path or ""
        if not path.startswith("/api/"):
            return None
        if path == "/api/v1/health":
            return None
        token = app.config.get("API_AUTH_TOKEN") or ""
        loopback = is_loopback_host(app.config.get("BACKEND_HOST"))
        # Loopback dev with no token configured stays open for convenience.
        if loopback and not token:
            return None
        if not token:
            # Bound to a non-loopback address without a token: fail closed.
            return api_error(
                "AUTH_NOT_CONFIGURED",
                "服务监听非本机地址但未配置 API_AUTH_TOKEN，已拒绝请求。",
                status_code=503,
            )
        provided = request.headers.get("X-API-Token") or ""
        auth = request.headers.get("Authorization") or ""
        if auth.startswith("Bearer "):
            provided = provided or auth[len("Bearer "):].strip()
        if provided != token:
            return api_error("UNAUTHORIZED", "API token 缺失或不正确。", status_code=401)
        return None


def _warn_insecure_config(app):
    # Local-first: when bound to loopback we intentionally do NOT nag about
    # plaintext keys or the default encryption secret (keys live in plaintext
    # config by design). Only warn when the server is actually exposed.
    if is_loopback_host(app.config.get("BACKEND_HOST")):
        return
    logger = app.logger
    if not app.config.get("API_AUTH_TOKEN"):
        logger.warning(
            "BACKEND_HOST=%s 非本机地址且未配置 API_AUTH_TOKEN，/api/* 将拒绝所有请求。",
            app.config.get("BACKEND_HOST"),
        )
    if app.config.get("API_KEY_ENCRYPTION_SECRET") == DEFAULT_SECRET:
        logger.warning(
            "服务监听非本机地址但 API_KEY_ENCRYPTION_SECRET 仍为默认值，请设置强随机密钥。",
        )


def create_app(config_object=Config):
    app = Flask(__name__)
    app.config.from_object(config_object)
    ensure_directories(app.config)

    CORS(app, resources={r"/api/*": {"origins": _cors_origins(app.config["FRONTEND_ORIGIN"])}})
    db.init_app(app)
    register_api(app)
    _install_security(app)

    @app.errorhandler(404)
    def not_found(_error):
        return api_error("NOT_FOUND", "接口不存在", status_code=404)

    @app.errorhandler(Exception)
    def internal_error(error):
        app.logger.exception("Unhandled error: %s", error)
        return api_error("INTERNAL_ERROR", "服务内部错误", status_code=500)

    with app.app_context():
        db.create_all()
        from .models.db_models import ensure_schema

        ensure_schema()
        if app.config["ENABLE_DEMO_MODE"]:
            ModelService.seed_defaults()
        ModelService.load_from_config_file()
        ModelService.load_embedding_config()
        from .utils.api_keys import ApiKeyStore

        token = ApiKeyStore.api_auth_token()
        if token and not app.config.get("API_AUTH_TOKEN"):
            app.config["API_AUTH_TOKEN"] = token
        sidecar_key = ApiKeyStore.hermes_sidecar_key()
        if sidecar_key and not app.config.get("HERMES_SIDECAR_API_KEY"):
            app.config["HERMES_SIDECAR_API_KEY"] = sidecar_key
        TemplateService.seed_defaults()

    if not app.config.get("TESTING"):
        _warn_insecure_config(app)

    return app
