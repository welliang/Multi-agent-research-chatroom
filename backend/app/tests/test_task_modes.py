from types import SimpleNamespace

from app.core.chat_orchestrator import ChatOrchestrator


def test_task_mode_aliases_and_defaults():
    orchestrator = ChatOrchestrator()

    assert orchestrator._normalize_task_mode("ppt") == "slides"
    assert orchestrator._normalize_task_mode("image_generation") == "image"
    assert orchestrator._normalize_task_mode("unknown") == "chat"


def test_task_mode_coerces_interactive_discussion():
    orchestrator = ChatOrchestrator()

    assert orchestrator._normalize_discussion_mode("direct", "research") == "open_chat"
    assert orchestrator._normalize_discussion_mode("direct", "report") == "converge"
    assert orchestrator._normalize_discussion_mode("open_chat", "report") == "open_chat"
    assert orchestrator._normalize_discussion_mode("direct", "image") == "direct"


def test_discussion_prompt_includes_task_and_prior_turns():
    orchestrator = ChatOrchestrator()
    model = SimpleNamespace(display_name="Agent B")

    prompt = orchestrator._discussion_prompt(
        "Analyze this paper",
        "converge",
        "report",
        model,
        [{"model": "Agent A", "content": "Prior claim about evidence quality."}],
        2,
        3,
    )

    assert "研究报告" in prompt
    assert "第 2/3 位" in prompt
    assert "Agent A" in prompt
    assert "Prior claim about evidence quality" in prompt


def test_chat_response_style_prompt_changes_output_policy():
    prompt = ChatOrchestrator._task_prompt("Explain the result", "chat", chat_response_style="thorough")

    assert "回复参数：详解" in prompt
    assert "Explain the result" in prompt


def test_convergence_depth_prompt_changes_revision_policy():
    prompt = ChatOrchestrator._task_prompt("Merge these ideas", "synthesis", convergence_depth="rebuild")

    assert "收敛参数：重构" in prompt
    assert "Merge these ideas" in prompt
