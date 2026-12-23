"""
Клиент для внешнего Java RAG-сервиса (backend/rag-java).
"""

import os
from typing import Any

import httpx

RAG_MODE = "rag-java"

# rag-java возвращает RRF-скор (k=60 по двум спискам, максимум ~2/61 ≈ 0.0328).
# Масштабируем его в [0.0, 1.0], чтобы проходил фильтр min_relevance_score (0.25).
_RRF_MAX_SCORE = 2.0 / 61.0


def _normalize_path(item: dict[str, Any]) -> str:
    source_path = str(item.get("sourcePath") or "").strip().replace("\\", "/").lstrip("/")
    if not source_path:
        source_url = str(item.get("sourceUrl") or "index").strip().strip("/")
        source_path = f"{source_url}.md" if not source_url.endswith(".md") else source_url
    if not source_path.startswith("docs/"):
        source_path = f"docs/{source_path}"
    return source_path


def _normalize_score(raw_score: Any) -> float | None:
    if raw_score is None:
        return None
    val = float(raw_score)
    if val <= 0.05:
        val = val / _RRF_MAX_SCORE
    return max(0.0, min(1.0, round(val, 3)))


def search(query: str, top_k: int = 4) -> list[dict[str, Any]]:
    query = query.strip()
    if not query:
        return []

    rag_url = os.getenv("RAG_SERVICE_URL", "http://127.0.0.1:8081").rstrip("/")
    timeout = float(os.getenv("RAG_TIMEOUT", "15.0"))

    # trust_env=False нужен, чтобы локальный запрос не ушёл через системный прокси/VPN
    with httpx.Client(timeout=timeout, trust_env=False) as client:
        response = client.post(
            f"{rag_url}/api/rag/search",
            json={"question": query, "limit": top_k},
        )
        response.raise_for_status()
        payload = response.json()

    chunks: list[dict[str, Any]] = []
    for item in payload.get("results", []):
        content = item.get("content")
        if not content:
            continue
        chunks.append(
            {
                "content": str(content),
                "title": str(item.get("articleTitle") or ""),
                "path": _normalize_path(item),
                "score": _normalize_score(item.get("score")),
            }
        )

    return chunks