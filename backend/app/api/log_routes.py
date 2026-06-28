from flask import Blueprint

from app.services.log_service import LogService
from app.utils.error_utils import api_success


log_bp = Blueprint("logs", __name__)


@log_bp.get("")
@log_bp.get("/list")
def list_logs():
    return api_success(LogService.list_logs())
