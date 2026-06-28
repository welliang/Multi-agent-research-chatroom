from pathlib import Path


SENSITIVE_NAMES = {
    ".env",
    "id_rsa",
    "id_dsa",
    "id_ecdsa",
    "id_ed25519",
    "known_hosts",
    "credentials",
    "passwd",
    "shadow",
}


SENSITIVE_SUFFIXES = {".pem", ".key", ".p12", ".pfx", ".sqlite", ".db"}


def resolve_inside(root_path: str, relative_path: str | None = None) -> Path:
    root = Path(root_path).expanduser().resolve()
    candidate = root if relative_path in (None, "") else (root / relative_path).resolve()
    if candidate != root and root not in candidate.parents:
        raise ValueError("PATH_OUT_OF_WORKSPACE")
    return candidate


def is_sensitive_path(path: Path) -> bool:
    parts = {part.lower() for part in path.parts}
    if parts.intersection(SENSITIVE_NAMES):
        return True
    return path.suffix.lower() in SENSITIVE_SUFFIXES
