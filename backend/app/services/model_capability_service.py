import copy
from functools import lru_cache
from types import SimpleNamespace


class ModelCapabilityService:
    IMAGE_EXTENSIONS = ["png", "jpg", "jpeg", "webp", "gif"]
    NATIVE_WEB_SEARCH_FAMILIES = {"openai", "anthropic", "gemini", "qwen", "zai", "moonshot", "doubao"}

    LOCAL_CONTEXT_MODALITIES = [
        "documents",
        "tables",
        "code",
        "images_manifest",
        "audio_manifest",
        "video_manifest",
        "archives_manifest",
        "research_data_manifest",
    ]

    LOCAL_CONTEXT_EXTENSIONS = [
        "pdf",
        "docx",
        "pptx",
        "xlsx",
        "csv",
        "tsv",
        "md",
        "txt",
        "json",
        "yaml",
        "ipynb",
        "png",
        "jpg",
        "jpeg",
        "mp3",
        "mp4",
        "zip",
        "parquet",
        "h5",
    ]

    @staticmethod
    def capability_for_model(model):
        key = (
            (getattr(model, "provider", "") or "").lower(),
            (getattr(model, "model_name", "") or "").lower(),
            (getattr(model, "version_label", "") or "").lower(),
            (getattr(model, "base_url", "") or "").lower(),
            bool(getattr(model, "support_vision", False)),
            bool(getattr(model, "support_files", False)),
            bool(getattr(model, "support_tools", False)),
        )
        # Return a fresh copy so callers can read/serialize without corrupting the
        # cached template. Inputs are deterministic from the model row.
        return copy.deepcopy(ModelCapabilityService._capability_cached(key))

    @staticmethod
    @lru_cache(maxsize=256)
    def _capability_cached(key):
        provider, model_name, version_label, base_url, support_vision, support_files, support_tools = key
        model = SimpleNamespace(
            provider=provider,
            model_name=model_name,
            version_label=version_label,
            base_url=base_url,
            support_vision=support_vision,
            support_files=support_files,
            support_tools=support_tools,
        )
        return ModelCapabilityService._build_capability(model)

    @staticmethod
    def _build_capability(model):
        family = ModelCapabilityService.provider_family(model)
        base = ModelCapabilityService._base_capability(family)
        model_name = (getattr(model, "model_name", "") or "").lower()
        support_vision = bool(getattr(model, "support_vision", False))
        support_files = bool(getattr(model, "support_files", False))
        support_tools = bool(getattr(model, "support_tools", False))

        if support_vision:
            base["input"]["native_file_api"] = True
            if base["input"]["native_file_strategy"] in {None, "", "local_context_only", "local_context_unless_multimodal_model", "local_context_unless_vision_model"}:
                base["input"]["native_file_strategy"] = "openai_compatible_multimodal"
            if "images" not in base["input"]["direct_modalities"]:
                base["input"]["direct_modalities"].append("images")
            for extension in ModelCapabilityService.IMAGE_EXTENSIONS:
                if extension not in base["input"]["direct_extensions"]:
                    base["input"]["direct_extensions"].append(extension)
        if support_files:
            base["input"]["native_file_api"] = True
            base["input"]["native_file_strategy"] = base["input"]["native_file_strategy"] or "provider_file_api"
        if support_tools:
            base["outputs"]["code_execution_files"] = True

        if ModelCapabilityService._supports_native_web_search(family, model_name, getattr(model, "provider", "")):
            base["outputs"]["web_search"] = True

        if family == "qwen" and any(marker in model_name for marker in ("vl", "qvq", "omni")):
            base["input"]["native_file_api"] = True
            base["input"]["native_file_strategy"] = "dashscope_multimodal"
            base["input"]["direct_modalities"] = ["text", "images", "video"]
            base["input"]["direct_extensions"] = ["png", "jpg", "jpeg", "webp", "gif", "mp4", "mov", "webm"]
        if family == "zai" and any(marker in model_name for marker in ("vision", "glm-4v", "glm-5v")):
            base["input"]["native_file_api"] = True
            base["input"]["native_file_strategy"] = "glm_multimodal"
            base["input"]["direct_modalities"] = ["text", "images"]
            base["input"]["direct_extensions"] = ["png", "jpg", "jpeg", "webp"]
        if family == "zai" and "image" in model_name:
            base["outputs"]["image_generation"] = True
        if family == "openrouter":
            base["notes"].append("OpenRouter 能力取决于路由到的真实模型；当前仅按本地解析上下文处理。")

        ModelCapabilityService._refresh_badges(base)
        return base

    @staticmethod
    def provider_family(model):
        provider = (getattr(model, "provider", "") or "").lower()
        version_label = (getattr(model, "version_label", "") or "").lower()
        base_url = (getattr(model, "base_url", "") or "").lower()
        model_name = (getattr(model, "model_name", "") or "").lower()
        if version_label == "doubao" or model_name.startswith("doubao-") or "volces.com" in base_url or "volcengine" in base_url:
            return "doubao"
        if provider == "deepseek" or "deepseek.com" in base_url or model_name.startswith("deepseek-"):
            return "deepseek"
        if "anthropic" in provider or "anthropic.com" in base_url or model_name.startswith("claude-"):
            return "anthropic"
        if provider == "openai_responses" or "api.openai.com" in base_url or model_name.startswith(("gpt-", "o1", "o3", "o4")):
            return "openai"
        if provider == "qwen" or "dashscope.aliyuncs.com" in base_url or model_name.startswith("qwen"):
            return "qwen"
        if "z.ai" in base_url or version_label == "zai" or model_name.startswith("glm-"):
            return "zai"
        if "moonshot" in base_url or model_name.startswith(("kimi-", "moonshot-")):
            return "moonshot"
        if "generativelanguage.googleapis.com" in base_url or model_name.startswith("gemini-"):
            return "gemini"
        if version_label == "minimax" or "minimax" in base_url or model_name.startswith("minimax"):
            return "minimax"
        if version_label == "xiaomi" or "xiaomimimo" in base_url or model_name.startswith("mimo"):
            return "xiaomi"
        if "openrouter.ai" in base_url or version_label == "openrouter":
            return "openrouter"
        if base_url.startswith(("http://127.0.0.1", "http://localhost")) or version_label == "local":
            return "local"
        return provider or "custom"

    @staticmethod
    def _base_capability(family: str):
        matrix = {
            "openai": {
                "native_file_api": True,
                "native_file_strategy": "responses_file_input",
                "direct_modalities": ["text", "documents", "images"],
                "direct_extensions": ["pdf", "txt", "md", "csv", "json", "docx", "pptx", "xlsx", "png", "jpg", "jpeg", "webp", "gif"],
                "outputs": {
                    "image_generation": True,
                    "code_execution_files": True,
                    "document_generation": True,
                    "presentation_generation": True,
                    "spreadsheet_generation": True,
                },
                "source_refs": ["openai_file_inputs", "openai_code_interpreter", "openai_image_generation"],
            },
            "anthropic": {
                "native_file_api": True,
                "native_file_strategy": "anthropic_files_api",
                "direct_modalities": ["text", "documents", "images"],
                "direct_extensions": ["pdf", "png", "jpg", "jpeg", "webp", "gif"],
                "outputs": {
                    "image_generation": False,
                    "code_execution_files": True,
                    "document_generation": True,
                    "presentation_generation": True,
                    "spreadsheet_generation": True,
                },
                "source_refs": ["anthropic_files", "anthropic_code_execution"],
            },
            "gemini": {
                "native_file_api": True,
                "native_file_strategy": "gemini_file_api",
                "direct_modalities": ["text", "documents", "images", "audio", "video"],
                "direct_extensions": ["pdf", "txt", "md", "csv", "json", "png", "jpg", "jpeg", "webp", "mp3", "wav", "m4a", "mp4", "mov", "webm"],
                "outputs": {
                    "image_generation": True,
                    "code_execution_files": False,
                    "document_generation": False,
                    "presentation_generation": False,
                    "spreadsheet_generation": False,
                },
                "source_refs": ["gemini_file_prompting", "gemini_image_generation"],
            },
            "moonshot": {
                "native_file_api": True,
                "native_file_strategy": "kimi_file_api",
                "direct_modalities": ["text", "documents", "images"],
                "direct_extensions": ["pdf", "doc", "docx", "ppt", "pptx", "xls", "xlsx", "txt", "md", "csv", "png", "jpg", "jpeg"],
                "outputs": {
                    "image_generation": False,
                    "code_execution_files": False,
                    "document_generation": False,
                    "presentation_generation": False,
                    "spreadsheet_generation": False,
                },
                "source_refs": ["kimi_file_qa"],
            },
            "doubao": {
                "native_file_api": True,
                "native_file_strategy": "ark_responses_multimodal",
                "direct_modalities": ["text", "images"],
                "direct_extensions": ["png", "jpg", "jpeg", "webp"],
                "outputs": {
                    "image_generation": True,
                    "code_execution_files": False,
                    "document_generation": False,
                    "presentation_generation": False,
                    "spreadsheet_generation": False,
                },
                "source_refs": ["volcengine_ark_responses", "volcengine_ark_images"],
            },
            "deepseek": {
                "native_file_api": False,
                "native_file_strategy": "local_context_only",
                "direct_modalities": ["text"],
                "direct_extensions": [],
                "outputs": {
                    "image_generation": False,
                    "code_execution_files": False,
                    "document_generation": False,
                    "presentation_generation": False,
                    "spreadsheet_generation": False,
                },
                "source_refs": ["deepseek_chat_completion"],
            },
            "qwen": {
                "native_file_api": False,
                "native_file_strategy": "local_context_unless_multimodal_model",
                "direct_modalities": ["text"],
                "direct_extensions": [],
                "outputs": {
                    "image_generation": False,
                    "code_execution_files": False,
                    "document_generation": False,
                    "presentation_generation": False,
                    "spreadsheet_generation": False,
                },
                "source_refs": ["dashscope_multimodal"],
            },
            "zai": {
                "native_file_api": False,
                "native_file_strategy": "local_context_unless_vision_model",
                "direct_modalities": ["text"],
                "direct_extensions": [],
                "outputs": {
                    "image_generation": False,
                    "code_execution_files": False,
                    "document_generation": False,
                    "presentation_generation": False,
                    "spreadsheet_generation": False,
                },
                "source_refs": ["zai_glm"],
            },
        }
        entry = matrix.get(family) or {
            "native_file_api": False,
            "native_file_strategy": "local_context_only",
            "direct_modalities": ["text"],
            "direct_extensions": [],
            "outputs": {
                "image_generation": False,
                "code_execution_files": False,
                "document_generation": False,
                "presentation_generation": False,
                "spreadsheet_generation": False,
            },
            "source_refs": [],
        }
        capability = {
            "provider_family": family,
            "input": {
                "local_context": True,
                "local_modalities": list(ModelCapabilityService.LOCAL_CONTEXT_MODALITIES),
                "local_extensions": list(ModelCapabilityService.LOCAL_CONTEXT_EXTENSIONS),
                "native_file_api": entry["native_file_api"],
                "native_file_strategy": entry["native_file_strategy"],
                "direct_modalities": list(entry["direct_modalities"]),
                "direct_extensions": list(entry["direct_extensions"]),
            },
            "outputs": {
                "text": True,
                "markdown": True,
                "local_download": True,
                "web_search": False,
                **entry["outputs"],
            },
            "badges": [],
            "notes": [
                "所有模型都支持本地解析后的文本上下文；原生文件上传会在后续适配器中逐步启用。",
            ],
            "source_refs": list(entry["source_refs"]),
        }
        # Badges are recomputed by _build_capability after capability flags are
        # applied; no need to refresh the half-built base here.
        return capability

    @staticmethod
    def _refresh_badges(capability):
        input_caps = capability["input"]
        output_caps = capability["outputs"]
        badges = ["本地解析"]
        if input_caps["native_file_api"]:
            badges.append("原生文件")
        if "images" in input_caps["direct_modalities"]:
            badges.append("图像输入")
        if "audio" in input_caps["direct_modalities"]:
            badges.append("音频输入")
        if "video" in input_caps["direct_modalities"]:
            badges.append("视频输入")
        if output_caps.get("code_execution_files"):
            badges.append("代码产物")
        if output_caps.get("web_search"):
            badges.append("联网")
        if output_caps.get("image_generation"):
            badges.append("图像生成")
        if output_caps.get("presentation_generation"):
            badges.append("PPT/报告")
        capability["badges"] = badges

    @staticmethod
    def _supports_native_web_search(family: str, model_name: str = "", provider: str = ""):
        if family not in ModelCapabilityService.NATIVE_WEB_SEARCH_FAMILIES:
            return False
        if family == "openai" and provider != "openai_responses":
            return model_name.startswith("gpt-5-search")
        if family == "qwen":
            return "qwen-long" not in model_name
        return True
