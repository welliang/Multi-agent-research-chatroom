from flask import Blueprint, current_app, request

from app.adapters.hermes_adapter import HermesModelAdapter

from app.services.model_service import ModelService
from app.utils.error_utils import api_error, api_success


model_bp = Blueprint("models", __name__)


@model_bp.get("")
@model_bp.get("/list")
def list_models():
    return api_success({"models": ModelService.list_models()})


@model_bp.get("/presets")
def list_presets():
    return api_success({"presets": ModelService.list_presets()})


@model_bp.get("/capabilities")
def list_capabilities():
    return api_success({"capabilities": ModelService.list_capabilities()})


@model_bp.get("/hermes_status")
def hermes_status():
    adapter = HermesModelAdapter(current_app.config["API_KEY_ENCRYPTION_SECRET"], current_app.config)
    return api_success({"hermes": adapter.status()})


@model_bp.post("")
@model_bp.post("/create")
def create_model():
    payload = request.get_json(silent=True) or {}
    if not payload.get("display_name") or not payload.get("model_name"):
        return api_error("VALIDATION_ERROR", "模型显示名和真实名称不能为空")
    model = ModelService.create_model(payload)
    return api_success({"model_id": model.id, "model": ModelService.model_public_dict(model)})


@model_bp.put("/<model_id>")
@model_bp.post("/<model_id>")
def update_model(model_id):
    payload = request.get_json(silent=True) or {}
    model = ModelService.update_model(model_id, payload)
    return api_success({"model": ModelService.model_public_dict(model)})


@model_bp.post("/test_connection")
def test_connection():
    payload = request.get_json(silent=True) or {}
    model_id = payload.get("model_id")
    if not model_id:
        return api_error("VALIDATION_ERROR", "model_id 不能为空")
    return api_success(ModelService.test_connection(model_id))


@model_bp.post("/test_agent")
def test_agent():
    payload = request.get_json(silent=True) or {}
    try:
        config = ModelService._normalize_agent_payload(payload)
        return api_success(ModelService.test_agent_config(config))
    except ValueError as error:
        return api_error("VALIDATION_ERROR", str(error))


@model_bp.post("/register_agent")
def register_agent():
    payload = request.get_json(silent=True) or {}
    try:
        result, model = ModelService.register_agent(payload)
    except ValueError as error:
        return api_error("VALIDATION_ERROR", str(error))
    if model is None:
        return api_error("AGENT_CONNECTION_FAILED", result.get("detail", "连接测试失败"), result)
    return api_success({"connection": result, "model_id": model.id, "model": ModelService.model_public_dict(model)})


@model_bp.post("/update_thinking")
def update_thinking():
    payload = request.get_json(silent=True) or {}
    model_id = payload.get("model_id")
    if not model_id:
        return api_error("VALIDATION_ERROR", "model_id 不能为空")
    model = ModelService.update_thinking(model_id, payload)
    return api_success({"model": ModelService.model_public_dict(model)})
