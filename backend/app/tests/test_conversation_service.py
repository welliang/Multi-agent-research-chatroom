import json

from app import create_app
from app.config import Config
from app.extensions import db
from app.models.db_models import Conversation, ConversationMemory, ConversationSetting, Message
from app.services.conversation_memory_service import ConversationMemoryService
from app.services.conversation_service import ConversationService


def test_delete_conversation_removes_related_records(tmp_path):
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
        },
    )
    app = create_app(test_config)

    with app.app_context():
        conversation = ConversationService.ensure_conversation()
        conversation_id = conversation.id
        user_message = ConversationService.add_message(conversation_id, "user", "如何给最近会话生成摘要？", "user")
        ConversationService.add_message(conversation_id, "assistant", "可以提取首条问题和最近回复。", "assistant")
        ConversationMemoryService.absorb_message(user_message)

        result = ConversationService.delete(conversation_id)

        assert result == {"conversation_id": conversation_id, "deleted": True}
        assert db.session.get(Conversation, conversation_id) is None
        assert Message.query.filter_by(conversation_id=conversation_id).count() == 0
        assert ConversationSetting.query.filter_by(conversation_id=conversation_id).count() == 0
        assert ConversationMemory.query.filter_by(conversation_id=conversation_id).count() == 0


def test_summary_dict_uses_readable_title_and_preview(tmp_path):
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
        },
    )
    app = create_app(test_config)

    with app.app_context():
        conversation = ConversationService.ensure_conversation()
        ConversationService.add_message(conversation.id, "user", "请评估 MAS 共同记忆的成本。", "user")
        ConversationService.add_message(conversation.id, "assistant", "应结合滚动摘要和证据索引。", "assistant")

        summary = ConversationService.summary_dict(conversation)

        assert summary["display_title"] == "请评估 MAS 共同记忆的成本"
        assert "问：请评估 MAS 共同记忆的成本" in summary["preview_summary"]
        assert "答：应结合滚动摘要和证据索引" in summary["preview_summary"]
        assert summary["message_count"] == 2
