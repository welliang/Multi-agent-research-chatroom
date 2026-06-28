from flask import Blueprint, request

from app.services.data_management_service import DataManagementService
from app.utils.error_utils import api_success


data_bp = Blueprint("data", __name__)


@data_bp.get("/overview")
def data_overview():
    return api_success(DataManagementService.overview())


@data_bp.get("/export_manifest")
def export_manifest():
    include_messages = str(request.args.get("include_messages", "")).lower() in {"1", "true", "yes"}
    return api_success(DataManagementService.export_manifest(include_messages=include_messages))
