import base64
import json
import mimetypes
import re
from datetime import datetime, timezone
from pathlib import Path

import requests

from app.models.db_models import FileRecord
from app.services.model_capability_service import ModelCapabilityService
from app.services.output_service import OutputService


class ProviderAssetAdapter:
    MAX_NATIVE_INLINE_BYTES = 8 * 1024 * 1024
    IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "gif"}
    OUTPUT_ARTIFACT_EXTENSIONS = {
        "csv",
        "doc",
        "docx",
        "html",
        "ipynb",
        "json",
        "md",
        "pdf",
        "png",
        "jpg",
        "jpeg",
        "webp",
        "gif",
        "ppt",
        "pptx",
        "py",
        "txt",
        "xls",
        "xlsx",
        "zip",
    }
    ANTHROPIC_DOCUMENT_EXTENSIONS = {"pdf"}
    GEMINI_INLINE_FILE_EXTENSIONS = {"pdf", "txt", "md", "csv", "json", "png", "jpg", "jpeg", "webp", "mp3", "wav", "m4a", "mp4", "mov", "webm"}
    OPENAI_INPUT_FILE_EXTENSIONS = {"pdf", "txt", "md", "csv", "json", "docx", "pptx"}
    MIME_FALLBACKS = {
        "csv": "text/csv",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "gif": "image/gif",
        "jpeg": "image/jpeg",
        "jpg": "image/jpeg",
        "json": "application/json",
        "m4a": "audio/mp4",
        "md": "text/markdown",
        "mov": "video/quicktime",
        "mp3": "audio/mpeg",
        "mp4": "video/mp4",
        "pdf": "application/pdf",
        "png": "image/png",
        "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "txt": "text/plain",
        "wav": "audio/wav",
        "webm": "video/webm",
        "webp": "image/webp",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "zip": "application/zip",
    }

    @staticmethod
    def build_file_delivery_plan(model_config, file_ids):
        capability = ModelCapabilityService.capability_for_model(model_config)
        rows = ProviderAssetAdapter._records_for_ids(file_ids)
        direct_extensions = set(capability["input"].get("direct_extensions") or [])
        native_file_api = bool(capability["input"].get("native_file_api"))
        items = []
        for row in rows:
            file_type = (row.file_type or Path(row.file_name).suffix.lstrip(".")).lower()
            if native_file_api and file_type in direct_extensions:
                strategy = "native_candidate"
                reason = (
                    "Model capability matrix allows provider-native file or multimodal input; "
                    "local context remains available as fallback."
                )
            elif row.parsed_status == "done":
                strategy = "local_context"
                reason = "File was parsed locally and will be sent as text context."
            else:
                strategy = "manifest_context"
                reason = "File will be represented by a local attachment manifest or parse result."
            items.append(
                {
                    "file_id": row.id,
                    "file_name": row.file_name,
                    "file_type": file_type,
                    "file_size": row.file_size,
                    "strategy": strategy,
                    "reason": reason,
                }
            )
        return {
            "provider_family": capability["provider_family"],
            "native_file_api": native_file_api,
            "native_file_strategy": capability["input"].get("native_file_strategy"),
            "items": items,
            "summary": ProviderAssetAdapter._plan_summary(items),
        }

    @staticmethod
    def build_native_responses_input(model_config, file_ids):
        return ProviderAssetAdapter.build_native_model_input(model_config, file_ids)

    @staticmethod
    def build_native_model_input(model_config, file_ids):
        plan = ProviderAssetAdapter.build_file_delivery_plan(model_config, file_ids)
        provider = (model_config.provider or "").lower()
        if not file_ids or not plan["native_file_api"] or not ProviderAssetAdapter._supports_native_payload(provider):
            return {"content_blocks": [], "plan": plan}

        family = plan["provider_family"]
        rows_by_id = {row.id: row for row in ProviderAssetAdapter._records_for_ids(file_ids)}
        content_blocks = []
        for item in plan["items"]:
            if item["strategy"] != "native_candidate":
                continue
            row = rows_by_id.get(item["file_id"])
            block = ProviderAssetAdapter._native_content_block_for_record(row, family, provider, item["file_type"])
            if block:
                content_blocks.append(block)
                item["strategy"] = "native_attached"
                item["native_block_type"] = block["type"]
                item["reason"] = (
                    "Attached to the provider-native Responses payload; "
                    "local text context is still included as fallback."
                )
            else:
                item["strategy"] = "local_context" if row and row.parsed_status == "done" else "manifest_context"
                item["reason"] = (
                    "Provider-native attachment could not be prepared safely, "
                    "so the local context fallback will be used."
                )
        plan["summary"] = ProviderAssetAdapter._plan_summary(plan["items"])
        return {"content_blocks": content_blocks, "plan": plan}

    @staticmethod
    def ingest_inline_artifacts(raw_response, model_config=None, api_key=None):
        artifacts = ProviderAssetAdapter.extract_inline_artifacts(raw_response)
        saved = []
        seen = set()
        for artifact in artifacts:
            data_key = artifact.get("url") or artifact.get("data_url") or artifact.get("data") or ""
            key = (
                artifact.get("kind"),
                artifact.get("file_name"),
                json.dumps(data_key, ensure_ascii=False, sort_keys=True)[:160] if isinstance(data_key, (dict, list)) else str(data_key)[:160],
            )
            if key in seen:
                continue
            seen.add(key)
            try:
                if artifact["kind"] == "base64":
                    saved.append(OutputService.save_binary_output(artifact["file_name"], base64.b64decode(artifact["data"])))
                elif artifact["kind"] == "text":
                    saved.append(OutputService.save_text_output(artifact["file_name"], artifact["data"]))
                elif artifact["kind"] == "data_url":
                    saved.append(OutputService.save_binary_output(artifact["file_name"], ProviderAssetAdapter._decode_data_url(artifact["data_url"])["data"]))
                elif artifact["kind"] == "url":
                    saved.append(ProviderAssetAdapter._save_url_artifact(artifact, model_config, api_key))
                elif artifact["kind"] == "reference":
                    saved.append(OutputService.save_text_output(artifact["file_name"], json.dumps(artifact["data"], ensure_ascii=False, indent=2)))
            except Exception as error:
                saved.append(
                    OutputService.save_text_output(
                        f"{artifact.get('file_name') or 'artifact'}.download-error.json",
                        json.dumps({"artifact": artifact, "error": str(error)}, ensure_ascii=False, indent=2),
                    )
                )
        return saved

    @staticmethod
    def ingest_markdown_artifacts(content: str):
        if not content:
            return {"content": content or "", "outputs": []}
        saved = []
        replacements = {}
        for match in ProviderAssetAdapter._markdown_link_matches(content):
            url = match["url"]
            if url in replacements or url.startswith("/api/"):
                continue
            try:
                if url.startswith("data:"):
                    decoded = ProviderAssetAdapter._decode_data_url(url)
                    file_name = ProviderAssetAdapter._safe_artifact_name(match["label"], decoded["mime_type"])
                    output = OutputService.save_binary_output(file_name, decoded["data"])
                elif ProviderAssetAdapter._looks_like_artifact_url(url):
                    output = ProviderAssetAdapter._save_public_url_artifact(url, match["label"])
                else:
                    continue
                saved.append(output)
                replacements[url] = f"/api/v1/tools/outputs/download?path={output['relative_path']}"
            except Exception:
                continue
        normalized = content
        for source_url, local_url in replacements.items():
            normalized = normalized.replace(source_url, local_url)
        return {"content": normalized, "outputs": saved}

    @staticmethod
    def ingest_markdown_image_artifacts(content: str):
        return ProviderAssetAdapter.ingest_markdown_artifacts(content)

    @staticmethod
    def extract_inline_artifacts(raw_response):
        artifacts = []
        ProviderAssetAdapter._walk_artifacts(raw_response, artifacts)
        return artifacts

    @staticmethod
    def _walk_artifacts(value, artifacts):
        if isinstance(value, dict):
            file_name = value.get("file_name") or value.get("filename") or value.get("name")
            b64_data = value.get("b64_json") or value.get("base64") or value.get("data_base64")
            if isinstance(b64_data, str) and ProviderAssetAdapter._looks_like_base64(b64_data):
                artifacts.append(
                    {
                        "kind": "base64",
                        "file_name": ProviderAssetAdapter._safe_artifact_name(
                            file_name, value.get("mime_type") or value.get("mimeType")
                        ),
                        "data": b64_data,
                    }
                )
                return
            data_url = value.get("data_url") or value.get("file_data") or value.get("image_url")
            if isinstance(data_url, str) and data_url.startswith("data:"):
                decoded = ProviderAssetAdapter._decode_data_url(data_url)
                artifacts.append(
                    {
                        "kind": "data_url",
                        "file_name": ProviderAssetAdapter._safe_artifact_name(file_name, decoded["mime_type"]),
                        "data_url": data_url,
                    }
                )
                return
            text_data = value.get("text") or value.get("content")
            if file_name and isinstance(text_data, str):
                artifacts.append({"kind": "text", "file_name": str(file_name), "data": text_data})
                return
            url = value.get("download_url") or value.get("downloadUrl") or value.get("url") or value.get("href")
            if isinstance(url, str) and url.startswith(("http://", "https://")) and (file_name or ProviderAssetAdapter._looks_like_artifact_url(url)):
                artifacts.append(
                    {
                        "kind": "url",
                        "file_name": str(file_name or ProviderAssetAdapter._file_name_from_url(url)),
                        "url": url,
                    }
                )
                return
            file_id = value.get("file_id") or value.get("fileId") or value.get("id")
            if file_name and isinstance(file_id, str) and any(key in value for key in ("file_id", "fileId", "download_url", "mime_type", "mimeType")):
                artifacts.append(
                    {
                        "kind": "reference",
                        "file_name": ProviderAssetAdapter._safe_artifact_name(file_name, "application/json"),
                        "data": {
                            "file_id": file_id,
                            "provider_reference": value,
                            "note": "The provider returned a file reference but no directly downloadable payload.",
                        },
                    }
                )
                return
            for child in value.values():
                ProviderAssetAdapter._walk_artifacts(child, artifacts)
        elif isinstance(value, list):
            for child in value:
                ProviderAssetAdapter._walk_artifacts(child, artifacts)
        elif isinstance(value, str) and value.startswith("data:"):
            decoded = ProviderAssetAdapter._decode_data_url(value)
            artifacts.append(
                {
                    "kind": "data_url",
                    "file_name": ProviderAssetAdapter._safe_artifact_name(None, decoded["mime_type"]),
                    "data_url": value,
                }
            )

    @staticmethod
    def _markdown_link_matches(content: str):
        matches = []
        pattern = re.compile(r"(!?)\[([^\]]*)\]\(((?:https?://|data:)[^) \t\r\n]+)(?:\s+['\"][^'\"]*['\"])?\)")
        for match in pattern.finditer(content or ""):
            matches.append({"is_image": bool(match.group(1)), "label": match.group(2) or "model-artifact", "url": match.group(3)})
        return matches

    @staticmethod
    def _markdown_image_matches(content: str):
        return [
            {"alt": match["label"], "url": match["url"]}
            for match in ProviderAssetAdapter._markdown_link_matches(content)
            if match["is_image"]
        ]

    @staticmethod
    def _save_public_image_url(url: str, alt_text: str):
        output = ProviderAssetAdapter._save_public_url_artifact(url, alt_text, image_only=True)
        if output["file_type"] not in ProviderAssetAdapter.IMAGE_EXTENSIONS:
            raise ValueError("Downloaded artifact is not an image.")
        return output

    @staticmethod
    def _save_public_url_artifact(url: str, label: str, image_only=False):
        response = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=60)
        response.raise_for_status()
        content_type = response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
        if image_only and not content_type.startswith("image/"):
            raise ValueError(f"URL did not return an image: {content_type}")
        suffix = ProviderAssetAdapter._suffix_for_artifact(content_type, url)
        if not suffix:
            raise ValueError(f"URL did not look like a downloadable artifact: {url}")
        safe_alt = re.sub(r"[^a-zA-Z0-9\u4e00-\u9fff_.-]+", "-", label or "").strip("-")[:64]
        if not safe_alt or "." not in safe_alt:
            safe_alt = f"{safe_alt or ProviderAssetAdapter._file_name_from_url(url) or 'model-artifact'}{suffix}"
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        stem = Path(safe_alt).stem or "model-artifact"
        final_suffix = Path(safe_alt).suffix or suffix
        return OutputService.save_binary_output(f"{stem}_{timestamp}{final_suffix}", response.content)

    @staticmethod
    def _safe_artifact_name(file_name, mime_type=None):
        if file_name:
            return str(file_name)
        suffix = {
            "application/json": ".json",
            "image/png": ".png",
            "image/jpeg": ".jpg",
            "image/webp": ".webp",
            "application/msword": ".doc",
            "application/vnd.ms-excel": ".xls",
            "application/vnd.ms-powerpoint": ".ppt",
            "application/vnd.openxmlformats-officedocument.presentationml.presentation": ".pptx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
            "application/pdf": ".pdf",
            "application/zip": ".zip",
            "text/csv": ".csv",
            "text/html": ".html",
            "text/markdown": ".md",
            "text/plain": ".txt",
        }.get(str(mime_type or "").lower(), ".bin")
        return f"model_artifact{suffix}"

    @staticmethod
    def _decode_data_url(data_url: str):
        match = re.match(r"^data:([^;,]+)?(;base64)?,(.*)$", data_url or "", flags=re.DOTALL)
        if not match:
            raise ValueError("Invalid data URL")
        mime_type = (match.group(1) or "application/octet-stream").lower()
        payload = match.group(3) or ""
        if match.group(2):
            data = base64.b64decode(re.sub(r"\s+", "", payload))
        else:
            from urllib.parse import unquote_to_bytes

            data = unquote_to_bytes(payload)
        return {"mime_type": mime_type, "data": data}

    @staticmethod
    def _looks_like_artifact_url(url: str):
        suffix = Path((url or "").split("?", 1)[0]).suffix.lower().lstrip(".")
        return suffix in ProviderAssetAdapter.OUTPUT_ARTIFACT_EXTENSIONS

    @staticmethod
    def _file_name_from_url(url: str):
        name = Path((url or "").split("?", 1)[0]).name
        return name or "model_artifact.bin"

    @staticmethod
    def _suffix_for_artifact(content_type: str, url: str):
        suffix = mimetypes.guess_extension(content_type or "")
        if suffix == ".jpe":
            suffix = ".jpg"
        if suffix and suffix.lstrip(".").lower() in ProviderAssetAdapter.OUTPUT_ARTIFACT_EXTENSIONS:
            return suffix
        url_suffix = Path((url or "").split("?", 1)[0]).suffix.lower()
        if url_suffix.lstrip(".") in ProviderAssetAdapter.OUTPUT_ARTIFACT_EXTENSIONS:
            return url_suffix
        return ".png" if (content_type or "").startswith("image/") else ""

    @staticmethod
    def _looks_like_base64(value: str):
        compact = re.sub(r"\s+", "", value)
        if len(compact) < 16 or len(compact) % 4 != 0:
            return False
        try:
            base64.b64decode(compact, validate=True)
        except Exception:
            return False
        return True

    @staticmethod
    def _plan_summary(items):
        counts = {"native_candidate": 0, "native_attached": 0, "local_context": 0, "manifest_context": 0}
        for item in items:
            counts[item["strategy"]] = counts.get(item["strategy"], 0) + 1
        return counts

    @staticmethod
    def _records_for_ids(file_ids):
        ordered_ids = list(dict.fromkeys(file_ids or []))
        if not ordered_ids:
            return []
        rows = FileRecord.query.filter(FileRecord.id.in_(ordered_ids)).all()
        rows_by_id = {row.id: row for row in rows}
        return [rows_by_id[file_id] for file_id in ordered_ids if file_id in rows_by_id]

    @staticmethod
    def _supports_native_payload(provider):
        return provider in {"anthropic", "gemini", "openai_responses", "openai", "openai_compatible", "qwen", "local_qwen"}

    @staticmethod
    def _native_content_block_for_record(row, family, provider, file_type):
        if not row:
            return None
        path = Path(row.file_path)
        if not path.exists() or not path.is_file():
            return None
        if (row.file_size or path.stat().st_size) > ProviderAssetAdapter.MAX_NATIVE_INLINE_BYTES:
            return None

        payload = ProviderAssetAdapter._file_to_payload(path, row.file_name, file_type)
        if not payload:
            return None

        if file_type in ProviderAssetAdapter.IMAGE_EXTENSIONS:
            return {
                "type": "input_image",
                "filename": row.file_name,
                "media_type": payload["media_type"],
                "data": payload["data"],
                "image_url": payload["data_url"],
            }
        if family == "anthropic" and file_type in ProviderAssetAdapter.ANTHROPIC_DOCUMENT_EXTENSIONS:
            return {
                "type": "input_document",
                "filename": row.file_name,
                "media_type": payload["media_type"],
                "data": payload["data"],
            }
        if family == "gemini" and file_type in ProviderAssetAdapter.GEMINI_INLINE_FILE_EXTENSIONS:
            return {
                "type": "input_file",
                "filename": row.file_name,
                "media_type": payload["media_type"],
                "data": payload["data"],
            }
        if provider == "openai_responses" and family == "openai" and file_type in ProviderAssetAdapter.OPENAI_INPUT_FILE_EXTENSIONS:
            return {"type": "input_file", "filename": row.file_name, "file_data": payload["data_url"]}
        return None

    @staticmethod
    def _file_to_payload(path, file_name, file_type):
        mime_type = ProviderAssetAdapter._mime_type(file_name, file_type)
        if not mime_type:
            return None
        encoded = base64.b64encode(path.read_bytes()).decode("ascii")
        return {
            "media_type": mime_type,
            "data": encoded,
            "data_url": f"data:{mime_type};base64,{encoded}",
        }

    @staticmethod
    def _mime_type(file_name, file_type):
        guessed = mimetypes.guess_type(file_name or "")[0]
        return guessed or ProviderAssetAdapter.MIME_FALLBACKS.get((file_type or "").lower())

    @staticmethod
    def _save_url_artifact(artifact, model_config=None, api_key=None):
        headers = {}
        if api_key and model_config and getattr(model_config, "provider", "") != "gemini":
            headers["Authorization"] = f"Bearer {api_key}"
        response = requests.get(artifact["url"], headers=headers, timeout=30)
        response.raise_for_status()
        return OutputService.save_binary_output(artifact["file_name"], response.content)
