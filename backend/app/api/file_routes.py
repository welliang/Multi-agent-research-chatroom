import mimetypes
from pathlib import Path

from flask import Blueprint, current_app, request, send_file

from app.extensions import db
from app.models.db_models import FileRecord
from app.services.file_service import FileService
from app.utils.error_utils import api_error, api_success


def _is_within_managed_dirs(path: Path) -> bool:
    try:
        resolved = path.resolve()
    except OSError:
        return False
    roots = []
    for key in ("UPLOAD_DIR", "OUTPUT_DIR", "WORKSPACE_BASE_DIR", "DATA_DIR"):
        try:
            roots.append(Path(current_app.config[key]).resolve())
        except Exception:
            continue
    return any(resolved == root or root in resolved.parents for root in roots)


file_bp = Blueprint("files", __name__)


@file_bp.get("")
@file_bp.get("/list")
def list_files():
    return api_success({"files": FileService.list_files(request.args.get("conversation_id"))})


@file_bp.post("/upload")
def upload_file():
    if "file" not in request.files:
        return api_error("VALIDATION_ERROR", "缺少上传文件")
    try:
        record = FileService.save_upload(
            request.files["file"],
            conversation_id=request.form.get("conversation_id") or None,
            workspace_id=request.form.get("workspace_id") or None,
        )
        return api_success(record.public_dict())
    except ValueError as error:
        return api_error(str(error), "文件类型暂不支持")


@file_bp.post("/parse")
def parse_file():
    payload = request.get_json(silent=True) or {}
    file_id = payload.get("file_id")
    if not file_id:
        return api_error("VALIDATION_ERROR", "file_id 不能为空")
    try:
        record = FileService.parse_file(file_id)
        return api_success(record.public_dict())
    except Exception:
        return api_error("FILE_PARSE_FAILED", "文件解析失败，请检查格式或编码")


@file_bp.get("/quality")
def file_quality():
    file_id = request.args.get("file_id")
    if not file_id:
        return api_error("VALIDATION_ERROR", "file_id is required")
    try:
        return api_success({"quality": FileService.quality(file_id)})
    except Exception:
        return api_error("FILE_QUALITY_FAILED", "file quality check failed")


@file_bp.get("/chunk")
def preview_chunk():
    chunk_id = request.args.get("chunk_id")
    if not chunk_id:
        return api_error("VALIDATION_ERROR", "chunk_id is required")
    try:
        return api_success(FileService.preview_chunk(chunk_id))
    except Exception:
        return api_error("FILE_CHUNK_PREVIEW_FAILED", "chunk preview failed")


@file_bp.get("/raw")
def raw_file():
    file_id = request.args.get("file_id")
    if not file_id:
        return api_error("VALIDATION_ERROR", "file_id is required")
    record = db.session.get(FileRecord, file_id)
    if not record:
        return api_error("FILE_NOT_FOUND", "file not found", status_code=404)
    path = Path(record.file_path)
    if not _is_within_managed_dirs(path):
        return api_error("FILE_PATH_NOT_ALLOWED", "file path not allowed", status_code=403)
    if not path.exists() or not path.is_file():
        return api_error("FILE_NOT_FOUND", "local file not found", status_code=404)
    mimetype = mimetypes.guess_type(record.file_name)[0] or "application/octet-stream"
    return send_file(
        path,
        mimetype=mimetype,
        download_name=record.file_name,
        as_attachment=False,
        conditional=True,
        max_age=3600,
    )


@file_bp.get("/preview")
def preview_file():
    file_id = request.args.get("file_id")
    if not file_id:
        return api_error("VALIDATION_ERROR", "file_id 不能为空")
    try:
        return api_success(
            FileService.preview(
                file_id,
                start_line=int(request.args.get("start_line", 1)),
                end_line=int(request.args.get("end_line", 120)),
            )
        )
    except Exception:
        return api_error("FILE_PARSE_FAILED", "文件解析失败，请检查格式或编码")
