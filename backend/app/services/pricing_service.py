from dataclasses import dataclass


@dataclass(frozen=True)
class TokenPrice:
    input_per_million_usd: float
    output_per_million_usd: float
    currency: str
    source: str
    estimated: bool = True

    def public_dict(self):
        return {
            "input_per_million_usd": self.input_per_million_usd,
            "output_per_million_usd": self.output_per_million_usd,
            "currency": self.currency,
            "source": self.source,
            "estimated": self.estimated,
        }


OFFICIAL_SOURCES = {
    "openai": "https://openai.com/api/pricing/",
    "anthropic": "https://www.anthropic.com/pricing",
    "deepseek": "https://api-docs.deepseek.com/quick_start/pricing",
    "gemini": "https://ai.google.dev/gemini-api/docs/pricing",
    "qwen": "https://www.alibabacloud.com/help/en/model-studio/model-pricing",
    "doubao": "https://www.volcengine.com/docs/82379/1544106",
    "zai": "https://docs.z.ai/",
    "moonshot": "https://platform.moonshot.cn/docs/pricing/chat-k26",
    "minimax": "https://platform.minimaxi.com/document/price",
    "xiaomi": "https://api.xiaomimimo.com/",
    "unknown": "local estimate",
}


class PricingService:
    # Prices are USD per 1M tokens. Future or project-specific model ids are marked estimated.
    MODEL_RULES = [
        ("anthropic", "sonnet", TokenPrice(3.0, 15.0, "USD", OFFICIAL_SOURCES["anthropic"], estimated=False)),
        ("anthropic", "haiku", TokenPrice(0.8, 4.0, "USD", OFFICIAL_SOURCES["anthropic"], estimated=True)),
        ("openai", "gpt-4.1-mini", TokenPrice(0.4, 1.6, "USD", OFFICIAL_SOURCES["openai"], estimated=False)),
        ("openai", "gpt-4.1", TokenPrice(2.0, 8.0, "USD", OFFICIAL_SOURCES["openai"], estimated=False)),
        ("openai", "gpt-5", TokenPrice(1.25, 10.0, "USD", OFFICIAL_SOURCES["openai"], estimated=True)),
        ("deepseek", "deepseek-v4-flash", TokenPrice(0.07, 0.28, "USD", OFFICIAL_SOURCES["deepseek"], estimated=True)),
        ("deepseek", "deepseek-v4-pro", TokenPrice(0.27, 1.10, "USD", OFFICIAL_SOURCES["deepseek"], estimated=True)),
        ("deepseek", "deepseek", TokenPrice(0.27, 1.10, "USD", OFFICIAL_SOURCES["deepseek"], estimated=True)),
        ("qwen", "qwen", TokenPrice(0.30, 1.20, "USD", OFFICIAL_SOURCES["qwen"], estimated=True)),
        ("doubao", "doubao", TokenPrice(0.11, 0.44, "USD", OFFICIAL_SOURCES["doubao"], estimated=True)),
        ("zai", "glm", TokenPrice(0.30, 1.20, "USD", OFFICIAL_SOURCES["zai"], estimated=True)),
        ("moonshot", "kimi", TokenPrice(0.30, 1.20, "USD", OFFICIAL_SOURCES["moonshot"], estimated=True)),
        ("gemini", "flash", TokenPrice(0.30, 2.50, "USD", OFFICIAL_SOURCES["gemini"], estimated=True)),
        ("gemini", "gemini", TokenPrice(1.25, 10.0, "USD", OFFICIAL_SOURCES["gemini"], estimated=True)),
        ("minimax", "minimax", TokenPrice(0.30, 1.20, "USD", OFFICIAL_SOURCES["minimax"], estimated=True)),
        ("xiaomi", "mimo", TokenPrice(0.10, 0.40, "USD", OFFICIAL_SOURCES["xiaomi"], estimated=True)),
    ]

    PROVIDER_DEFAULTS = {
        "openai": TokenPrice(1.25, 10.0, "USD", OFFICIAL_SOURCES["openai"], estimated=True),
        "openai_responses": TokenPrice(1.25, 10.0, "USD", OFFICIAL_SOURCES["openai"], estimated=True),
        "anthropic": TokenPrice(3.0, 15.0, "USD", OFFICIAL_SOURCES["anthropic"], estimated=True),
        "deepseek": TokenPrice(0.27, 1.10, "USD", OFFICIAL_SOURCES["deepseek"], estimated=True),
        "qwen": TokenPrice(0.30, 1.20, "USD", OFFICIAL_SOURCES["qwen"], estimated=True),
        "gemini": TokenPrice(0.30, 2.50, "USD", OFFICIAL_SOURCES["gemini"], estimated=True),
        "minimax": TokenPrice(0.30, 1.20, "USD", OFFICIAL_SOURCES["minimax"], estimated=True),
        "xiaomi": TokenPrice(0.10, 0.40, "USD", OFFICIAL_SOURCES["xiaomi"], estimated=True),
        "openai_compatible": TokenPrice(0.30, 1.20, "USD", OFFICIAL_SOURCES["unknown"], estimated=True),
    }

    @staticmethod
    def price_for_model(model):
        provider = (getattr(model, "provider", "") or "").lower()
        family = PricingService.provider_family(model)
        model_name = (getattr(model, "model_name", "") or "").lower()
        # Match on provider/family/model_name only. display_name is user-editable
        # free text and must not silently change the price tier (e.g. naming a
        # model "flash test" should not reprice it).
        haystack = f"{provider} {family} {model_name}"
        # Prefer the most specific (longest) marker so e.g. "gpt-5" does not win
        # over "gpt-4.1-mini" when both could appear.
        matches = [
            (marker, price)
            for rule_family, marker, price in PricingService.MODEL_RULES
            if rule_family == family and marker in haystack
        ]
        if matches:
            return max(matches, key=lambda item: len(item[0]))[1]
        return PricingService.PROVIDER_DEFAULTS.get(provider) or PricingService.PROVIDER_DEFAULTS.get(family) or TokenPrice(
            0.30,
            1.20,
            "USD",
            OFFICIAL_SOURCES["unknown"],
            estimated=True,
        )

    @staticmethod
    def estimate_cost_usd(input_tokens, output_tokens, price):
        return (max(0, input_tokens) / 1_000_000 * price.input_per_million_usd) + (
            max(0, output_tokens) / 1_000_000 * price.output_per_million_usd
        )

    @staticmethod
    def provider_family(model):
        provider = (getattr(model, "provider", "") or "").lower()
        version_label = (getattr(model, "version_label", "") or "").lower()
        base_url = (getattr(model, "base_url", "") or "").lower()
        model_name = (getattr(model, "model_name", "") or "").lower()
        if version_label == "doubao" or model_name.startswith("doubao-") or "volces.com" in base_url or "volcengine" in base_url:
            return "doubao"
        if provider == "anthropic" or model_name.startswith("claude-"):
            return "anthropic"
        if provider == "deepseek" or model_name.startswith("deepseek"):
            return "deepseek"
        if provider == "qwen" or "dashscope.aliyuncs.com" in base_url or model_name.startswith("qwen"):
            return "qwen"
        if "z.ai" in base_url or version_label == "zai" or model_name.startswith("glm-"):
            return "zai"
        if "moonshot" in base_url or model_name.startswith("kimi-"):
            return "moonshot"
        if provider == "gemini" or model_name.startswith("gemini-"):
            return "gemini"
        if provider in {"openai", "openai_responses"} or model_name.startswith(("gpt-", "o1", "o3", "o4")):
            return "openai"
        if version_label == "minimax" or "minimax" in base_url or model_name.startswith("minimax"):
            return "minimax"
        if version_label == "xiaomi" or "xiaomimimo" in base_url or model_name.startswith("mimo"):
            return "xiaomi"
        return provider
