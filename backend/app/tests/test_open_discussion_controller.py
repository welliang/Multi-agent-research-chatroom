from types import SimpleNamespace

from app.core.open_discussion_controller import (
    OpenDiscussionController,
    normalize_round_limit,
    parse_judge_decision,
)


def model(model_id, name=None, model_name="demo-pro", support_thinking=False, max_context=128000):
    return SimpleNamespace(
        id=model_id,
        display_name=name or model_id,
        model_name=model_name,
        version_label=model_name,
        support_thinking=support_thinking,
        max_context=max_context,
    )


def test_round_limit_normalization_clamps_to_supported_values():
    assert normalize_round_limit(None) == 12
    assert normalize_round_limit(3) == 6
    assert normalize_round_limit(17) == 12
    assert normalize_round_limit(99) == 40


def test_scheduler_breaks_two_agent_ping_pong_when_third_agent_exists():
    agent_a = model("a")
    agent_b = model("b")
    agent_c = model("c")
    controller = OpenDiscussionController("topic", speech_depth="deep", round_limit=12)

    controller.update_after_turn(agent_a, "Claim A introduces the frame.", "frame")
    controller.update_after_turn(agent_b, "Claim B responds to A.", "respond")
    selected, action = controller.select_next_speaker([agent_a, agent_b, agent_c])

    assert selected.id == "c"
    assert action


def test_judge_json_is_parsed_and_normalized():
    decision = parse_judge_decision(
        '{"decision":"stop","confidence":0.82,"reason":"covered enough","missing":["none"]}'
    )

    assert decision["decision"] == "stop"
    assert decision["confidence"] == 0.82
    assert decision["missing"] == ["none"]


def test_judge_runs_just_before_round_limit_even_off_interval():
    controller = OpenDiscussionController("topic", speech_depth="spark", round_limit=6)  # min 4, interval 3
    controller.state.turns = [object()] * 5  # round_limit - 1
    assert controller.should_run_judge()
    controller.state.turns = [object()] * 4  # 4 % 3 != 0 and != round_limit-1
    assert not controller.should_run_judge()


def test_no_progress_stop_triggers_for_repetitive_two_model_debate():
    agent_a = model("a")
    agent_b = model("b")
    controller = OpenDiscussionController("topic", speech_depth="spark", round_limit=12)  # min 4

    # Content that yields no new claims/questions/disagreements each turn.
    for index in range(5):
        speaker = agent_a if index % 2 == 0 else agent_b
        controller.update_after_turn(speaker, "嗯。", "respond")

    stop, reason = controller.should_stop()
    assert stop
    assert "新增" in reason or "新信息" in reason


def test_blackboard_updates_from_agent_turns():
    agent = model("glm", "GLM")
    controller = OpenDiscussionController("topic", speech_depth="spark", round_limit=6)

    controller.update_after_turn(
        agent,
        "The design needs a shared memory ledger? It should preserve claims and unresolved questions.",
        "respond",
    )

    public_state = controller.state.public_dict()
    assert public_state["turn_count"] == 1
    assert public_state["claims"]
    assert public_state["open_questions"]
    assert "glm" in public_state["agent_stances"]
