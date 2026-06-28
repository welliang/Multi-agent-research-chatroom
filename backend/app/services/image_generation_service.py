import base64
import mimetypes
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import requests
from flask import current_app

from app.adapters.provider_asset_adapter import ProviderAssetAdapter
from app.extensions import db
from app.models.db_models import FileRecord, ModelConfig
from app.services.model_capability_service import ModelCapabilityService
from app.services.output_service import OutputService
from app.utils.crypto_utils import decrypt_secret


class ImageGenerationError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


class ImageGenerationService:
    DEFAULT_SIZES = {"1024x1024", "1024x1536", "1536x1024", "512x512", "2048x2048", "2304x1728", "1728x2304", "2K", "3K", "4K"}
    DEFAULT_DOUBAO_SEEDREAM_MODEL = "doubao-seedream-5-0-260128"
    LEGACY_DOUBAO_SEEDREAM_MODELS = {"doubao-seedream-5-0-lite-260128"}
    DOUBAO_IMAGE_OUTPUT_FORMATS = {"png", "jpeg"}
    DOUBAO_RESPONSE_FORMATS = {"b64_json", "url"}
    DOUBAO_SIZE_ALIASES = {"2K", "3K", "4K"}
    MAX_DOUBAO_SEQUENTIAL_IMAGES = 15

    @staticmethod
    def generate(
        model_id: str,
        prompt: str,
        image_model: str = "",
        size: str = "1024x1024",
        file_ids=None,
        max_images: int = 1,
        output_format: str = "png",
        response_format: str = "b64_json",
        watermark: bool = False,
        web_search: bool = False,
        sequential_image_generation: str | None = None,
    ):
        prompt = (prompt or "").strip()
        if not prompt:
            raise ImageGenerationError("VALIDATION_ERROR", "prompt cannot be empty")

        model = db.session.get(ModelConfig, model_id)
        if not model:
            raise ImageGenerationError("MODEL_NOT_FOUND", "model not found", 404)
        if not model.enabled:
            raise ImageGenerationError("MODEL_DISABLED", "model is disabled")
        if (model.base_url or "").startswith("mock://"):
            raise ImageGenerationError("MODEL_PROVIDER_ERROR", "image generation requires a real provider endpoint")

        api_key = decrypt_secret(model.encrypted_api_key, current_app.config["API_KEY_ENCRYPTION_SECRET"])
        if not api_key:
            raise ImageGenerationError("MISSING_API_KEY", "API key missing")

        family = ModelCapabilityService.provider_family(model)
        resolved_model = ImageGenerationService._resolve_image_model(model, image_model)
        resolved_size = ImageGenerationService._normalize_size(size, family)
        resolved_max_images = ImageGenerationService._normalize_max_images(max_images, family)
        resolved_output_format = ImageGenerationService._normalize_output_format(output_format, family)
        resolved_response_format = ImageGenerationService._normalize_response_format(response_format, family)
        resolved_sequential = ImageGenerationService._normalize_sequential_generation(sequential_image_generation, resolved_max_images, family)
        reference_images = ImageGenerationService._reference_images_for_files(file_ids or [], family)
        endpoint = ImageGenerationService.endpoint_for(model)
        payload = ImageGenerationService.payload_for(
            family,
            resolved_model,
            prompt,
            resolved_size,
            reference_images,
            max_images=resolved_max_images,
            output_format=resolved_output_format,
            response_format=resolved_response_format,
            watermark=watermark,
            web_search=web_search,
            sequential_image_generation=resolved_sequential,
        )

        started = time.perf_counter()
        try:
            response = requests.post(
                endpoint,
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json=payload,
                timeout=min(max(int(model.timeout_seconds or 120), 30), 300),
            )
            response.raise_for_status()
            data = response.json()
        except requests.HTTPError as error:
            detail = ImageGenerationService._response_detail(error.response)
            raise ImageGenerationError("IMAGE_GENERATION_FAILED", detail, error.response.status_code if error.response else 502) from error
        except requests.RequestException as error:
            raise ImageGenerationError("IMAGE_GENERATION_FAILED", str(error), 502) from error
        except ValueError as error:
            raise ImageGenerationError("IMAGE_GENERATION_FAILED", "provider did not return JSON", 502) from error

        outputs = ImageGenerationService._save_images(data, model, api_key, resolved_model, resolved_output_format)
        if not outputs:
            outputs = ProviderAssetAdapter.ingest_inline_artifacts(data, model, api_key)
        if not outputs:
            raise ImageGenerationError("IMAGE_OUTPUT_EMPTY", "provider returned no downloadable image")

        return {
            "model_id": model.id,
            "provider_family": family,
            "endpoint": endpoint,
            "image_model": resolved_model,
            "size": resolved_size,
            "max_images": resolved_max_images,
            "output_format": resolved_output_format,
            "response_format": resolved_response_format,
            "watermark": bool(watermark),
            "web_search": bool(web_search),
            "reference_image_count": len(reference_images),
            "sequential_image_generation": payload.get("sequential_image_generation", "disabled"),
            "outputs": outputs,
            "duration_ms": int((time.perf_counter() - started) * 1000),
        }

    @staticmethod
    def endpoint_for(model):
        base_url = (model.base_url or "").rstrip("/")
        for suffix in ("/chat/completions", "/responses", "/images/generations"):
            if base_url.endswith(suffix):
                base_url = base_url[: -len(suffix)]
        return f"{base_url}/images/generations"

    @staticmethod
    def payload_for(
        family: str,
        image_model: str,
        prompt: str,
        size: str,
        reference_images=None,
        max_images: int = 1,
        output_format: str = "png",
        response_format: str = "b64_json",
        watermark: bool = False,
        web_search: bool = False,
        sequential_image_generation: str = "disabled",
    ):
        payload = {
            "model": image_model,
            "prompt": prompt,
            "size": size,
        }
        reference_images = reference_images or []
        model_key = image_model.lower()
        if family == "doubao" or "seedream" in model_key:
            payload["response_format"] = response_format
            payload["stream"] = False
            payload["watermark"] = bool(watermark)
            payload["output_format"] = output_format
            payload["sequential_image_generation"] = sequential_image_generation
            if sequential_image_generation == "auto":
                payload["sequential_image_generation_options"] = {"max_images": max_images}
            if reference_images:
                payload["image"] = reference_images[0] if len(reference_images) == 1 else reference_images
            if web_search:
                payload["tools"] = [{"type": "web_search"}]
            return payload
        if model_key.startswith("gpt-image"):
            payload["output_format"] = "png"
            if max_images > 1:
                payload["n"] = max_images
            return payload
        payload["n"] = max_images
        payload["response_format"] = "b64_json"
        return payload

    @staticmethod
    def _resolve_image_model(model, image_model: str):
        requested = (image_model or "").strip()
        if requested:
            if requested.lower() in ImageGenerationService.LEGACY_DOUBAO_SEEDREAM_MODELS:
                return ImageGenerationService.DEFAULT_DOUBAO_SEEDREAM_MODEL
            return requested
        family = ModelCapabilityService.provider_family(model)
        model_name = (model.model_name or "").strip()
        lower_name = model_name.lower()
        if any(marker in lower_name for marker in ("seedream", "gpt-image", "dall-e", "image")):
            if lower_name in ImageGenerationService.LEGACY_DOUBAO_SEEDREAM_MODELS:
                return ImageGenerationService.DEFAULT_DOUBAO_SEEDREAM_MODEL
            return model_name
        if family == "doubao":
            return ImageGenerationService.DEFAULT_DOUBAO_SEEDREAM_MODEL
        if family == "openai":
            return "gpt-image-2"
        raise ImageGenerationError("IMAGE_MODEL_REQUIRED", "please provide an image generation model name")

    @staticmethod
    def _normalize_size(size: str, family: str):
        candidate = (size or "").strip()
        if family == "doubao":
            if not candidate:
                return "2048x2048"
            upper_candidate = candidate.upper()
            if upper_candidate in ImageGenerationService.DOUBAO_SIZE_ALIASES:
                return upper_candidate
            if re.match(r"^\d{3,5}x\d{3,5}$", candidate, flags=re.IGNORECASE):
                width, height = [int(part) for part in candidate.lower().split("x", 1)]
                pixels = width * height
                aspect_ratio = width / max(height, 1)
                if 3_686_400 <= pixels <= 16_777_216 and 1 / 16 <= aspect_ratio <= 16:
                    return f"{width}x{height}"
            return "2048x2048"
        candidate = candidate or "1024x1024"
        if candidate not in ImageGenerationService.DEFAULT_SIZES:
            return "1024x1024"
        return candidate

    @staticmethod
    def _normalize_max_images(max_images, family: str):
        try:
            candidate = int(max_images or 1)
        except (TypeError, ValueError):
            candidate = 1
        if family == "doubao":
            return min(max(candidate, 1), ImageGenerationService.MAX_DOUBAO_SEQUENTIAL_IMAGES)
        return min(max(candidate, 1), 4)

    @staticmethod
    def _normalize_output_format(output_format: str, family: str):
        candidate = (output_format or "png").strip().lower()
        if family == "doubao":
            return candidate if candidate in ImageGenerationService.DOUBAO_IMAGE_OUTPUT_FORMATS else "png"
        if candidate in {"png", "jpeg", "webp"}:
            return candidate
        return "png"

    @staticmethod
    def _normalize_response_format(response_format: str, family: str):
        candidate = (response_format or "b64_json").strip().lower()
        if family == "doubao":
            return candidate if candidate in ImageGenerationService.DOUBAO_RESPONSE_FORMATS else "b64_json"
        return candidate if candidate in {"b64_json", "url"} else "b64_json"

    @staticmethod
    def _normalize_sequential_generation(value, max_images: int, family: str):
        if family != "doubao":
            return "disabled"
        candidate = (value or "").strip().lower()
        if candidate in {"auto", "disabled"}:
            return candidate
        return "auto" if max_images > 1 else "disabled"

    @staticmethod
    def _save_images(data, model_config, api_key, image_model, output_format="png"):
        saved = []
        items = data.get("data") if isinstance(data, dict) else None
        if not isinstance(items, list):
            return saved

        for index, item in enumerate(items, start=1):
            if not isinstance(item, dict):
                continue
            file_stem = ImageGenerationService._file_stem(image_model, index)
            b64_data = item.get("b64_json") or item.get("base64") or item.get("data_base64")
            if isinstance(b64_data, str):
                binary, suffix = ImageGenerationService._decode_image_data(b64_data, f".{output_format or 'png'}")
                saved.append(OutputService.save_binary_output(f"{file_stem}{suffix}", binary))
                continue

            url = item.get("url") or item.get("image_url") or item.get("download_url")
            if isinstance(url, str) and url.startswith(("http://", "https://")):
                saved.append(ImageGenerationService._save_url_image(url, file_stem, model_config, api_key))
        return saved

    @staticmethod
    def _reference_images_for_files(file_ids, family: str):
        if family != "doubao" or not file_ids:
            return []
        ordered_ids = list(dict.fromkeys(file_ids))
        rows = FileRecord.query.filter(FileRecord.id.in_(ordered_ids)).all()
        rows_by_id = {row.id: row for row in rows}
        references = []
        for file_id in ordered_ids:
            row = rows_by_id.get(file_id)
            if not row or (row.file_type or "").lower() not in ProviderAssetAdapter.IMAGE_EXTENSIONS:
                continue
            path = Path(row.file_path)
            if not path.exists() or not path.is_file():
                continue
            payload = ProviderAssetAdapter._file_to_payload(path, row.file_name, row.file_type)
            if payload:
                references.append(payload["data_url"])
        return references[:14]

    @staticmethod
    def _decode_image_data(value: str, fallback_suffix: str = ".png"):
        if value.startswith("data:") and ";base64," in value:
            header, encoded = value.split(";base64,", 1)
            suffix = mimetypes.guess_extension(header.replace("data:", "")) or fallback_suffix
            return base64.b64decode(encoded), suffix
        return base64.b64decode(value), fallback_suffix

    @staticmethod
    def _save_url_image(url: str, file_stem: str, model_config, api_key: str):
        headers = {}
        if api_key and getattr(model_config, "provider", "") != "gemini":
            headers["Authorization"] = f"Bearer {api_key}"
        response = requests.get(url, headers=headers, timeout=60)
        response.raise_for_status()
        content_type = response.headers.get("Content-Type", "").split(";", 1)[0].strip()
        suffix = mimetypes.guess_extension(content_type) if content_type else ""
        if not suffix:
            suffix = Path(urlparse(url).path).suffix or ".png"
        return OutputService.save_binary_output(f"{file_stem}{suffix}", response.content)

    @staticmethod
    def _file_stem(image_model: str, index: int):
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        safe_model = "".join(char if char.isalnum() or char in {"-", "_"} else "-" for char in image_model.lower()).strip("-")
        return f"image_{safe_model or 'model'}_{timestamp}_{index}"

    @staticmethod
    def _response_detail(response):
        if response is None:
            return "provider request failed"
        try:
            payload = response.json()
            message = payload.get("error", {}).get("message") or payload.get("message") or payload.get("error")
            if message:
                lowered = str(message).lower()
                if "has not activated the model" in lowered or "do not have access" in lowered:
                    return (
                        f"HTTP {response.status_code}: 当前 Ark 账号未开通该图像模型。"
                        "请在火山方舟控制台开通 Seedream 图像模型，或把图像模型字段改成已开通的模型 ID。"
                        f" 原始信息：{message}"
                    )
                return f"HTTP {response.status_code}: {message}"
        except ValueError:
            pass
        return f"HTTP {response.status_code}: {response.text[:300]}"
