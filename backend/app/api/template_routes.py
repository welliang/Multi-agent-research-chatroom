from flask import Blueprint

from app.services.template_service import TemplateService
from app.utils.error_utils import api_success


template_bp = Blueprint("templates", __name__)


@template_bp.get("")
@template_bp.get("/list")
def list_templates():
    return api_success({"templates": TemplateService.list_templates()})
