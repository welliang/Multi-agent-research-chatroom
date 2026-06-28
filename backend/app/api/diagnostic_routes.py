from flask import Blueprint, request

from app.services.diagnostics_service import DiagnosticsService
from app.services.embedding_service import EmbeddingService
from app.utils.error_utils import api_success


diagnostic_bp = Blueprint("diagnostics", __name__)


@diagnostic_bp.get("/embedding")
def embedding_status():
    return api_success(EmbeddingService.status())


@diagnostic_bp.get("/provider_checks")
def get_provider_checks():
    model_id = request.args.get("model_id")
    return api_success(DiagnosticsService.provider_checks(model_id=model_id, run_live_checks=False))


@diagnostic_bp.post("/provider_checks")
def run_provider_checks():
    payload = request.get_json(silent=True) or {}
    return api_success(
        DiagnosticsService.provider_checks(
            model_id=payload.get("model_id"),
            run_live_checks=bool(payload.get("run_live_checks", True)),
        )
    )
