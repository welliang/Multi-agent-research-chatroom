from app.core.memory_compactor import compact_memory, render_shared_memory


def test_compact_memory_tracks_question_and_agent_fact():
    memory = compact_memory(
        None,
        {
            "message_id": "msg_user",
            "role": "user",
            "message_type": "user",
            "speaker": "用户",
            "content": "请比较两个模型的实验结论，并指出还需要验证什么？",
        },
    )
    memory = compact_memory(
        memory,
        {
            "message_id": "msg_agent",
            "role": "assistant",
            "message_type": "assistant",
            "speaker": "DeepSeek V4 Flash",
            "content": "结论：方案 A 的稳定性更好。建议后续补充消融实验和误差分析。",
        },
    )

    assert memory["open_questions"][0]["source_message_id"] == "msg_user"
    assert memory["facts"][0]["source_message_id"] == "msg_agent"
    assert memory["decisions"][0]["source_message_id"] == "msg_agent"
    assert memory["token_estimate"] > 0


def test_render_shared_memory_keeps_traceable_recent_messages():
    memory = {
        "rolling_summary": "- [msg_user] 用户: 请规划 MAS 记忆系统",
        "facts": [{"text": "Agent 已提出摘要分层方案", "source_message_id": "msg_agent", "speaker": "GLM-5.1"}],
        "decisions": [],
        "open_questions": [],
    }
    context = render_shared_memory(
        memory,
        [
            {"message_id": "msg_user", "speaker": "用户", "content": "请规划 MAS 记忆系统"},
            {"message_id": "msg_agent", "speaker": "GLM-5.1", "content": "建议采用摘要 + 引用索引。"},
        ],
    )

    assert "协作上下文摘要" in context
    assert "不是角色设定" in context
    assert "当前接收方" not in context
    assert "[msg_agent]" in context
    assert "最近原文片段" in context
