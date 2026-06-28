import json
from pathlib import Path
from types import SimpleNamespace

from flask import current_app

from app.adapters.base_adapter import BaseModelAdapter
from app.extensions import db
from app.models.db_models import ModelConfig
from app.services.model_capability_service import ModelCapabilityService
from app.utils.api_keys import ApiKeyStore
from app.utils.crypto_utils import encrypt_secret


PLACEHOLDER_KEY_MARKERS = ("填入", "your_", "api_key", "placeholder", "replace_me")
OFF_THINKING_VALUES = {"off", "none", "disabled", "false", "0"}

MODEL_PRESETS = [
    {
        "preset_id": "openai",
        "label": "OpenAI",
        "provider": "openai_responses",
        "base_url": "https://api.openai.com/v1",
        "model_name": "gpt-5.4-mini",
        "version_label": "openai",
        "aliases": ["GPT-5.4", "OpenAI"],
        "support_thinking": True,
        "thinking_modes": ["none", "low", "medium", "high", "xhigh"],
        "max_context": 400000,
        "default_max_output": 8192,
    },
    {
        "preset_id": "anthropic",
        "label": "Anthropic Claude",
        "provider": "anthropic",
        "base_url": "https://api.anthropic.com/v1",
        "model_name": "claude-sonnet-4-5",
        "version_label": "anthropic",
        "aliases": ["Claude", "Anthropic", "Sonnet"],
        "support_thinking": False,
        "support_files": True,
        "support_vision": True,
        "thinking_modes": ["off"],
        "max_context": 200000,
        "default_max_output": 8192,
    },
    {
        "preset_id": "deepseek",
        "label": "DeepSeek V4 Flash",
        "provider": "deepseek",
        "base_url": "https://api.deepseek.com",
        "model_name": "deepseek-v4-flash",
        "version_label": "deepseek",
        "aliases": ["DeepSeek", "DeepSeek V4 Flash", "深度求索"],
        "support_thinking": True,
        "thinking_modes": ["off", "high", "max"],
        "max_context": 1000000,
        "default_max_output": 4096,
    },
    {
        "preset_id": "deepseek-pro",
        "label": "DeepSeek V4 Pro",
        "provider": "deepseek",
        "base_url": "https://api.deepseek.com",
        "model_name": "deepseek-v4-pro",
        "version_label": "deepseek",
        "aliases": ["DeepSeek Pro", "DeepSeek V4 Pro", "深度求索"],
        "support_thinking": True,
        "thinking_modes": ["off", "high", "max"],
        "max_context": 1000000,
        "default_max_output": 4096,
    },
    {
        "preset_id": "zai",
        "label": "Z.AI / GLM",
        "provider": "openai_compatible",
        "base_url": "https://api.z.ai/api/paas/v4",
        "model_name": "glm-5.1",
        "version_label": "zai",
        "aliases": ["GLM", "智谱", "ZAI"],
        "support_thinking": True,
        "thinking_modes": ["off", "on"],
        "max_context": 200000,
        "default_max_output": 8192,
    },
    {
        "preset_id": "qwen",
        "label": "阿里云百炼 / Qwen",
        "provider": "qwen",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "model_name": "qwen3.7-plus",
        "version_label": "qwen",
        "aliases": ["Qwen", "Qwen3.7", "通义千问", "百炼"],
        "support_thinking": True,
        "thinking_modes": ["off", "on"],
        "max_context": 1000000,
        "default_max_output": 8192,
    },
    {
        "preset_id": "doubao",
        "label": "豆包-Seed-2.0",
        "provider": "openai_responses",
        "base_url": "https://ark.cn-beijing.volces.com/api/v3",
        "model_name": "doubao-seed-2-0-lite-260428",
        "version_label": "doubao",
        "aliases": ["豆包-Seed-2.0", "豆包", "Doubao", "Seed-2.0"],
        "support_thinking": False,
        "thinking_modes": ["off"],
        "max_context": 256000,
        "default_max_output": 8192,
    },
    {
        "preset_id": "doubao-pro",
        "label": "豆包-Seed-2.0-Pro",
        "provider": "openai_responses",
        "base_url": "https://ark.cn-beijing.volces.com/api/v3",
        "model_name": "doubao-seed-2-0-pro-260215",
        "version_label": "doubao",
        "aliases": ["豆包-Seed-2.0-Pro", "豆包 Pro", "Doubao Pro", "Seed-2.0-Pro"],
        "support_thinking": False,
        "support_vision": True,
        "support_files": False,
        "support_tools": False,
        "thinking_modes": ["off"],
        "max_context": 256000,
        "default_max_output": 16384,
    },
    {
        "preset_id": "moonshot",
        "label": "Kimi K2.6",
        "provider": "openai_compatible",
        "base_url": "https://api.moonshot.cn/v1",
        "model_name": "kimi-k2.6",
        "version_label": "moonshot",
        "aliases": ["Kimi", "Kimi K2.6", "Moonshot", "月之暗面"],
        "support_thinking": True,
        "thinking_modes": ["off", "on"],
        "max_context": 256000,
        "default_max_output": 8192,
    },
    {
        "preset_id": "gemini",
        "label": "Google Gemini 3.5 Flash",
        "provider": "gemini",
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
        "model_name": "gemini-3.5-flash",
        "version_label": "gemini",
        "aliases": ["Gemini", "Google Gemini"],
        "support_thinking": True,
        "support_files": True,
        "support_vision": True,
        "thinking_modes": ["none", "low", "medium", "high"],
        "max_context": 1000000,
        "default_max_output": 8192,
    },
    {
        "preset_id": "minimax",
        "label": "MiniMax 海螺",
        "provider": "openai_compatible",
        "base_url": "https://api.minimaxi.com/v1",
        "model_name": "MiniMax-M2",
        "version_label": "minimax",
        "aliases": ["MiniMax", "海螺", "MiniMax-M2"],
        "support_thinking": True,
        "thinking_modes": ["off", "on"],
        "max_context": 200000,
        "default_max_output": 8192,
    },
    {
        "preset_id": "xiaomi",
        "label": "小米 MiMo",
        "provider": "openai_compatible",
        "base_url": "https://api.xiaomimimo.com/v1",
        "model_name": "mimo-v2.5",
        "version_label": "xiaomi",
        "aliases": ["MiMo", "小米", "Xiaomi"],
        "support_thinking": True,
        "thinking_modes": ["off", "on"],
        "max_context": 131072,
        "default_max_output": 8192,
    },
    {
        "preset_id": "openrouter",
        "label": "OpenRouter",
        "provider": "openai_compatible",
        "base_url": "https://openrouter.ai/api/v1",
        "model_name": "openai/gpt-4o-mini",
        "version_label": "openrouter",
        "aliases": ["OpenRouter"],
        "support_thinking": False,
        "thinking_modes": ["off"],
        "max_context": 128000,
        "default_max_output": 4096,
    },
    {
        "preset_id": "local",
        "label": "本地 OpenAI 兼容",
        "provider": "openai_compatible",
        "base_url": "http://127.0.0.1:1234/v1",
        "model_name": "local-model-name",
        "version_label": "local",
        "aliases": ["Local", "本地模型"],
        "support_thinking": False,
        "thinking_modes": ["off"],
        "max_context": 32768,
        "default_max_output": 4096,
    },
    {
        "preset_id": "custom",
        "label": "自定义 OpenAI 兼容",
        "provider": "openai_compatible",
        "base_url": "",
        "model_name": "",
        "version_label": "custom",
        "aliases": [],
        "support_thinking": False,
        "thinking_modes": ["off", "on"],
        "max_context": 32768,
        "default_max_output": 4096,
    },
]


class ModelService:
    @staticmethod
    def list_presets():
        return MODEL_PRESETS

    @staticmethod
    def seed_defaults():
        if ModelConfig.query.count() > 0:
            return
        defaults = [
            {
                "provider": "openai",
                "display_name": "GPT Main",
                "model_name": "gpt-demo-main",
                "version_label": "demo",
                "aliases": ["GPT", "OpenAI", "默认GPT"],
                "base_url": "mock://openai",
                "enabled": True,
                "is_default": True,
                "support_thinking": True,
                "support_tools": True,
                "support_files": True,
            },
            {
                "provider": "anthropic",
                "display_name": "Claude Writing",
                "model_name": "claude-demo-writing",
                "version_label": "demo",
                "aliases": ["Claude", "克劳德", "学术写作模型"],
                "base_url": "mock://anthropic",
                "enabled": True,
                "support_thinking": True,
                "support_files": True,
            },
            {
                "provider": "deepseek",
                "display_name": "DeepSeek Code",
                "model_name": "deepseek-demo-code",
                "version_label": "demo",
                "aliases": ["DeepSeek", "深度求索", "代码模型"],
                "base_url": "mock://deepseek",
                "enabled": True,
                "support_thinking": True,
                "support_tools": True,
            },
            {
                "provider": "gemini",
                "display_name": "Gemini Preview",
                "model_name": "gemini-demo-preview",
                "version_label": "demo",
                "aliases": ["Gemini", "谷歌模型", "多模态模型"],
                "base_url": "mock://gemini",
                "enabled": False,
                "support_vision": True,
            },
        ]
        for item in defaults:
            db.session.add(ModelConfig(**item, online_status="connected" if item["enabled"] else "disabled"))
        db.session.commit()

    @staticmethod
    def list_models():
        return [ModelService.model_public_dict(model) for model in ModelService.available_models_query().all()]

    @staticmethod
    def model_public_dict(model):
        data = model.public_dict()
        preset = ModelService._preset_for_model(model)
        data["thinking_modes"] = ModelService._thinking_modes_for_model(model, preset)
        data["preset_id"] = preset.get("preset_id") if preset else None
        data["capabilities"] = ModelCapabilityService.capability_for_model(model)
        return data

    @staticmethod
    def list_capabilities():
        return {
            row.id: ModelCapabilityService.capability_for_model(row)
            for row in ModelService.available_models_query().all()
        }

    @staticmethod
    def available_models_query():
        return (
            ModelConfig.query.filter(
                ModelConfig.enabled.is_(True),
                ModelConfig.encrypted_api_key.isnot(None),
                ~ModelConfig.base_url.startswith("mock://"),
            )
            .order_by(ModelConfig.provider, ModelConfig.display_name)
        )

    @staticmethod
    def available_model_rows(exclude_ids=None):
        query = ModelService.available_models_query()
        if exclude_ids:
            query = query.filter(~ModelConfig.id.in_(exclude_ids))
        return query.all()

    @staticmethod
    def load_from_config_file():
        config_path = Path(current_app.config["MODEL_CONFIG_PATH"])
        if not config_path.exists():
            return []

        payload = json.loads(config_path.read_text(encoding="utf-8"))
        models = payload.get("models", payload if isinstance(payload, list) else [])
        imported = []
        active_keys = set()
        for item in models:
            if not item.get("display_name") or not item.get("model_name"):
                continue
            model = ModelService.upsert_model_from_config(item)
            imported.append(model)
            active_keys.add((model.provider, model.display_name, model.version_label))
        for model in ModelConfig.query.all():
            key = (model.provider, model.display_name, model.version_label)
            if key not in active_keys:
                model.enabled = False
                model.online_status = "disabled"
        db.session.commit()
        return imported

    @staticmethod
    def load_embedding_config():
        """Configure embeddings. Priority: env (Config) > api_keys.json `embedding`
        > model_configs.json `embedding` block."""
        if current_app.config.get("EMBEDDING_BASE_URL"):
            return  # env already configured it; don't override

        embedding = ApiKeyStore.embedding()
        if not (embedding and ModelService._valid_api_key(embedding.get("api_key"))):
            # Fall back to the embedding block inside model_configs.json.
            config_path = Path(current_app.config["MODEL_CONFIG_PATH"])
            if not config_path.exists():
                return
            try:
                payload = json.loads(config_path.read_text(encoding="utf-8"))
            except Exception:
                return
            embedding = payload.get("embedding") if isinstance(payload, dict) else None

        if not isinstance(embedding, dict) or embedding.get("enabled") is False:
            return
        base_url = str(embedding.get("base_url") or "").strip()
        api_key = ModelService._valid_api_key(embedding.get("api_key"))
        model = str(embedding.get("model") or "").strip()
        if base_url and api_key and model:
            current_app.config["EMBEDDING_BASE_URL"] = base_url
            current_app.config["EMBEDDING_API_KEY"] = api_key
            current_app.config["EMBEDDING_MODEL"] = model

    @staticmethod
    def upsert_model_from_config(payload):
        provider = payload.get("provider", "openai")
        display_name = payload["display_name"]
        version_label = payload.get("version_label", "main")
        model = ModelConfig.query.filter_by(provider=provider, display_name=display_name, version_label=version_label).first()

        if payload.get("is_default"):
            ModelConfig.query.filter_by(provider=provider, is_default=True).update({"is_default": False})

        # Key resolution: an inline api_key wins; otherwise fall back to the
        # central api_keys.json store (matched by version_label, then provider).
        inline_key = ModelService._valid_api_key(payload.get("api_key"))
        resolved_key = inline_key or ApiKeyStore.resolve(provider, version_label, payload.get("model_name", ""))

        if model is None:
            model = ModelConfig(provider=provider, display_name=display_name, model_name=payload["model_name"], version_label=version_label)
            db.session.add(model)

        model.model_name = payload["model_name"]
        model.aliases = payload.get("aliases") or [display_name]
        model.base_url = payload.get("base_url", model.base_url or "mock://local")
        if resolved_key:
            model.encrypted_api_key = encrypt_secret(resolved_key, current_app.config["API_KEY_ENCRYPTION_SECRET"])
        elif "api_key" in payload:
            model.encrypted_api_key = None
        requested_enabled = bool(payload.get("enabled", model.enabled))
        model.enabled = requested_enabled and ModelService._is_usable_model(model)
        model.is_default = bool(payload.get("is_default", model.is_default))
        model.support_streaming = bool(payload.get("support_streaming", model.support_streaming))
        model.support_thinking = bool(payload.get("support_thinking", model.support_thinking))
        model.support_tools = bool(payload.get("support_tools", model.support_tools))
        model.support_files = bool(payload.get("support_files", model.support_files))
        model.support_vision = bool(payload.get("support_vision", model.support_vision))
        model.max_context = int(payload.get("max_context", model.max_context or 32768))
        model.default_temperature = float(payload.get("default_temperature", model.default_temperature or 0.7))
        model.default_max_output = int(payload.get("default_max_output", model.default_max_output or 4096))
        model.timeout_seconds = int(payload.get("timeout_seconds", model.timeout_seconds or 120))
        model.retry_count = int(payload.get("retry_count", model.retry_count or 1))
        model.thinking_mode = ModelService._default_thinking_mode(payload, model)
        model.thinking_budget = int(payload.get("thinking_budget", model.thinking_budget or 2048))
        model.show_reasoning_summary = bool(payload.get("show_reasoning_summary", model.show_reasoning_summary))
        model.online_status = "unknown" if model.enabled else "disabled"
        return model

    @staticmethod
    def get_model(model_id):
        return ModelConfig.query.get(model_id)

    @staticmethod
    def get_available_model(model_id):
        if not model_id:
            return None
        return ModelService.available_models_query().filter(ModelConfig.id == model_id).first()

    @staticmethod
    def default_model():
        return ModelService.available_models_query().filter_by(is_default=True).first() or ModelService.available_models_query().first()

    @staticmethod
    def create_model(payload):
        provider = payload.get("provider", "openai")
        if payload.get("is_default"):
            ModelConfig.query.filter_by(provider=provider, is_default=True).update({"is_default": False})
        aliases = payload.get("aliases") or [payload.get("display_name", "未命名模型")]
        api_key = ModelService._valid_api_key(payload.get("api_key"))
        encrypted_api_key = encrypt_secret(api_key, current_app.config["API_KEY_ENCRYPTION_SECRET"])
        model = ModelConfig(
            provider=provider,
            display_name=payload["display_name"],
            model_name=payload["model_name"],
            version_label=payload.get("version_label", "main"),
            aliases=aliases,
            base_url=payload.get("base_url", "mock://local"),
            encrypted_api_key=encrypted_api_key,
            enabled=bool(payload.get("enabled", False)) and bool(encrypted_api_key),
            is_default=bool(payload.get("is_default", False)),
            support_streaming=bool(payload.get("support_streaming", True)),
            support_thinking=bool(payload.get("support_thinking", False)),
            support_tools=bool(payload.get("support_tools", False)),
            support_files=bool(payload.get("support_files", False)),
            support_vision=bool(payload.get("support_vision", False)),
            max_context=int(payload.get("max_context", 32768)),
            default_temperature=float(payload.get("default_temperature", 0.7)),
            default_max_output=int(payload.get("default_max_output", 4096)),
            timeout_seconds=int(payload.get("timeout_seconds", 120)),
            retry_count=int(payload.get("retry_count", 1)),
            online_status="unknown",
        )
        db.session.add(model)
        db.session.commit()
        return model

    @staticmethod
    def update_model(model_id, payload):
        model = ModelConfig.query.get_or_404(model_id)
        if payload.get("is_default"):
            ModelConfig.query.filter_by(provider=model.provider, is_default=True).update({"is_default": False})
        fields = [
            "provider",
            "display_name",
            "model_name",
            "version_label",
            "aliases",
            "base_url",
            "enabled",
            "is_default",
            "support_streaming",
            "support_thinking",
            "support_tools",
            "support_files",
            "support_vision",
            "max_context",
            "default_temperature",
            "default_max_output",
            "timeout_seconds",
            "retry_count",
        ]
        for field in fields:
            if field in payload:
                setattr(model, field, payload[field])
        if payload.get("api_key"):
            api_key = ModelService._valid_api_key(payload["api_key"])
            model.encrypted_api_key = encrypt_secret(api_key, current_app.config["API_KEY_ENCRYPTION_SECRET"])
        model.enabled = bool(model.enabled) and ModelService._is_usable_model(model)
        db.session.commit()
        return model

    @staticmethod
    def update_thinking(model_id, payload):
        model = ModelConfig.query.get_or_404(model_id)
        model.thinking_mode = payload.get("thinking_mode", model.thinking_mode)
        model.thinking_budget = int(payload.get("thinking_budget", model.thinking_budget))
        model.show_reasoning_summary = bool(payload.get("show_reasoning_summary", model.show_reasoning_summary))
        db.session.commit()
        return model

    @staticmethod
    def test_connection(model_id):
        model = ModelConfig.query.get_or_404(model_id)
        adapter = BaseModelAdapter(current_app.config["API_KEY_ENCRYPTION_SECRET"])
        result = adapter.test_connection(model)
        model.online_status = result["status"]
        db.session.commit()
        return result

    @staticmethod
    def register_agent(payload):
        config = ModelService._normalize_agent_payload(payload)
        result = ModelService.test_agent_config(config)
        if result["status"] != "connected":
            return result, None

        ModelService.write_config_model(config)
        model = ModelService.upsert_model_from_config(config)
        model.online_status = "connected"
        db.session.commit()
        return result, model

    @staticmethod
    def test_agent_config(config):
        api_key = ModelService._valid_api_key(config.get("api_key"))
        encrypted_api_key = encrypt_secret(api_key, current_app.config["API_KEY_ENCRYPTION_SECRET"])
        model_config = SimpleNamespace(
            provider=config["provider"],
            display_name=config["display_name"],
            model_name=config["model_name"],
            version_label=config["version_label"],
            aliases=config.get("aliases") or [config["display_name"]],
            base_url=config["base_url"],
            encrypted_api_key=encrypted_api_key,
            timeout_seconds=int(config.get("timeout_seconds", 60)),
        )
        adapter = BaseModelAdapter(current_app.config["API_KEY_ENCRYPTION_SECRET"])
        return adapter.test_connection(model_config)

    @staticmethod
    def write_config_model(config):
        config_path = Path(current_app.config["MODEL_CONFIG_PATH"])
        config_path.parent.mkdir(parents=True, exist_ok=True)
        if config_path.exists():
            payload = json.loads(config_path.read_text(encoding="utf-8"))
        else:
            payload = {"models": []}

        models = payload.get("models")
        if not isinstance(models, list):
            models = []
            payload["models"] = models

        if config.get("is_default"):
            for item in models:
                item["is_default"] = False

        next_model = dict(config)
        key_fields = (next_model["provider"], next_model["display_name"], next_model["version_label"])
        for index, item in enumerate(models):
            item_fields = (item.get("provider"), item.get("display_name"), item.get("version_label", "main"))
            if item_fields == key_fields:
                models[index] = next_model
                break
        else:
            models.append(next_model)

        config_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    @staticmethod
    def _valid_api_key(value):
        api_key = str(value or "").strip()
        if not api_key:
            return None
        lowered = api_key.lower()
        if any(marker in lowered for marker in PLACEHOLDER_KEY_MARKERS) or "填入" in api_key:
            return None
        return api_key

    @staticmethod
    def _is_usable_model(model):
        return bool(model.encrypted_api_key) and not model.base_url.startswith("mock://")

    @staticmethod
    def _preset_for_model(model):
        model_name = (model.model_name or "").lower()
        provider = (model.provider or "").lower()
        version_label = (model.version_label or "").lower()
        for preset in MODEL_PRESETS:
            if model_name == (preset.get("model_name") or "").lower():
                return preset
        for preset in MODEL_PRESETS:
            if version_label == (preset.get("version_label") or "").lower() and provider == (preset.get("provider") or "").lower():
                return preset
        return None

    @staticmethod
    def _thinking_modes_for_model(model, preset=None):
        if not model.support_thinking:
            return ["off"]
        if preset and preset.get("thinking_modes"):
            return preset["thinking_modes"]
        if model.provider == "openai_responses":
            return ["none", "low", "medium", "high", "xhigh"]
        if model.provider == "deepseek":
            return ["off", "high", "max"]
        if model.provider == "qwen":
            return ["off", "on"]
        return ["off", "on"]

    @staticmethod
    def _default_thinking_mode(payload, model):
        modes = payload.get("thinking_modes") or ModelService._thinking_modes_for_model(model)
        support_thinking = bool(payload.get("support_thinking", model.support_thinking))
        if not support_thinking:
            return "off"
        mode = payload.get("thinking_mode", model.thinking_mode)
        if mode and mode in modes:
            return mode
        return next((item for item in modes if item in OFF_THINKING_VALUES), modes[0] if modes else "off")

    @staticmethod
    def _normalize_agent_payload(payload):
        preset = next((item for item in MODEL_PRESETS if item["preset_id"] == payload.get("preset_id")), MODEL_PRESETS[-1])
        display_name = str(payload.get("display_name") or preset["label"]).strip()
        model_name = str(payload.get("model_name") or preset["model_name"]).strip()
        base_url = str(payload.get("base_url") or preset["base_url"]).strip().rstrip("/")
        api_key = ModelService._valid_api_key(payload.get("api_key"))
        if not display_name:
            raise ValueError("agent 名称不能为空")
        if not model_name:
            raise ValueError("模型名称不能为空")
        if not base_url.startswith(("http://", "https://")):
            raise ValueError("Base URL 必须以 http:// 或 https:// 开头")
        if not api_key:
            raise ValueError("API Key 不能为空")

        aliases = payload.get("aliases")
        if isinstance(aliases, str):
            aliases = [item.strip() for item in aliases.replace("，", ",").split(",") if item.strip()]
        if not aliases:
            aliases = list(preset.get("aliases") or [])
        if display_name not in aliases:
            aliases.insert(0, display_name)

        thinking_modes = payload.get("thinking_modes") or preset.get("thinking_modes") or ["off"]
        support_thinking = bool(payload.get("support_thinking", preset.get("support_thinking", False)))
        thinking_mode = payload.get("thinking_mode")
        if thinking_mode not in thinking_modes:
            thinking_mode = next((item for item in thinking_modes if item in OFF_THINKING_VALUES), thinking_modes[0])

        return {
            "provider": payload.get("provider") or preset["provider"],
            "display_name": display_name,
            "model_name": model_name,
            "version_label": str(payload.get("version_label") or preset["version_label"]).strip() or "custom",
            "aliases": aliases,
            "base_url": base_url,
            "api_key": api_key,
            "enabled": True,
            "is_default": bool(payload.get("is_default", False)),
            "support_streaming": bool(payload.get("support_streaming", True)),
            "support_thinking": support_thinking,
            "support_tools": bool(payload.get("support_tools", preset.get("support_tools", False))),
            "support_files": bool(payload.get("support_files", preset.get("support_files", False))),
            "support_vision": bool(payload.get("support_vision", preset.get("support_vision", False))),
            "max_context": int(payload.get("max_context") or preset.get("max_context") or 32768),
            "default_temperature": float(payload.get("default_temperature") or 0.7),
            "default_max_output": int(payload.get("default_max_output") or preset.get("default_max_output") or 4096),
            "timeout_seconds": int(payload.get("timeout_seconds") or 60),
            "retry_count": int(payload.get("retry_count") or 1),
            "thinking_modes": thinking_modes,
            "thinking_mode": thinking_mode if support_thinking else "off",
            "thinking_budget": int(payload.get("thinking_budget") or 2048),
            "show_reasoning_summary": bool(payload.get("show_reasoning_summary", False)),
        }
