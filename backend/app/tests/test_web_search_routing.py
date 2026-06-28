from types import SimpleNamespace

from app.core.chat_orchestrator import ChatOrchestrator
from app.services.web_search_service import WebSearchService


def test_web_search_service_builds_context_from_rss_results(monkeypatch):
    monkeypatch.setattr(
        WebSearchService,
        "_bing_news_rss",
        staticmethod(
            lambda query, max_results=6: [
                {
                    "title": "今日要闻标题",
                    "url": "https://example.com/news",
                    "snippet": "这是一条新闻摘要。",
                    "published_at": "Sun, 14 Jun 2026 08:00:00 GMT",
                    "source": "Example News",
                }
            ]
        ),
    )

    bundle = WebSearchService.context_bundle_for_prompt("联网搜索今天的新闻")

    assert bundle["metadata"]["enabled"] is True
    assert bundle["metadata"]["external_fallback"] is True
    assert bundle["metadata"]["result_count"] == 1
    assert "今日要闻标题" in bundle["context"]
    assert "不要声称自己无法联网" in bundle["context"]


def test_external_web_context_injects_only_for_non_native_web_models():
    deepseek = SimpleNamespace(
        provider="deepseek",
        display_name="DeepSeek V4 Flash",
        model_name="deepseek-v4-flash",
        version_label="deepseek",
        base_url="https://api.deepseek.com",
        support_streaming=True,
        support_thinking=True,
        support_tools=True,
        support_files=False,
        support_vision=False,
    )
    doubao = SimpleNamespace(
        provider="openai_responses",
        display_name="豆包-Seed-2.0",
        model_name="doubao-seed-2-0-lite-260428",
        version_label="doubao",
        base_url="https://ark.cn-beijing.volces.com/api/v3",
        support_streaming=True,
        support_thinking=False,
        support_tools=False,
        support_files=False,
        support_vision=True,
    )

    assert "外部联网搜索摘要" in ChatOrchestrator._model_file_context("", "外部联网搜索摘要", deepseek)
    assert ChatOrchestrator._model_file_context("", "外部联网搜索摘要", doubao) == ""


def test_web_search_query_ignores_answer_format_instruction():
    query = WebSearchService._query_from_prompt("联网搜索今天的新闻，请用一句话列出前两条搜索结果标题。")

    assert query.endswith("新闻")
    assert "列出" not in query
    assert "一句话" not in query
