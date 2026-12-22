"""
Временная заглушка поиска по статьям для локального запуска и тестов.
После интеграции с RAG этот файл заменяется реализацией на FAISS / ChromaDB.

Формат возвращаемых данных для search(query, top_k):
[
    {
        "content": "текст фрагмента",
        "title": "название статьи",
        "path": "docs/category/article.md",
        "score": 0.85,  # опционально, от 0.0 до 1.0
    }
]
"""

import re
from typing import Any

RAG_MODE = "mock"

DEMO_DOCS = [
    {
        "title": "Введение в VitePress",
        "path": "docs/site/vitepress-intro.md",
        "content": (
            "VitePress - это генератор статических сайтов (SSG) на базе Vite и Vue 3, "
            "который используется для документации и баз знаний. "
            "Статьи хранятся в формате Markdown (.md) и собираются в HTML-страницы. "
            "Меню и боковая панель настраиваются в файле .vitepress/config.mts."
        ),
    },
    {
        "title": "Как работает RAG",
        "path": "docs/ai/rag-architecture.md",
        "content": (
            "RAG (Retrieval-Augmented Generation) позволяет языковой модели отвечать по своей базе знаний "
            "без дообучения. Статьи разбиваются на небольшие фрагменты (чанки), для каждого считаются "
            "векторные эмбеддинги и сохраняются в хранилище вроде FAISS или ChromaDB. "
            "При вопросе пользователя находятся самые близкие фрагменты и передаются в LLM как контекст."
        ),
    },
    {
        "title": "Подключение LLM к ассистенту",
        "path": "docs/ai/llm-integration.md",
        "content": (
            "Для генерации ответов можно использовать облачные API с бесплатным тарифом "
            "(Groq, Google Gemini, Hugging Face) или локальные модели через Ollama. "
            "Чтобы модель не выдумывала факты, ставят низкую температуру (0.1-0.3) "
            "и строгий системный промпт с требованием отвечать только по контексту и указывать источники."
        ),
    },
    {
        "title": "Публикация через GitHub Pages",
        "path": "docs/devops/github-pages-deploy.md",
        "content": (
            "Автоматическая публикация сайта на VitePress настраивается через GitHub Actions "
            "в файле .github/workflows/deploy.yml. После push в ветку main запускается сборка "
            "(npm run docs:build) и результат выкладывается на GitHub Pages. "
            "Python-backend при этом размещается на отдельном хостинге."
        ),
    },
]

_WORD_RE = re.compile(r"[а-яёa-z0-9]+", re.IGNORECASE)
_STOP_WORDS = {
    "что", "как", "где", "когда", "почему", "зачем", "какой", "какая", "какие",
    "это", "для", "или", "при", "про", "надо", "нужно", "можно", "такое", "есть",
    "the", "and", "for", "with", "what", "how", "why", "are", "was", "from",
}


def _tokenize(text: str) -> set[str]:
    result = set()
    for word in _WORD_RE.findall(text.lower()):
        if len(word) < 2 or word in _STOP_WORDS:
            continue
        result.add(word[:5] if len(word) > 5 else word)
    return result


def search(query: str, top_k: int = 4) -> list[dict[str, Any]]:
    query_tokens = _tokenize(query)
    if not query_tokens:
        return []

    found = []
    for doc in DEMO_DOCS:
        title_tokens = _tokenize(doc["title"])
        content_tokens = _tokenize(doc["content"])

        title_hits = len(query_tokens & title_tokens)
        matches = len(query_tokens & (title_tokens | content_tokens))
        if matches == 0:
            continue

        coverage = matches / len(query_tokens)
        bonus = 0.15 * min(title_hits, 2)
        score = min(1.0, round(coverage * 0.85 + bonus, 3))

        found.append({
            "content": doc["content"],
            "title": doc["title"],
            "path": doc["path"],
            "score": score,
        })

    found.sort(key=lambda item: item["score"], reverse=True)
    return found[:top_k]
