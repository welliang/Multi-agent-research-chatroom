from pathlib import Path

from app.models.db_models import ModelConfig, Workspace
from app.utils.path_utils import is_sensitive_path, resolve_inside


class PermissionGuard:
    ORDER = ["chat_only", "file_read", "file_write", "controlled_execute", "admin"]

    def validate_model_call(self, model: ModelConfig):
        if model is None:
            return False, "MODEL_NOT_FOUND", "模型未接入"
        if not model.enabled:
            return False, "MODEL_NOT_ENABLED", "模型当前未启用"
        if not model.base_url.startswith("mock://") and not model.encrypted_api_key:
            return False, "MODEL_KEY_MISSING", "模型缺少 API Key，未发起真实请求"
        return True, "OK", "success"

    def validate_workspace_read(self, workspace: Workspace, relative_path: str):
        if workspace is None:
            return False, "NOT_FOUND", "工作区不存在或未启用", None
        if workspace.status and workspace.status != "active":
            return False, "NOT_FOUND", "工作区不存在或未启用", None
        if self._rank(workspace.permission_level) < self._rank("file_read"):
            return False, "FILE_PERMISSION_DENIED", "当前工作区不允许读取文件", None
        try:
            path = resolve_inside(workspace.root_path, relative_path)
        except ValueError:
            return False, "PATH_OUT_OF_WORKSPACE", "禁止访问授权目录之外的路径", None
        if is_sensitive_path(path):
            return False, "FILE_PERMISSION_DENIED", "禁止读取敏感文件", None
        if not path.exists() or not path.is_file():
            return False, "FILE_NOT_FOUND", "文件不存在", None
        return True, "OK", "success", path

    def validate_workspace_root(self, root_path: str):
        path = Path(root_path).expanduser().resolve()
        if not path.exists() or not path.is_dir():
            return False, "NOT_FOUND", "工作区路径不存在或不是目录", None
        if is_sensitive_path(path):
            return False, "FILE_PERMISSION_DENIED", "不能将敏感目录作为工作区", None
        return True, "OK", "success", path

    def _rank(self, permission: str) -> int:
        try:
            return self.ORDER.index(permission)
        except ValueError:
            return 0
