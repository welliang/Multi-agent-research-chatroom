from pathlib import Path

from app.core.permission_guard import PermissionGuard
from app.extensions import db
from app.models.db_models import Workspace
from app.services.log_service import LogService


DEFAULT_IGNORES = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build"}


class WorkspaceService:
    @staticmethod
    def create(payload):
        guard = PermissionGuard()
        ok, code, message, path = guard.validate_workspace_root(payload["root_path"])
        if not ok:
            raise ValueError(f"{code}:{message}")
        workspace = Workspace(
            name=payload.get("name") or Path(path).name,
            root_path=str(path),
            permission_level=payload.get("permission_level", "file_read"),
            allow_write=bool(payload.get("allow_write", False)),
            allow_execute=bool(payload.get("allow_execute", False)),
            ignore_rules=payload.get("ignore_rules") or list(DEFAULT_IGNORES),
        )
        db.session.add(workspace)
        db.session.commit()
        LogService.log_event("workspace_create", "创建只读工作区", {"workspace_id": workspace.id, "name": workspace.name})
        return workspace

    @staticmethod
    def list_workspaces():
        return [row.public_dict() for row in Workspace.query.order_by(Workspace.created_at.desc()).all()]

    @staticmethod
    def file_tree(workspace_id, max_depth=4, max_nodes=300):
        workspace = Workspace.query.get_or_404(workspace_id)
        root = Path(workspace.root_path)
        ignores = set(workspace.ignore_rules or []) | DEFAULT_IGNORES
        count = 0

        def build(path: Path, depth: int):
            nonlocal count
            count += 1
            node = {
                "name": path.name,
                "relative_path": str(path.relative_to(root)).replace("\\", "/") if path != root else "",
                "type": "dir" if path.is_dir() else "file",
            }
            if path.is_dir() and depth < max_depth and count < max_nodes:
                children = []
                for child in sorted(path.iterdir(), key=lambda item: (not item.is_dir(), item.name.lower())):
                    if child.name in ignores or child.name.startswith("."):
                        continue
                    children.append(build(child, depth + 1))
                    if count >= max_nodes:
                        break
                node["children"] = children
            return node

        return build(root, 0)

    @staticmethod
    def read_file(workspace_id, relative_path):
        workspace = Workspace.query.get_or_404(workspace_id)
        ok, code, message, path = PermissionGuard().validate_workspace_read(workspace, relative_path)
        if not ok:
            raise ValueError(f"{code}:{message}")
        content = WorkspaceService._read_text(path)
        LogService.log_tool("workspace_read_file", {"workspace_id": workspace_id, "relative_path": relative_path}, f"读取 {len(content)} 字符")
        return {"content": content[:50000], "size": path.stat().st_size, "relative_path": relative_path}

    @staticmethod
    def _read_text(path: Path):
        for encoding in ("utf-8", "utf-8-sig", "gb18030", "latin-1"):
            try:
                return path.read_text(encoding=encoding)
            except UnicodeDecodeError:
                continue
        return path.read_text(errors="replace")
