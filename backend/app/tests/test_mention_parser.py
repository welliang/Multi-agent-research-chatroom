from app.core.mention_parser import MentionParser


MODELS = [
    {"model_id": "model_1", "display_name": "GPT Main", "provider": "openai", "model_name": "gpt", "version_label": "main", "aliases": ["GPT"], "enabled": True},
    {"model_id": "model_2", "display_name": "Claude Writing", "provider": "anthropic", "model_name": "claude", "version_label": "main", "aliases": ["Claude"], "enabled": True},
    {"model_id": "model_3", "display_name": "Gemini", "provider": "gemini", "model_name": "gemini", "version_label": "main", "aliases": ["Gemini"], "enabled": False},
]


def test_parse_single_model():
    result = MentionParser().parse("艾特GPT，请总结论文", MODELS, "model_1")
    assert result.target_model_ids == ["model_1"]
    assert result.clean_text == "请总结论文"


def test_parse_all_models():
    result = MentionParser().parse("艾特所有模型 分别回答", MODELS, "model_1")
    assert result.is_all_models
    assert result.target_model_ids == ["model_1", "model_2"]


def test_parse_disabled_model():
    result = MentionParser().parse("艾特Gemini 回答", MODELS, "model_1")
    assert result.disabled_mentions == ["Gemini"]
