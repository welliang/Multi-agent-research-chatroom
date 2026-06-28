import html
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from urllib.parse import quote_plus

import requests


# Short-lived in-process cache so repeated sends in a conversation (and the
# multi-model fan-out within one send) don't re-fetch the same query.
_CACHE_TTL_SECONDS = 120
_RESULT_CACHE: dict[str, tuple[float, dict]] = {}


SEARCH_INTENT_MARKERS = (
    "联网",
    "网搜索",
    "搜索",
    "检索",
    "查一下",
    "查找",
    "今天",
    "今日",
    "最新",
    "新闻",
    "实时",
    "当前",
    "现在",
    "search",
    "web",
    "internet",
    "latest",
    "today",
    "news",
    "current",
    "real-time",
)


class WebSearchService:
    DEFAULT_PROVIDER = "bing_news_rss"

    @staticmethod
    def has_search_intent(text: str):
        normalized = (text or "").lower()
        return any(marker.lower() in normalized for marker in SEARCH_INTENT_MARKERS)

    @staticmethod
    def context_bundle_for_prompt(prompt_text: str, max_results=6):
        # Check intent on the raw prompt FIRST and bail out before running the
        # ~10 regex normalization passes for the common no-search case.
        if not WebSearchService.has_search_intent(prompt_text):
            return {"context": "", "metadata": {}}
        query = WebSearchService._query_from_prompt(prompt_text)
        if not query:
            return {"context": "", "metadata": {}}
        cached = WebSearchService._cache_get(query)
        if cached is not None:
            return cached
        try:
            results = WebSearchService._bing_news_rss(query, max_results=max_results)
            metadata = {
                "enabled": True,
                "external_fallback": True,
                "provider": WebSearchService.DEFAULT_PROVIDER,
                "query": query,
                "result_count": len(results),
                "results": results,
                "generated_at": datetime.now(timezone.utc).isoformat(),
            }
            bundle = {"context": WebSearchService._render_context(query, results), "metadata": metadata}
            WebSearchService._cache_put(query, bundle)
            return bundle
        except Exception as error:
            return {
                "context": "",
                "metadata": {
                    "enabled": False,
                    "external_fallback": True,
                    "provider": WebSearchService.DEFAULT_PROVIDER,
                    "query": query,
                    "result_count": 0,
                    "results": [],
                    "error": str(error)[:240],
                    "generated_at": datetime.now(timezone.utc).isoformat(),
                },
            }

    @staticmethod
    def _cache_get(query: str):
        entry = _RESULT_CACHE.get(query)
        if not entry:
            return None
        stamped, bundle = entry
        if time.monotonic() - stamped > _CACHE_TTL_SECONDS:
            _RESULT_CACHE.pop(query, None)
            return None
        return bundle

    @staticmethod
    def _cache_put(query: str, bundle: dict):
        # Bound the cache so it can't grow without limit on a long-running server.
        if len(_RESULT_CACHE) > 256:
            _RESULT_CACHE.clear()
        _RESULT_CACHE[query] = (time.monotonic(), bundle)

    @staticmethod
    def _bing_news_rss(query: str, max_results=6):
        url = f"https://www.bing.com/news/search?q={quote_plus(query)}&format=RSS"
        response = requests.get(
            url,
            headers={
                "Accept": "application/rss+xml, application/xml, text/xml, */*",
                "User-Agent": "Mozilla/5.0 AIResearchChat/1.0",
            },
            timeout=10,
        )
        response.raise_for_status()
        root = ET.fromstring(response.text)
        results = []
        for item in root.findall("./channel/item")[:max_results]:
            title = WebSearchService._clean_text(item.findtext("title"))
            link = WebSearchService._clean_text(item.findtext("link"))
            summary = WebSearchService._clean_text(item.findtext("description"))
            published = WebSearchService._clean_text(item.findtext("pubDate"))
            if not title and not summary:
                continue
            results.append(
                {
                    "title": title,
                    "url": link,
                    "snippet": summary,
                    "published_at": published,
                    "source": WebSearchService._source_from_item(item),
                }
            )
        return results

    @staticmethod
    def _render_context(query: str, results: list[dict]):
        if not results:
            return (
                "外部联网搜索已尝试，但没有取得可用结果。请明确告知用户当前没有拿到搜索结果，不要编造新闻。"
            )
        lines = [
            "外部联网搜索摘要：",
            f"查询：{query}",
            "使用方式：下面结果来自外部搜索 RSS。回答时必须区分搜索结果与模型推断；涉及今天、最新、新闻时优先引用这些结果，不要声称自己无法联网。",
            "",
        ]
        for index, result in enumerate(results, start=1):
            lines.append(f"[web_{index}] {result.get('title') or '未命名结果'}")
            if result.get("source"):
                lines.append(f"来源：{result['source']}")
            if result.get("published_at"):
                lines.append(f"时间：{result['published_at']}")
            if result.get("snippet"):
                lines.append(f"摘要：{result['snippet']}")
            if result.get("url"):
                lines.append(f"链接：{result['url']}")
            lines.append("")
        return "\n".join(lines).strip()

    @staticmethod
    def _query_from_prompt(prompt_text: str):
        original = prompt_text or ""
        normalized = re.sub(r"\s+", " ", original).strip()
        normalized = re.sub(r"^(任务目标|回答参数|用户原始任务)[:：].{0,120}", "", normalized).strip()
        normalized = re.sub(r"(请|帮我|帮忙|联网搜索|网搜索|联网查找|联网检索|联网|搜索|检索|查一下|查找)", " ", normalized)
        normalized = re.sub(r"(今天|今日)\s*的?\s*(新闻|要闻|资讯)", r"\1 \2", normalized)
        normalized = re.split(r"[，,。；;]\s*(请|用|列出|总结|回答|告诉|给出)", normalized, maxsplit=1)[0]
        if any(marker in normalized for marker in ("新闻", "要闻", "资讯")):
            normalized = re.split(r"(列出|总结|回答|告诉|给出|用一句话|用一段话)", normalized, maxsplit=1)[0]
        normalized = re.sub(r"\s+", " ", normalized).strip(" ，,。.")
        if WebSearchService._needs_today_hint(original, normalized):
            today = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")
            normalized = re.sub(r"\b(today)\b|今天|今日", " ", normalized, flags=re.IGNORECASE)
            normalized = re.sub(r"\s+", " ", normalized).strip(" ，,。.")
            normalized = f"{today} {normalized}".strip()
        return normalized[:180] or "今天 新闻"

    @staticmethod
    def _needs_today_hint(original: str, query: str):
        haystack = f"{original} {query}".lower()
        if re.search(r"\d{4}[-年/]\d{1,2}[-月/]\d{1,2}", haystack):
            return False
        return any(marker in haystack for marker in ("今天", "今日", "最新", "新闻", "today", "latest", "news"))

    @staticmethod
    def _clean_text(value):
        text = html.unescape(value or "")
        text = re.sub(r"<[^>]+>", " ", text)
        text = re.sub(r"\s+", " ", text).strip()
        return text

    @staticmethod
    def _source_from_item(item):
        for child in item:
            if child.tag.lower().endswith("source"):
                return WebSearchService._clean_text(child.text)
        return ""
