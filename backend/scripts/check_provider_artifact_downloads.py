"""Smoke-test provider artifact downloads with real API keys when available.

Usage:
  $env:OPENAI_API_KEY="..."
  python backend/scripts/check_provider_artifact_downloads.py

The script never treats missing credentials as success. Missing keys are reported
as "skipped"; HTTP failures are reported as "failed".
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT_DIR = ROOT / "backend" / "data" / "outputs" / "provider_checks"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    parser.add_argument("--providers", default="openai,anthropic")
    args = parser.parse_args()

    output_dir = Path(args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    providers = [item.strip().lower() for item in args.providers.split(",") if item.strip()]
    results = []
    if "openai" in providers:
        results.append(check_openai(output_dir))
    if "anthropic" in providers:
        results.append(check_anthropic(output_dir))

    summary_path = output_dir / f"artifact_check_{timestamp()}.json"
    summary_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"summary": str(summary_path), "results": results}, ensure_ascii=False, indent=2))
    return 0 if all(item["status"] in {"passed", "skipped"} for item in results) else 1


def check_openai(output_dir: Path) -> dict[str, Any]:
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        return skipped("openai", "OPENAI_API_KEY is not set")

    base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = os.getenv("OPENAI_ARTIFACT_MODEL", "gpt-4.1")
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    payload = {
        "model": model,
        "tools": [{"type": "code_interpreter", "container": {"type": "auto"}}],
        "input": (
            "Create a tiny UTF-8 text file named artifact_check.txt containing exactly "
            "'provider artifact download ok', then return the created file reference."
        ),
        "max_output_tokens": 1024,
    }

    try:
        response = requests.post(f"{base_url}/responses", headers=headers, json=payload, timeout=120)
        data = response.json()
        if not response.ok:
            return failed("openai", f"response HTTP {response.status_code}", data)

        references = find_file_references(data)
        for reference in references:
            file_id = reference.get("file_id")
            container_id = reference.get("container_id")
            downloaded = try_openai_download(base_url, headers, file_id, container_id)
            if downloaded:
                file_name = reference.get("file_name") or f"{file_id}.bin"
                path = unique_path(output_dir / safe_name(file_name))
                path.write_bytes(downloaded)
                return passed("openai", str(path), {"file_id": file_id, "container_id": container_id})
        return failed("openai", "No downloadable file reference found", {"references": references, "response_id": data.get("id")})
    except Exception as error:
        return failed("openai", str(error), {})


def check_anthropic(output_dir: Path) -> dict[str, Any]:
    api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if not api_key:
        return skipped("anthropic", "ANTHROPIC_API_KEY is not set")

    base_url = os.getenv("ANTHROPIC_BASE_URL", "https://api.anthropic.com/v1").rstrip("/")
    model = os.getenv("ANTHROPIC_ARTIFACT_MODEL", "claude-sonnet-4-5")
    headers = {
        "Content-Type": "application/json",
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
        "anthropic-beta": os.getenv("ANTHROPIC_CODE_EXECUTION_BETA", "code-execution-2025-05-22"),
    }
    payload = {
        "model": model,
        "max_tokens": 1024,
        "tools": [{"type": "code_execution_20250522", "name": "code_execution"}],
        "messages": [
            {
                "role": "user",
                "content": (
                    "Create a tiny UTF-8 text file named artifact_check.txt containing exactly "
                    "'provider artifact download ok', then return the created file reference."
                ),
            }
        ],
    }

    try:
        response = requests.post(f"{base_url}/messages", headers=headers, json=payload, timeout=120)
        data = response.json()
        if not response.ok:
            return failed("anthropic", f"response HTTP {response.status_code}", data)

        references = find_file_references(data)
        for reference in references:
            file_id = reference.get("file_id")
            downloaded = try_anthropic_download(base_url, headers, file_id)
            if downloaded:
                file_name = reference.get("file_name") or f"{file_id}.bin"
                path = unique_path(output_dir / safe_name(file_name))
                path.write_bytes(downloaded)
                return passed("anthropic", str(path), {"file_id": file_id})
        return failed("anthropic", "No downloadable file reference found", {"references": references, "response_id": data.get("id")})
    except Exception as error:
        return failed("anthropic", str(error), {})


def try_openai_download(base_url: str, headers: dict[str, str], file_id: str | None, container_id: str | None) -> bytes | None:
    if not file_id:
        return None
    urls = []
    if container_id:
        urls.append(f"{base_url}/containers/{container_id}/files/{file_id}/content")
    urls.append(f"{base_url}/files/{file_id}/content")
    for url in urls:
        response = requests.get(url, headers=headers, timeout=60)
        if response.ok and response.content:
            return response.content
    return None


def try_anthropic_download(base_url: str, headers: dict[str, str], file_id: str | None) -> bytes | None:
    if not file_id:
        return None
    for url in (f"{base_url}/files/{file_id}/content", f"{base_url}/files/{file_id}"):
        response = requests.get(url, headers=headers, timeout=60)
        if response.ok and response.content:
            return response.content
    return None


def find_file_references(value: Any) -> list[dict[str, Any]]:
    references: list[dict[str, Any]] = []

    def walk(node: Any, context: dict[str, Any] | None = None) -> None:
        context = dict(context or {})
        if isinstance(node, dict):
            next_context = dict(context)
            for key in ("container_id", "containerId"):
                if node.get(key):
                    next_context["container_id"] = node[key]
            file_id = node.get("file_id") or node.get("fileId")
            if file_id:
                references.append(
                    {
                        "file_id": file_id,
                        "container_id": next_context.get("container_id"),
                        "file_name": node.get("file_name") or node.get("filename") or node.get("name"),
                    }
                )
            for child in node.values():
                walk(child, next_context)
        elif isinstance(node, list):
            for child in node:
                walk(child, context)

    walk(value)
    return references


def safe_name(value: str) -> str:
    return "".join(char if char.isalnum() or char in ".-_" else "_" for char in value) or "artifact.bin"


def unique_path(path: Path) -> Path:
    if not path.exists():
        return path
    stem = path.stem
    suffix = path.suffix
    for index in range(2, 1000):
        candidate = path.with_name(f"{stem}_{index}{suffix}")
        if not candidate.exists():
            return candidate
    raise RuntimeError(f"Could not allocate unique output path for {path}")


def timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


def skipped(provider: str, reason: str) -> dict[str, Any]:
    return {"provider": provider, "status": "skipped", "reason": reason}


def passed(provider: str, path: str, detail: dict[str, Any]) -> dict[str, Any]:
    return {"provider": provider, "status": "passed", "downloaded_path": path, "detail": detail}


def failed(provider: str, reason: str, detail: dict[str, Any]) -> dict[str, Any]:
    return {"provider": provider, "status": "failed", "reason": reason, "detail": detail}


if __name__ == "__main__":
    raise SystemExit(main())
