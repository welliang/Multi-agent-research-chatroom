from flask import Blueprint

from app.services.billing_service import BillingService
from app.utils.error_utils import api_success


billing_bp = Blueprint("billing", __name__)


@billing_bp.get("/summary")
def billing_summary():
    return api_success(BillingService.summary())
