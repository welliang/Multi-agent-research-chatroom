from app.core.context_budget import estimate_tokens, fit_text, input_budget


def test_estimate_tokens_counts_cjk_heavier_than_latin():
    cjk = estimate_tokens("研究多智能体记忆系统")  # 10 CJK chars
    latin = estimate_tokens("a" * 10)  # 10 latin chars
    assert cjk > latin
    assert estimate_tokens("") == 0


def test_input_budget_scales_with_context_window():
    small = input_budget(32_768, 4096)
    large = input_budget(1_000_000, 8192)
    assert large > small
    # Always leaves room for output and a floor.
    assert small >= 1024
    assert small < 32_768


def test_fit_text_trims_to_budget_keeping_head_and_tail():
    text = "开头部分" + ("中" * 5000) + "结尾部分"
    trimmed = fit_text(text, 200)
    assert len(trimmed) < len(text)
    assert trimmed.startswith("开头")
    assert "结尾部分" in trimmed
    # Short text under budget is returned unchanged.
    assert fit_text("短文本", 1000) == "短文本"
    assert fit_text("", 100) == ""
