import json

from app import create_app
from app.config import Config
from app.core.context_budget import estimate_tokens, pack_sections
from app.services.conversation_memory_service import ConversationMemoryService
from app.services.conversation_service import ConversationService
from app.services.retrieval_service import RetrievalService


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


def test_pack_sections_respects_budget_and_priority():
    fitted = pack_sections(
        100,
        [
            {"text": "高优先级" * 50, "cap_ratio": 0.4},
            {"text": "次要内容" * 50, "cap_ratio": 0.4},
            {"text": "低优先级" * 50, "cap_ratio": 0.4},
        ],
    )
    total = sum(estimate_tokens(piece) for piece in fitted)
    assert total <= 100
    # First (highest-priority) section keeps content; later sections may be empty.
    assert fitted[0]


def test_retrieval_finds_relevant_older_message(tmp_path):
    app = make_app(tmp_path)
    with app.app_context():
        conversation = ConversationService.ensure_conversation(title="retrieval")
        ConversationService.add_message(
            conversation.id, "assistant", "光合作用的关键酶是Rubisco，负责固定二氧化碳。", "assistant", status="completed"
        )
        ConversationService.add_message(
            conversation.id, "assistant", "今天天气不错，适合散步喝咖啡聊聊电影。", "assistant", status="completed"
        )

        results = RetrievalService.retrieve(
            conversation.id, "Rubisco 固定二氧化碳 的机制是什么", token_budget=500, top_k=3
        )

        assert results
        assert any("Rubisco" in item["text"] for item in results)
        rendered = RetrievalService.render(results)
        assert "相关历史片段" in rendered


def test_maybe_compress_folds_old_turns_with_summarizer(tmp_path):
    app = make_app(tmp_path)
    with app.app_context():
        conversation = ConversationService.ensure_conversation(title="compress")
        for index in range(30):
            role = "user" if index % 2 == 0 else "assistant"
            message_type = "user" if role == "user" else "assistant"
            ConversationService.add_message(
                conversation.id, role, f"第{index}条：" + "研究讨论内容" * 20, message_type, status="completed"
            )

        calls = []

        def fake_summarizer(previous, transcript):
            calls.append((previous, transcript))
            return "阶段摘要：已覆盖前述讨论的关键结论与未决问题。"

        memory = ConversationMemoryService.maybe_compress(conversation.id, fake_summarizer)
        assert calls, "summarizer should run once the buffer overflows"
        assert "阶段摘要" in (memory.rolling_summary or "")
        marker = memory.summarized_through_message_id
        assert marker

        # No new messages -> no further summarization.
        calls.clear()
        memory2 = ConversationMemoryService.maybe_compress(conversation.id, fake_summarizer)
        assert not calls
        assert memory2.summarized_through_message_id == marker


def test_maybe_compress_fallback_without_summarizer(tmp_path):
    app = make_app(tmp_path)
    with app.app_context():
        conversation = ConversationService.ensure_conversation(title="fallback")
        for index in range(30):
            ConversationService.add_message(
                conversation.id, "assistant", f"第{index}条证据：" + "实验观察" * 25, "assistant", status="completed"
            )

        memory = ConversationMemoryService.maybe_compress(conversation.id, None)
        assert memory.rolling_summary  # deterministic concat fallback
        assert memory.summarized_through_message_id


def test_embedding_store_persists_and_reuses(tmp_path, monkeypatch):
    app = make_app(tmp_path)
    with app.app_context():
        app.config["EMBEDDING_BASE_URL"] = "http://x"
        app.config["EMBEDDING_API_KEY"] = "y"
        app.config["EMBEDDING_MODEL"] = "m"

        calls = {"count": 0}

        def fake_embed(texts):
            calls["count"] += 1
            return [[float(len(text)), 1.0, 0.0] for text in texts]

        monkeypatch.setattr(
            "app.services.embedding_service.EmbeddingService.embed", staticmethod(fake_embed)
        )

        from app.services.embedding_service import EmbeddingStore

        candidates = [
            {"owner_type": "message", "owner_id": "m1", "conversation_id": "c1", "text": "hello world"},
            {"owner_type": "message", "owner_id": "m2", "conversation_id": "c1", "text": "光合作用"},
        ]
        first = EmbeddingStore.ensure(candidates)
        assert ("message", "m1") in first and ("message", "m2") in first
        after_first = calls["count"]

        # Second call: vectors persisted -> no new embedding API call.
        second = EmbeddingStore.ensure(candidates)
        assert calls["count"] == after_first
        assert second[("message", "m1")] == first[("message", "m1")]


def test_short_conversation_is_not_summarized(tmp_path):
    app = make_app(tmp_path)
    with app.app_context():
        conversation = ConversationService.ensure_conversation(title="short")
        ConversationService.add_message(conversation.id, "user", "你好", "user", status="completed")
        ConversationService.add_message(conversation.id, "assistant", "你好，有什么可以帮你", "assistant", status="completed")

        memory = ConversationMemoryService.maybe_compress(conversation.id, lambda p, t: "X")
        assert not memory.summarized_through_message_id
        assert not (memory.rolling_summary or "")
