from flask import Blueprint, request

from app.services.workspace_service import WorkspaceService
from app.utils.error_utils import api_error, api_success


workspace_bp = Blueprint("workspaces", __name__)


@workspace_bp.get("")
@workspace_bp.get("/list")
def list_workspaces():
    return api_success({"workspaces": WorkspaceService.list_workspaces()})


@workspace_bp.post("")
@workspace_bp.post("/create")
def create_workspace():
    payload = request.get_json(silent=True) or {}
    if not payload.get("root_path"):
        return api_error("VALIDATION_ERROR", "root_path 不能为空")
    try:
        workspace = WorkspaceService.create(payload)
        return api_success({"workspace_id": workspace.id, "workspace": workspace.public_dict()})
    except ValueError as error:
        code, _, message = str(error).partition(":")
        return api_error(code or "VALIDATION_ERROR", message or "工作区创建失败")


@workspace_bp.get("/file_tree")
def file_tree():
    workspace_id = request.args.get("workspace_id")
    if not workspace_id:
        return api_error("VALIDATION_ERROR", "workspace_id 不能为空")
    return api_success({"tree": WorkspaceService.file_tree(workspace_id)})


@workspace_bp.post("/read_file")
def read_file():
    payload = request.get_json(silent=True) or {}
    if not payload.get("workspace_id") or payload.get("relative_path") is None:
        return api_error("VALIDATION_ERROR", "workspace_id 和 relative_path 不能为空")
    try:
        return api_success(WorkspaceService.read_file(payload["workspace_id"], payload["relative_path"]))
    except ValueError as error:
        code, _, message = str(error).partition(":")
        return api_error(code or "FILE_PERMISSION_DENIED", message or "读取失败")
