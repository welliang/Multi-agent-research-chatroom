"""Optional embeddings via an OpenAI-compatible /embeddings endpoint.

Disabled unless EMBEDDING_BASE_URL / EMBEDDING_API_KEY / EMBEDDING_MODEL are
configured. When disabled, callers fall back to lexical retrieval. Vectors are
cached in-process by (model, text-hash) so repeated sends don't re-embed the
same history.
"""

import hashlib

import requests
from flask import current_app

from app.extensions import db
from app.models.db_models import Embedding


_VECTOR_CACHE: dict[str, list[float]] = {}
_VECTOR_CACHE_MAX = 4096


def content_hash(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


class EmbeddingService:
    @staticmethod
    def available() -> bool:
        config = current_app.config
        return bool(
            config.get("EMBEDDING_BASE_URL")
            and config.get("EMBEDDING_API_KEY")
            and config.get("EMBEDDING_MODEL")
        )

    @staticmethod
    def status() -> dict:
        config = current_app.config
        base_url = config.get("EMBEDDING_BASE_URL") or ""
        try:
            indexed = Embedding.query.count()
        except Exception:
            indexed = 0
        return {
            "available": EmbeddingService.available(),
            "model": config.get("EMBEDDING_MODEL") or "",
            "base_url": base_url,
            "retrieval_enabled": bool(config.get("ENABLE_RETRIEVAL_MEMORY", True)),
            "indexed_vectors": indexed,
        }

    @staticmethod
    def _endpoint(base: str) -> str:
        base = (base or "").rstrip("/")
        if base.endswith("/embeddings"):
            return base
        return f"{base}/embeddings"

    @staticmethod
    def _cache_key(model: str, text: str) -> str:
        return f"{model}:{hashlib.sha256(text.encode('utf-8')).hexdigest()}"

    @staticmethod
    def embed(texts: list[str]) -> list[list[float]] | None:
        """Return one vector per input text, or None if embeddings are unavailable."""
        if not texts or not EmbeddingService.available():
            return None
        config = current_app.config
        model = config["EMBEDDING_MODEL"]

        vectors: list[list[float] | None] = [None] * len(texts)
        pending_indices = []
        pending_texts = []
        for index, text in enumerate(texts):
            cached = _VECTOR_CACHE.get(EmbeddingService._cache_key(model, text))
            if cached is not None:
                vectors[index] = cached
            else:
                pending_indices.append(index)
                pending_texts.append(text)

        if pending_texts:
            fetched = EmbeddingService._call_api(pending_texts)
            if fetched is None or len(fetched) != len(pending_texts):
                return None
            if len(_VECTOR_CACHE) > _VECTOR_CACHE_MAX:
                _VECTOR_CACHE.clear()
            for slot, vector in zip(pending_indices, fetched):
                vectors[slot] = vector
                _VECTOR_CACHE[EmbeddingService._cache_key(model, texts[slot])] = vector

        if any(vector is None for vector in vectors):
            return None
        return vectors  # type: ignore[return-value]

    @staticmethod
    def _call_api(texts: list[str]) -> list[list[float]] | None:
        config = current_app.config
        # Cap each input (embedding models have input-token limits) and send in
        # batches so one long discussion turn can't fail the whole request.
        max_chars = int(config.get("EMBEDDING_MAX_INPUT_CHARS", 1600))
        batch_size = max(1, int(config.get("EMBEDDING_BATCH_SIZE", 16)))
        capped = [(text or "")[:max_chars] if text else " " for text in texts]
        out: list[list[float]] = []
        for start in range(0, len(capped), batch_size):
            batch = capped[start : start + batch_size]
            vectors = EmbeddingService._call_api_batch(batch)
            if vectors is None or len(vectors) != len(batch):
                return None
            out.extend(vectors)
        return out

    @staticmethod
    def _call_api_batch(texts: list[str]) -> list[list[float]] | None:
        config = current_app.config
        try:
            response = requests.post(
                EmbeddingService._endpoint(config["EMBEDDING_BASE_URL"]),
                headers={
                    "Authorization": f"Bearer {config['EMBEDDING_API_KEY']}",
                    "Content-Type": "application/json",
                },
                json={"model": config["EMBEDDING_MODEL"], "input": texts},
                timeout=20,
            )
            response.raise_for_status()
            data = response.json()
            items = sorted(data.get("data", []), key=lambda item: item.get("index", 0))
            vectors = [item.get("embedding") for item in items]
            if not vectors or any(not isinstance(vector, list) for vector in vectors):
                return None
            return vectors
        except Exception:
            return None


class EmbeddingStore:
    """Persistent vector store so each message/file-chunk is embedded once."""

    @staticmethod
    def _rows_for(candidates):
        ids_by_type: dict[str, set] = {}
        for candidate in candidates:
            ids_by_type.setdefault(candidate["owner_type"], set()).add(candidate["owner_id"])
        rows = {}
        for owner_type, owner_ids in ids_by_type.items():
            for row in Embedding.query.filter(
                Embedding.owner_type == owner_type, Embedding.owner_id.in_(list(owner_ids))
            ).all():
                rows[(row.owner_type, row.owner_id)] = row
        return rows

    @staticmethod
    def ensure(candidates) -> dict:
        """Embed+store any candidate whose vector is missing/stale; return
        {(owner_type, owner_id): vector} for the current embedding model."""
        if not candidates or not EmbeddingService.available():
            return {}
        model = current_app.config.get("EMBEDDING_MODEL") or ""
        existing = EmbeddingStore._rows_for(candidates)
        pending = []
        for candidate in candidates:
            key = (candidate["owner_type"], candidate["owner_id"])
            row = existing.get(key)
            digest = content_hash(candidate["text"])
            if row and row.model == model and row.content_hash == digest and row.vector:
                continue
            pending.append({**candidate, "_hash": digest, "_row": row})

        if pending:
            vectors = EmbeddingService.embed([item["text"] for item in pending])
            if vectors and len(vectors) == len(pending):
                for item, vector in zip(pending, vectors):
                    row = item.get("_row")
                    if row is not None:
                        row.model = model
                        row.dim = len(vector)
                        row.vector = vector
                        row.content_hash = item["_hash"]
                        row.conversation_id = item.get("conversation_id")
                    else:
                        db.session.add(
                            Embedding(
                                owner_type=item["owner_type"],
                                owner_id=item["owner_id"],
                                conversation_id=item.get("conversation_id"),
                                model=model,
                                dim=len(vector),
                                vector=vector,
                                content_hash=item["_hash"],
                            )
                        )
                db.session.commit()

        final = EmbeddingStore._rows_for(candidates)
        return {key: row.vector for key, row in final.items() if row.model == model and row.vector}
