import uuid
from flask import jsonify


def make_request_id(prefix="req"):
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def api_success(data=None, message="success", code="OK", status_code=200):
    return (
        jsonify(
            {
                "success": True,
                "code": code,
                "message": message,
                "data": data or {},
                "request_id": make_request_id(),
            }
        ),
        status_code,
    )


def api_error(code, message, data=None, status_code=400):
    return (
        jsonify(
            {
                "success": False,
                "code": code,
                "message": message,
                "data": data or {},
                "request_id": make_request_id(),
            }
        ),
        status_code,
    )
