from pathlib import Path

from app.core.permission_guard import PermissionGuard
from app.models.db_models import Workspace


def test_validate_workspace_read_rejects_escape(tmp_path: Path):
    workspace = Workspace(name="demo", root_path=str(tmp_path), permission_level="file_read")
    ok, code, _message, _path = PermissionGuard().validate_workspace_read(workspace, "../secret.txt")
    assert not ok
    assert code == "PATH_OUT_OF_WORKSPACE"
