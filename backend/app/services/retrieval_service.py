"""Long-term retrieval memory.

Given the current question, pull the most relevant OLDER conversation turns and
file chunks (those not already in the verbatim working window) so specifics that
the rolling summary smoothed away can still be recovered.

Backend:
- Lexical scoring (token overlap, length-normalized) — always available, zero deps.
- Embedding rerank when EmbeddingService is configured (true vector retrieval):
  a cheap lexical prefilter selects candidates, then cosine similarity reranks.
"""

import math
import re

from flask import current_app

from app.core.context_budget import estimate_tokens, fit_text
from app.models.db_models import FileChunk, Message
from app.services.embedding_service import EmbeddingService, EmbeddingStore


_LATIN_RE = re.compile(r"[a-z0-9]{2,}")
_CJK_RUN_RE = re.compile(r"[一-鿿]+")


def _tokens(text: str) -> list[str]:
    """Latin words + CJK character bigrams.

    Chinese is not whitespace-segmented, so a contiguous run becomes one giant
    token under naive splitting and never matches a query substring. Character
    bigrams (a standard CJK IR trick) make overlap scoring work without a
    segmenter dependency.
    """
    lowered = (text or "").lower()
    tokens = _LATIN_RE.findall(lowered)
    for run in _CJK_RUN_RE.findall(lowered):
        if len(run) == 1:
            tokens.append(run)
        else:
            tokens.extend(run[index : index + 2] for index in range(len(run) - 1))
    return tokens


class RetrievalService:
    @staticmethod
    def retrieve(conversation_id, query, exclude_message_ids=None, token_budget=1200, top_k=6, candidate_limit=60):
        if not query or token_budget <= 0:
            return []
        candidates = RetrievalService._candidates(conversation_id, set(exclude_message_ids or []), candidate_limit)
        if not candidates:
            return []

        query_tokens = set(_tokens(query))
        lexical = [(RetrievalService._lexical_score(query_tokens, cand["text"]), cand) for cand in candidates]
        lexical = [item for item in lexical if item[0] > 0]
        if not lexical:
            return []
        lexical.sort(key=lambda item: item[0], reverse=True)

        ranked = RetrievalService._maybe_rerank_with_embeddings(query, lexical)

        selected = []
        used = 0
        per_item_cap = max(120, token_budget // max(1, top_k))
        for score, cand in ranked[:top_k]:
            snippet = fit_text(cand["text"], per_item_cap)
            tokens = estimate_tokens(snippet)
            if selected and used + tokens > token_budget:
                break
            selected.append({"label": cand["label"], "text": snippet, "score": round(float(score), 4)})
            used += tokens
            if used >= token_budget:
                break
        return selected

    @staticmethod
    def render(snippets) -> str:
        if not snippets:
            return ""
        lines = [
            "按当前问题召回的相关历史片段（长期记忆检索，可能来自较早对话或上传文件）：",
        ]
        for snippet in snippets:
            lines.append(f"- [{snippet['label']}] {snippet['text']}")
        return "\n".join(lines)

    @staticmethod
    def _candidates(conversation_id, exclude_ids, candidate_limit):
        candidates = []
        messages = (
            Message.query.filter(
                Message.conversation_id == conversation_id,
                Message.status == "completed",
                Message.message_type.in_(["user", "assistant", "model_comment"]),
            )
            .order_by(Message.created_at.desc())
            .limit(max(candidate_limit, 20))
            .all()
        )
        for message in messages:
            if message.id in exclude_ids:
                continue
            content = (message.content or "").strip()
            if not content:
                continue
            speaker = message.model.display_name if message.model else ("用户" if message.role == "user" else message.role)
            candidates.append(
                {
                    "owner_type": "message",
                    "owner_id": message.id,
                    "conversation_id": conversation_id,
                    "label": f"{message.id}·{speaker}",
                    "text": content,
                }
            )

        chunks = (
            FileChunk.query.filter(FileChunk.conversation_id == conversation_id)
            .order_by(FileChunk.chunk_index.asc())
            .limit(candidate_limit)
            .all()
        )
        for chunk in chunks:
            content = (chunk.content or "").strip()
            if not content:
                continue
            label = chunk.source_label or f"file:{chunk.file_id}#{chunk.chunk_index}"
            candidates.append(
                {
                    "owner_type": "file_chunk",
                    "owner_id": chunk.id,
                    "conversation_id": conversation_id,
                    "label": label,
                    "text": content,
                }
            )
        return candidates

    @staticmethod
    def _lexical_score(query_tokens, text):
        candidate_tokens = _tokens(text)
        if not candidate_tokens or not query_tokens:
            return 0.0
        candidate_set = set(candidate_tokens)
        overlap = len(query_tokens & candidate_set)
        if not overlap:
            return 0.0
        # Reward overlap, normalize by candidate length so long chunks don't dominate.
        return overlap / math.sqrt(len(candidate_set))

    @staticmethod
    def _maybe_rerank_with_embeddings(query, lexical_ranked):
        try:
            if not EmbeddingService.available():
                return lexical_ranked
        except Exception:
            return lexical_ranked
        try:
            # Prefilter to the lexical top, then cosine-rerank using PERSISTED
            # candidate vectors (each candidate embedded once, ever).
            prefilter = lexical_ranked[: current_app.config.get("RETRIEVAL_CANDIDATE_LIMIT", 60)]
            stored = EmbeddingStore.ensure([cand for _score, cand in prefilter])
            query_vectors = EmbeddingService.embed([query])
            if not stored or not query_vectors:
                return lexical_ranked
            query_vec = query_vectors[0]
            max_lex = max((score for score, _cand in prefilter), default=1.0) or 1.0
            reranked = []
            for lex_score, cand in prefilter:
                vector = stored.get((cand["owner_type"], cand["owner_id"]))
                if not vector:
                    reranked.append((0.35 * (lex_score / max_lex), cand))
                    continue
                cosine = RetrievalService._cosine(query_vec, vector)
                combined = 0.65 * cosine + 0.35 * (lex_score / max_lex)
                reranked.append((combined, cand))
            reranked.sort(key=lambda item: item[0], reverse=True)
            return reranked
        except Exception:
            return lexical_ranked

    @staticmethod
    def _cosine(a, b):
        if not a or not b or len(a) != len(b):
            return 0.0
        dot = sum(x * y for x, y in zip(a, b))
        norm_a = math.sqrt(sum(x * x for x in a))
        norm_b = math.sqrt(sum(y * y for y in b))
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return dot / (norm_a * norm_b)
