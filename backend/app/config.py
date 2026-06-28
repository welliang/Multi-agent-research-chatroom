import os
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parents[1]


class Config:
    APP_NAME = "多模型AI科研聊天室"
    APP_ENV = os.getenv("APP_ENV", "development")
    BACKEND_HOST = os.getenv("BACKEND_HOST", "127.0.0.1")
    BACKEND_PORT = int(os.getenv("BACKEND_PORT", "5000"))
    # Restrict CORS to the local dev frontend by default. Override with a
    # comma-separated list (or "*") via FRONTEND_ORIGIN for other deployments.
    FRONTEND_ORIGIN = os.getenv("FRONTEND_ORIGIN", "http://127.0.0.1:5173,http://localhost:5173")
    # Shared bearer/header token required for /api/* when the backend is bound to
    # a non-loopback address. Empty = only loopback access is allowed.
    API_AUTH_TOKEN = os.getenv("API_AUTH_TOKEN", "")

    DATA_DIR = Path(os.getenv("DATA_DIR", BASE_DIR / "data"))
    CONFIG_DIR = Path(os.getenv("CONFIG_DIR", BASE_DIR / "config"))
    MODEL_CONFIG_PATH = Path(os.getenv("MODEL_CONFIG_PATH", CONFIG_DIR / "model_configs.json"))
    # Single local file holding every API key (providers + embedding + tokens).
    # Local-first: keys here are plaintext by design; the file is gitignored.
    API_KEYS_PATH = Path(os.getenv("API_KEYS_PATH", CONFIG_DIR / "api_keys.json"))
    DATABASE_PATH = DATA_DIR / "app.db"
    SQLALCHEMY_DATABASE_URI = f"sqlite:///{DATABASE_PATH.as_posix()}"
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    UPLOAD_DIR = DATA_DIR / "uploads"
    OUTPUT_DIR = DATA_DIR / "outputs"
    LOG_DIR = DATA_DIR / "logs"
    WORKSPACE_BASE_DIR = DATA_DIR / "workspaces"

    MAX_UPLOAD_SIZE_MB = int(os.getenv("MAX_UPLOAD_SIZE_MB", "50"))
    MAX_CONTENT_LENGTH = MAX_UPLOAD_SIZE_MB * 1024 * 1024
    MAX_CONTEXT_CHARS = int(os.getenv("MAX_CONTEXT_CHARS", "50000"))
    MAX_FILE_CONTEXT_CHARS = int(os.getenv("MAX_FILE_CONTEXT_CHARS", "24000"))
    FILE_CHUNK_CHARS = int(os.getenv("FILE_CHUNK_CHARS", "2400"))
    FILE_CHUNK_OVERLAP = int(os.getenv("FILE_CHUNK_OVERLAP", "260"))
    PDF_OCR_MAX_PAGES = int(os.getenv("PDF_OCR_MAX_PAGES", "8"))
    PDF_OCR_LANGS = tuple(item.strip() for item in os.getenv("PDF_OCR_LANGS", "chi_sim+eng,eng").split(",") if item.strip())
    PDF_OCR_MIN_CHARS_PER_PAGE = int(os.getenv("PDF_OCR_MIN_CHARS_PER_PAGE", "140"))
    PDF_OCR_RENDER_SCALE = float(os.getenv("PDF_OCR_RENDER_SCALE", "2.0"))
    DEFAULT_TIMEOUT_SECONDS = int(os.getenv("DEFAULT_TIMEOUT_SECONDS", "120"))

    ENABLE_TOOL_CALL = os.getenv("ENABLE_TOOL_CALL", "true").lower() == "true"
    ENABLE_PYTHON_RUNNER = os.getenv("ENABLE_PYTHON_RUNNER", "false").lower() == "true"
    ENABLE_SHELL_RUNNER = False
    ENABLE_AUTO_COMMENT = os.getenv("ENABLE_AUTO_COMMENT", "false").lower() == "true"
    ENABLE_DEMO_MODE = os.getenv("ENABLE_DEMO_MODE", "false").lower() == "true"
    ENABLE_HERMES_RUNTIME = os.getenv("ENABLE_HERMES_RUNTIME", "true").lower() == "true"
    HERMES_AGENT_SOURCE = os.getenv("HERMES_AGENT_SOURCE", str(BASE_DIR.parent.parent / "_external" / "hermes-agent"))
    HERMES_HOME_DIR = Path(os.getenv("HERMES_HOME_DIR", DATA_DIR / "hermes_home"))
    HERMES_SIDECAR_URL = os.getenv("HERMES_SIDECAR_URL", "")
    HERMES_SIDECAR_API_KEY = os.getenv("HERMES_SIDECAR_API_KEY", "")
    HERMES_REMOTE_API_URL = os.getenv("HERMES_REMOTE_API_URL", "")
    HERMES_REMOTE_API_KEY = os.getenv("HERMES_REMOTE_API_KEY", "")
    HERMES_REMOTE_MODEL = os.getenv("HERMES_REMOTE_MODEL", "hermes-agent")
    HERMES_MAX_ITERATIONS = int(os.getenv("HERMES_MAX_ITERATIONS", "30"))
    HERMES_ENABLED_TOOLSETS = os.getenv("HERMES_ENABLED_TOOLSETS", "research")
    HERMES_DISABLED_TOOLSETS = os.getenv("HERMES_DISABLED_TOOLSETS", "")
    HERMES_SKIP_MEMORY = os.getenv("HERMES_SKIP_MEMORY", "false").lower() == "true"
    HERMES_FALLBACK_TO_LEGACY = os.getenv("HERMES_FALLBACK_TO_LEGACY", "true").lower() == "true"
    HERMES_DEBUG = os.getenv("HERMES_DEBUG", "false").lower() == "true"

    # --- Memory / context (LLM-MAS three-tier memory) ---
    # Turns whose cumulative tokens fit in this buffer stay verbatim; everything
    # older is progressively compressed into the rolling summary (summary-buffer).
    MEMORY_BUFFER_TOKENS = int(os.getenv("MEMORY_BUFFER_TOKENS", "1500"))
    # Don't bother summarizing until at least this many new tokens have aged out
    # of the buffer (batches the summarizer calls).
    MEMORY_MIN_SUMMARIZE_TOKENS = int(os.getenv("MEMORY_MIN_SUMMARIZE_TOKENS", "800"))
    MEMORY_SUMMARY_MAX_TOKENS = int(os.getenv("MEMORY_SUMMARY_MAX_TOKENS", "1200"))
    ENABLE_LLM_MEMORY_SUMMARY = os.getenv("ENABLE_LLM_MEMORY_SUMMARY", "true").lower() == "true"
    # Long-term retrieval: pull the most relevant older turns/file-chunks for the
    # current question. Uses embeddings when configured, else a lexical fallback.
    ENABLE_RETRIEVAL_MEMORY = os.getenv("ENABLE_RETRIEVAL_MEMORY", "true").lower() == "true"
    RETRIEVAL_TOP_K = int(os.getenv("RETRIEVAL_TOP_K", "6"))
    RETRIEVAL_CANDIDATE_LIMIT = int(os.getenv("RETRIEVAL_CANDIDATE_LIMIT", "60"))
    EMBEDDING_BASE_URL = os.getenv("EMBEDDING_BASE_URL", "")
    EMBEDDING_API_KEY = os.getenv("EMBEDDING_API_KEY", "")
    EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "")
    # Per-input character cap (embedding models have input-token limits; long
    # discussion turns must be trimmed) and per-request batch size.
    EMBEDDING_MAX_INPUT_CHARS = int(os.getenv("EMBEDDING_MAX_INPUT_CHARS", "1600"))
    EMBEDDING_BATCH_SIZE = int(os.getenv("EMBEDDING_BATCH_SIZE", "16"))

    DEFAULT_PERMISSION_LEVEL = os.getenv("DEFAULT_PERMISSION_LEVEL", "file_read")
    API_KEY_ENCRYPTION_SECRET = os.getenv("API_KEY_ENCRYPTION_SECRET", "local-dev-secret")


LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1", ""}


def is_loopback_host(host: str | None) -> bool:
    return str(host or "").strip().lower() in LOOPBACK_HOSTS

    ALLOWED_FILE_TYPES = {
        ".pdf",
        ".doc",
        ".docx",
        ".docm",
        ".dot",
        ".dotx",
        ".dotm",
        ".odt",
        ".rtf",
        ".epub",
        ".mobi",
        ".pages",
        ".ppt",
        ".pptx",
        ".pptm",
        ".pps",
        ".ppsx",
        ".ppsm",
        ".pot",
        ".potx",
        ".potm",
        ".odp",
        ".key",
        ".md",
        ".markdown",
        ".rst",
        ".txt",
        ".text",
        ".log",
        ".csv",
        ".tsv",
        ".xlsx",
        ".xlsm",
        ".xlsb",
        ".xls",
        ".xltx",
        ".xltm",
        ".ods",
        ".numbers",
        ".json",
        ".jsonl",
        ".ndjson",
        ".yaml",
        ".yml",
        ".toml",
        ".ini",
        ".cfg",
        ".conf",
        ".xml",
        ".html",
        ".htm",
        ".srt",
        ".vtt",
        ".bib",
        ".ipynb",
        ".fa",
        ".fasta",
        ".py",
        ".js",
        ".jsx",
        ".ts",
        ".tsx",
        ".css",
        ".scss",
        ".less",
        ".tex",
        ".sql",
        ".sh",
        ".bash",
        ".zsh",
        ".ps1",
        ".bat",
        ".c",
        ".cc",
        ".cpp",
        ".cxx",
        ".h",
        ".hpp",
        ".java",
        ".go",
        ".rs",
        ".php",
        ".rb",
        ".swift",
        ".kt",
        ".kts",
        ".scala",
        ".r",
        ".m",
        ".jl",
        ".lua",
        ".pl",
        ".dart",
        ".vue",
        ".svelte",
        ".astro",
        ".dockerfile",
        ".png",
        ".jpg",
        ".jpeg",
        ".webp",
        ".gif",
        ".bmp",
        ".tif",
        ".tiff",
        ".svg",
        ".mp3",
        ".wav",
        ".m4a",
        ".aac",
        ".flac",
        ".ogg",
        ".opus",
        ".mp4",
        ".mov",
        ".mkv",
        ".webm",
        ".avi",
        ".wmv",
        ".flv",
        ".mpg",
        ".mpeg",
        ".zip",
        ".tar",
        ".gz",
        ".tgz",
        ".7z",
        ".rar",
        ".parquet",
        ".feather",
        ".npy",
        ".npz",
        ".mat",
        ".h5",
        ".hdf5",
        ".pkl",
        ".pickle",
        ".sqlite",
        ".db",
        ".sav",
        ".dta",
        ".sas7bdat",
    }


def ensure_directories(config):
    for key in ("DATA_DIR", "CONFIG_DIR", "UPLOAD_DIR", "OUTPUT_DIR", "LOG_DIR", "WORKSPACE_BASE_DIR", "HERMES_HOME_DIR"):
        Path(config[key]).mkdir(parents=True, exist_ok=True)
