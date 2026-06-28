from datetime import datetime, timezone
from pathlib import Path

from flask import current_app
from werkzeug.utils import secure_filename


class OutputService:
    @staticmethod
    def list_outputs(limit=100):
        root = OutputService._output_root()
        files = [path for path in root.rglob("*") if path.is_file()]
        files.sort(key=lambda path: path.stat().st_mtime, reverse=True)
        return [OutputService._public_dict(path, root) for path in files[: int(limit)]]

    @staticmethod
    def save_text_output(file_name: str, content: str):
        root = OutputService._output_root()
        safe_name = secure_filename(file_name) or "output.md"
        if "." not in safe_name:
            safe_name = f"{safe_name}.md"
        target = OutputService._unique_path(root / safe_name)
        target.write_text(content or "", encoding="utf-8")
        return OutputService._public_dict(target, root)

    @staticmethod
    def save_binary_output(file_name: str, content: bytes):
        root = OutputService._output_root()
        safe_name = secure_filename(file_name) or "output.bin"
        target = OutputService._unique_path(root / safe_name)
        target.write_bytes(content or b"")
        return OutputService._public_dict(target, root)

    @staticmethod
    def resolve_output(relative_path: str) -> Path:
        if not relative_path:
            raise ValueError("OUTPUT_PATH_REQUIRED")
        root = OutputService._output_root()
        target = (root / relative_path).resolve()
        if target != root and root not in target.parents:
            raise ValueError("OUTPUT_PATH_NOT_ALLOWED")
        if not target.is_file():
            raise FileNotFoundError(relative_path)
        return target

    @staticmethod
    def _output_root() -> Path:
        root = Path(current_app.config["OUTPUT_DIR"]).resolve()
        root.mkdir(parents=True, exist_ok=True)
        return root

    @staticmethod
    def _unique_path(target: Path) -> Path:
        if not target.exists():
            return target
        stem = target.stem
        suffix = target.suffix
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        candidate = target.with_name(f"{stem}_{timestamp}{suffix}")
        counter = 2
        while candidate.exists():
            candidate = target.with_name(f"{stem}_{timestamp}_{counter}{suffix}")
            counter += 1
        return candidate

    @staticmethod
    def _public_dict(path: Path, root: Path):
        stat = path.stat()
        relative_path = path.relative_to(root).as_posix()
        return {
            "output_id": relative_path,
            "file_name": path.name,
            "relative_path": relative_path,
            "file_type": path.suffix.lower().lstrip(".") or "file",
            "file_size": stat.st_size,
            "created_at": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(),
        }
