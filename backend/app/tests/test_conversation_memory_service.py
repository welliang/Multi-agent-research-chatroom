import json

from app import create_app
from app.config import Config
from app.services.conversation_memory_service import ConversationMemoryService
from app.services.conversation_service import ConversationService


def test_conversation_memory_service_persists_context(tmp_path):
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
        conversation = ConversationService.ensure_conversation(title="memory test")
        user_message = ConversationService.add_message(conversation.id, "user", "请记录这个研究问题：如何控制 MAS 上下文成本？", "user")
        ConversationMemoryService.absorb_message(user_message)
        memory = ConversationMemoryService.detail(conversation.id)
        context = ConversationMemoryService.context_for_agent(conversation.id)

    assert memory["open_questions"]
    assert "协作上下文摘要" in context
    assert "不是角色设定" in context
    assert user_message.id in context
