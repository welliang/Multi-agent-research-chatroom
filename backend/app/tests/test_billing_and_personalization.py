import json
from types import SimpleNamespace

from app import create_app
from app.config import Config
from app.core.chat_orchestrator import ChatOrchestrator
from app.extensions import db
from app.models.db_models import ModelConfig
from app.services.billing_service import BillingService
from app.services.conversation_service import ConversationService
from app.services.pricing_service import PricingService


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
            "MODEL_CONFIG_PATH": model_config_path,
            "DATABASE_PATH": tmp_path / "test.db",
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
            "ENABLE_DEMO_MODE": False,
            "ENABLE_AUTO_COMMENT": False,
            "BILLING_TIMEZONE": "Asia/Shanghai",
        },
    )
    return create_app(test_config)


def test_billing_summary_uses_recorded_usage_and_model_price(tmp_path):
    app = make_app(tmp_path)
    with app.app_context():
        model = ModelConfig(
            provider="anthropic",
            display_name="Claude Sonnet",
            model_name="claude-sonnet-4-5",
            version_label="anthropic",
            aliases=["Claude"],
            base_url="https://api.anthropic.com/v1",
            encrypted_api_key="encrypted",
            enabled=True,
        )
        db.session.add(model)
        db.session.commit()
        conversation = ConversationService.ensure_conversation(default_model_id=model.id)
        ConversationService.add_message(
            conversation.id,
            "assistant",
            "answer",
            "assistant",
            model_id=model.id,
            meta={"usage": {"input_tokens": 1_000_000, "output_tokens": 1_000_000, "estimated": False}},
        )

        summary = BillingService.summary()

        assert summary["ranges"]["all"]["input_tokens"] == 1_000_000
        assert summary["ranges"]["all"]["output_tokens"] == 1_000_000
        assert summary["ranges"]["all"]["total_cost_usd"] == 18.0
        assert summary["by_model"][0]["price"]["estimated"] is False


def test_billing_summary_marks_missing_usage_as_estimated(tmp_path):
    app = make_app(tmp_path)
    with app.app_context():
        model = ModelConfig(
            provider="openai_compatible",
            display_name="Custom",
            model_name="custom-model",
            version_label="custom",
            aliases=[],
            base_url="https://example.test/v1",
            encrypted_api_key="encrypted",
            enabled=True,
        )
        db.session.add(model)
        db.session.commit()
        conversation = ConversationService.ensure_conversation(default_model_id=model.id)
        ConversationService.add_message(conversation.id, "assistant", "x" * 400, "assistant", model_id=model.id)

        summary = BillingService.summary()

        assert summary["ranges"]["all"]["output_tokens"] >= 100
        assert summary["ranges"]["all"]["estimated"] is True
        assert summary["by_model"][0]["price"]["estimated"] is True


def test_billing_summary_breaks_out_tool_usage(tmp_path):
    app = make_app(tmp_path)
    with app.app_context():
        model = ModelConfig(
            provider="openai_responses",
            display_name="Doubao",
            model_name="doubao-seed-2-0-lite-260428",
            version_label="doubao",
            aliases=[],
            base_url="https://ark.cn-beijing.volces.com/api/v3",
            encrypted_api_key="encrypted",
            enabled=True,
        )
        db.session.add(model)
        db.session.commit()
        conversation = ConversationService.ensure_conversation(default_model_id=model.id)
        ConversationService.add_message(
            conversation.id,
            "assistant",
            "generated",
            "assistant",
            model_id=model.id,
            meta={
                "usage": {"input_tokens": 1000, "output_tokens": 500, "estimated": False},
                "web_search": {"enabled": True, "external_fallback": True, "result_count": 3},
                "runtime": {
                    "image_generation": {"image_model": "doubao-seedream-5-0-260128", "max_images": 2, "web_search": True},
                    "output_artifacts": [{"relative_path": "a.png"}, {"relative_path": "b.png"}],
                },
            },
        )

        summary = BillingService.summary()
        tools = {item["kind"]: item for item in summary["by_tool"]}

        assert tools["external_web_search"]["calls"] == 1
        assert tools["external_web_search"]["units"] == 3
        assert tools["native_web_search"]["estimated"] is True
        assert tools["image_generation"]["units"] == 2
        assert tools["output_artifact"]["units"] == 2
        assert "tool_cost_usd" in summary["totals"]
        assert "token_cost_usd" in summary["ranges"]["all"]


def test_personalization_context_is_merged_into_messages(tmp_path):
    app = make_app(tmp_path)
    with app.app_context():
        conversation = ConversationService.ensure_conversation()
        ConversationService.add_message(conversation.id, "user", "请记住我的研究对象是 MAS。", "user")

        model = SimpleNamespace(max_context=128000, default_max_output=4096)
        messages = ChatOrchestrator()._compose_messages(
            conversation.id,
            "请继续。",
            model,
            {"personalization_context": "用户长期偏好：回答要专业，并避免空泛鼓励。"},
            mode="direct",
        )

        system = next((m["content"] for m in messages if m["role"] == "system"), "")
        joined = "\n".join(m["content"] for m in messages)
        # personalization lands in the system message; the real prior user turn
        # (with "MAS") is injected as a native user message, not flattened away.
        assert "用户长期偏好" in system
        assert "避免空泛鼓励" in system
        assert "MAS" in joined
        assert messages[-1] == {"role": "user", "content": "请继续。"}


def test_pricing_cost_formula():
    price = PricingService.price_for_model(
        type(
            "Model",
            (),
            {
                "provider": "anthropic",
                "model_name": "claude-sonnet-4-5",
                "version_label": "anthropic",
                "base_url": "https://api.anthropic.com/v1",
                "display_name": "Claude Sonnet",
            },
        )()
    )

    assert PricingService.estimate_cost_usd(2_000_000, 1_000_000, price) == 21.0
