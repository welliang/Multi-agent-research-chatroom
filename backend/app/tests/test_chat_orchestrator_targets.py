import json

from app import create_app
from app.config import Config
from app.core.chat_orchestrator import ChatOrchestrator
from app.core.mention_parser import MentionParseResult
from app.extensions import db
from app.models.db_models import ModelConfig
from app.utils.crypto_utils import encrypt_secret


def make_app(tmp_path):
    model_config_path = tmp_path / "model_configs.json"
    model_config_path.write_text(json.dumps({"models": []}), encoding="utf-8")
    test_config = type(
        "TestConfig",
        (Config,),
        {
            "TESTING": True,
            "DATA_DIR": tmp_path,
            "CONFIG_DIR": tmp_path,
            "OUTPUT_DIR": tmp_path / "outputs",
            "MODEL_CONFIG_PATH": model_config_path,
            "DATABASE_PATH": tmp_path / "test.db",
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
            "ENABLE_DEMO_MODE": False,
            "ENABLE_AUTO_COMMENT": False,
        },
    )
    return create_app(test_config)


def test_explicit_target_model_ids_override_default_route():
    parse_result = MentionParseResult(clean_text="分析这篇论文", target_model_ids=["default_model"])
    models = [
        {"model_id": "model_a", "display_name": "Agent A", "enabled": True, "has_api_key": True},
        {"model_id": "model_b", "display_name": "Agent B", "enabled": True, "has_api_key": True},
    ]

    ChatOrchestrator()._apply_explicit_targets(parse_result, ["model_b"], models)

    assert parse_result.target_model_ids == ["model_b"]
    assert parse_result.mentioned_aliases == ["Agent B"]


def test_explicit_all_targets_all_configured_models():
    parse_result = MentionParseResult(clean_text="开放讨论", target_model_ids=["default_model"])
    models = [
        {"model_id": "model_a", "display_name": "Agent A", "enabled": True, "has_api_key": True},
        {"model_id": "model_b", "display_name": "Agent B", "enabled": True, "has_api_key": True},
    ]

    ChatOrchestrator()._apply_explicit_targets(parse_result, ["__all__"], models)

    assert parse_result.is_all_models
    assert parse_result.target_model_ids == ["model_a", "model_b"]


def test_image_generation_intent_detection():
    orchestrator = ChatOrchestrator()

    assert orchestrator._is_image_generation_intent("帮我生成一个类似的图片")
    assert orchestrator._is_image_generation_intent("draw an image of a research dashboard")
    assert not orchestrator._is_image_generation_intent("帮我分析这张图片是什么")


def test_image_generation_intent_does_not_misfire_on_diagrams_or_drafts():
    orchestrator = ChatOrchestrator()

    # "做一个流程图" / "出一版" are NOT image-generation requests.
    assert not orchestrator._is_image_generation_intent("帮我做一个流程图说明实验步骤")
    assert not orchestrator._is_image_generation_intent("请出一版研究方案大纲")
    assert not orchestrator._is_image_generation_intent("分析这张照片里的细胞形态")
    # But an explicit generation verb + image noun still fires.
    assert orchestrator._is_image_generation_intent("生成一张科研配图")


def test_image_generation_task_is_gated_by_task_and_discussion_mode():
    orchestrator = ChatOrchestrator()

    assert orchestrator._is_image_generation_task("image", "普通描述", "direct")
    assert orchestrator._is_image_generation_task("chat", "帮我生成一个类似的图片", "direct")
    assert not orchestrator._is_image_generation_task("research", "帮我生成一个类似的图片", "open_chat")
    assert not orchestrator._is_image_generation_task("synthesis", "帮我生成一个类似的图片", "converge")


def test_image_generation_count_detects_single_or_group_prompt():
    orchestrator = ChatOrchestrator()

    assert orchestrator._image_generation_count_from_prompt("帮我生成4张科研插画") == 4
    assert orchestrator._image_generation_count_from_prompt("生成一组图用于汇报") == 4
    assert orchestrator._image_generation_count_from_prompt("生成一张图") == 1


def test_image_generation_response_returns_public_dict(tmp_path, monkeypatch):
    app = make_app(tmp_path)

    def fake_generate(*_args, **_kwargs):
        return {
            "provider_family": "doubao",
            "image_model": "doubao-seedream-test",
            "size": "2K",
            "outputs": [
                {
                    "output_id": "image.png",
                    "file_name": "image.png",
                    "relative_path": "image.png",
                    "file_type": "png",
                    "file_size": 10,
                    "created_at": "2026-01-01T00:00:00+00:00",
                }
            ],
            "duration_ms": 42,
        }

    monkeypatch.setattr("app.core.chat_orchestrator.ImageGenerationService.generate", fake_generate)

    with app.app_context():
        model = ModelConfig(
            provider="openai_responses",
            display_name="Doubao",
            model_name="doubao-seed-2-0-lite-260428",
            version_label="doubao",
            base_url="https://ark.cn-beijing.volces.com/api/v3",
            encrypted_api_key=encrypt_secret("ark-test", app.config["API_KEY_ENCRYPTION_SECRET"]),
            enabled=True,
        )
        db.session.add(model)
        db.session.commit()
        conversation = ChatOrchestrator()._try_image_generation(
            "conv_test",
            "msg_test",
            model,
            "帮我生成一个图片",
            {"effective_thinking_mode": "off", "thinking_budget": 0},
            [],
        )

        assert conversation["message_type"] == "assistant"
        assert conversation["status"] == "completed"
        assert "/api/v1/tools/outputs/download?path=image.png" in conversation["content"]


def test_image_generation_response_uses_requested_image_model(tmp_path, monkeypatch):
    app = make_app(tmp_path)

    def fake_generate(*_args, **kwargs):
        assert kwargs["image_model"] == "doubao-seedream-5-0-260128"
        assert kwargs["max_images"] == 4
        assert kwargs["output_format"] == "png"
        return {
            "provider_family": "doubao",
            "image_model": kwargs["image_model"],
            "size": "2K",
            "outputs": [
                {
                    "output_id": "image.png",
                    "file_name": "image.png",
                    "relative_path": "image.png",
                    "file_type": "png",
                    "file_size": 10,
                    "created_at": "2026-01-01T00:00:00+00:00",
                }
            ],
            "duration_ms": 42,
        }

    monkeypatch.setattr("app.core.chat_orchestrator.ImageGenerationService.generate", fake_generate)

    with app.app_context():
        model = ModelConfig(
            provider="openai_responses",
            display_name="Doubao",
            model_name="doubao-seed-2-0-lite-260428",
            version_label="doubao",
            base_url="https://ark.cn-beijing.volces.com/api/v3",
            encrypted_api_key=encrypt_secret("ark-test", app.config["API_KEY_ENCRYPTION_SECRET"]),
            enabled=True,
        )
        db.session.add(model)
        db.session.commit()
        response = ChatOrchestrator()._try_image_generation(
            "conv_test",
            "msg_test",
            model,
            "帮我生成一组图",
            {"effective_thinking_mode": "off", "thinking_budget": 0},
            [],
            {"task_mode": "image", "discussion_mode": "direct"},
            image_model="doubao-seedream-5-0-260128",
            max_images=4,
            output_format="png",
        )

        assert response["status"] == "completed"


def test_open_discussion_does_not_route_image_intent_to_image_service(tmp_path, monkeypatch):
    app = make_app(tmp_path)

    def fail_generate(*_args, **_kwargs):
        raise AssertionError("open discussion should not call image generation")

    monkeypatch.setattr("app.core.chat_orchestrator.ImageGenerationService.generate", fail_generate)

    with app.app_context():
        model = ModelConfig(
            provider="openai_responses",
            display_name="Doubao",
            model_name="doubao-seed-2-0-lite-260428",
            version_label="doubao",
            base_url="https://ark.cn-beijing.volces.com/api/v3",
            encrypted_api_key=encrypt_secret("ark-test", app.config["API_KEY_ENCRYPTION_SECRET"]),
            enabled=True,
        )
        db.session.add(model)
        db.session.commit()

        response = ChatOrchestrator()._try_image_generation(
            "conv_test",
            "msg_test",
            model,
            "帮我生成一个类似的图片，但这是开放讨论里引用的历史话题",
            {"effective_thinking_mode": "off", "thinking_budget": 0},
            [],
            {"task_mode": "research", "discussion_mode": "open_chat"},
        )

        assert response is None
