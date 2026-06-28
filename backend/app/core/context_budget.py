"""Token-budget helpers for assembling per-model context.

Context size used to be governed only by fixed character constants regardless of
the target model's window (a 32k model and a 1M model received identical memory +
file context). These helpers size the injected context against each model's
``max_context`` and the requested ``max_output`` so small-window models don't get
their actual question crowded out and silently truncated provider-side.

Token counting is a deliberately cheap heuristic (no per-provider tokenizer):
CJK characters count ~1 token each, other characters ~0.25 — good enough for
budgeting, intentionally conservative.
"""

from __future__ import annotations


def estimate_tokens(text: str | None) -> int:
    if not text:
        return 0
    cjk = 0
    for ch in text:
        if "一" <= ch <= "鿿" or "぀" <= ch <= "ヿ":
            cjk += 1
    other = len(text) - cjk
    return int(cjk + other / 4) + 1


def input_budget(max_context: int | None, max_output_tokens: int | None, safety_ratio: float = 0.85, reserve: int = 512) -> int:
    """Tokens available for INPUT after reserving room for the model's output."""
    context = int(max_context or 32768)
    output = int(max_output_tokens or 4096)
    usable = int(context * safety_ratio) - output - reserve
    return max(1024, usable)


def fit_text(text: str | None, token_limit: int) -> str:
    """Trim text to roughly ``token_limit`` tokens, keeping head and tail."""
    if not text:
        return ""
    if token_limit <= 0:
        return ""
    tokens = estimate_tokens(text)
    if tokens <= token_limit:
        return text
    # Scale the token budget into a CHARACTER budget using this text's own
    # char/token ratio (≈1 for CJK, ≈4 for latin). Treating tokens as characters
    # would over-trim latin text ~4x.
    ratio = len(text) / max(1, tokens)
    char_budget = max(8, int(token_limit * ratio))
    if len(text) <= char_budget:
        return text
    separator = "\n…[截断]…\n"
    content_budget = max(8, char_budget - len(separator))
    head = int(content_budget * 0.7)
    tail = content_budget - head
    if tail <= 0:
        result = text[:content_budget].rstrip() + "…"
    else:
        result = f"{text[:head].rstrip()}{separator}{text[-tail:].lstrip()}"
    # Hard guarantee: never exceed the requested token budget.
    if estimate_tokens(result) > token_limit:
        result = result[:char_budget]
    return result


def pack_sections(budget: int, sections: list[dict]) -> list[str]:
    """Greedily fit prioritized text sections into a total token budget.

    ``sections`` is a list of {"text": str, "cap_ratio": float} in PRIORITY order
    (highest first). Each section is trimmed to min(cap_ratio*budget, remaining).
    Returns the fitted texts in the SAME order; the sum never exceeds ``budget``.
    """
    remaining = max(0, int(budget))
    fitted: list[str] = []
    for section in sections:
        text = (section or {}).get("text") or ""
        if not text or remaining <= 0:
            fitted.append("")
            continue
        cap_ratio = float(section.get("cap_ratio", 1.0) or 1.0)
        limit = min(int(budget * cap_ratio), remaining)
        piece = fit_text(text, limit)
        fitted.append(piece)
        remaining -= estimate_tokens(piece)
    return fitted
