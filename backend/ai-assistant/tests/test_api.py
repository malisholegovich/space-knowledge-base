import pytest
from fastapi.testclient import TestClient

from backend.assistant.generator import (
    NO_INFO_ANSWER_RU,
    NO_INFO_SENTINEL,
    AnswerGenerator,
    build_vitepress_url,
)
from backend.assistant.llm_client import FallbackLLMClient, LLMClientError
from backend.config import Settings
from backend.main import create_app
from backend.rag.search import _normalize_path, _normalize_score, search as rag_search


class DummyLLM:
    def __init__(self, reply: str = "", error: Exception | None = None) -> None:
        self.reply = reply
        self.error = error
        self.last_system_prompt: str | None = None
        self.last_user_prompt: str | None = None

    async def generate(self, system_prompt: str, user_prompt: str) -> str:
        self.last_system_prompt = system_prompt
        self.last_user_prompt = user_prompt
        if self.error:
            raise self.error
        return self.reply


def make_settings(**kwargs) -> Settings:
    params = dict(
        llm_provider="mock",
        site_base_url="https://team.github.io/kb",
        min_relevance_score=0.25,
        cors_origins="*",
    )
    params.update(kwargs)
    return Settings(**params)


@pytest.mark.parametrize(
    ("raw_path", "base_url", "expected"),
    [
        ("docs/cat-1/article-1.md", "https://team.github.io/kb", "https://team.github.io/kb/cat-1/article-1"),
        ("docs\\ai\\rag.md", "https://team.github.io/kb/", "https://team.github.io/kb/ai/rag"),
        ("cat-1/index.md", "https://team.github.io/kb", "https://team.github.io/kb/cat-1/"),
        ("docs/index.md", "https://team.github.io/kb", "https://team.github.io/kb/"),
        ("/site/intro", "http://localhost:5173", "http://localhost:5173/site/intro"),
    ],
)
def test_build_vitepress_url(raw_path: str, base_url: str, expected: str) -> None:
    assert build_vitepress_url(raw_path, base_url) == expected


def test_health_and_demo() -> None:
    settings = make_settings()
    app = create_app(settings=settings, generator=AnswerGenerator(settings, DummyLLM("ok")))
    client = TestClient(app)

    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"

    demo = client.get("/demo")
    assert demo.status_code == 200
    assert "Проверка AI-ассистента" in demo.text


def test_ask_returns_answer_and_unique_sources() -> None:
    settings = make_settings()
    llm = DummyLLM(reply="VitePress - генератор статических сайтов на Vite и Vue 3.")
    chunks = [
        {
            "content": "VitePress построен на Vite и Vue 3.",
            "title": "Введение в VitePress",
            "path": "docs/site/vitepress-intro.md",
            "score": 0.9,
        },
        {
            "content": "Конфигурация лежит в .vitepress/config.mts.",
            "title": "Введение в VitePress",
            "path": "docs/site/vitepress-intro.md",
            "score": 0.7,
        },
        {
            "content": "Слабое совпадение ниже порога.",
            "title": "Другая статья",
            "path": "docs/other/low.md",
            "score": 0.1,
        },
    ]

    app = create_app(
        settings=settings,
        generator=AnswerGenerator(settings, llm),
        search_fn=lambda q, k: chunks[:k],
    )
    client = TestClient(app)

    res = client.post("/api/ask", json={"question": "Что такое VitePress?", "top_k": 4})
    assert res.status_code == 200
    data = res.json()

    assert data["found_in_kb"] is True
    assert "VitePress" in data["answer"]
    assert len(data["sources"]) == 1
    assert data["sources"][0]["url"] == "https://team.github.io/kb/site/vitepress-intro"
    assert data["sources"][0]["score"] == 0.9
    assert llm.last_user_prompt and "Слабое совпадение" not in llm.last_user_prompt


def test_ask_when_nothing_found_skips_llm() -> None:
    settings = make_settings(min_relevance_score=0.3)
    llm = DummyLLM(error=AssertionError("LLM не должна вызываться при пустом контексте"))
    app = create_app(
        settings=settings,
        generator=AnswerGenerator(settings, llm),
        search_fn=lambda q, k: [],
    )
    client = TestClient(app)

    res = client.post("/api/ask", json={"question": "Рецепт борща?"})
    assert res.status_code == 200
    data = res.json()
    assert data["found_in_kb"] is False
    assert data["sources"] == []
    assert data["answer"] == NO_INFO_ANSWER_RU


def test_ask_when_llm_says_no_info() -> None:
    settings = make_settings()
    llm = DummyLLM(reply=NO_INFO_SENTINEL)
    chunks = [
        {
            "content": "Статья про GitHub Pages.",
            "title": "Деплой",
            "path": "docs/devops/deploy.md",
            "score": 0.6,
        }
    ]
    app = create_app(
        settings=settings,
        generator=AnswerGenerator(settings, llm),
        search_fn=lambda q, k: chunks,
    )
    client = TestClient(app)

    res = client.post("/api/ask", json={"question": "Кто выиграл чемпионат мира?"})
    assert res.status_code == 200
    data = res.json()
    assert data["found_in_kb"] is False
    assert data["sources"] == []
    assert data["answer"] == NO_INFO_ANSWER_RU


def test_empty_question_validation_and_llm_error() -> None:
    settings = make_settings()
    llm = DummyLLM(error=LLMClientError("Invalid API key"))
    chunks = [{"content": "Текст.", "title": "Статья", "path": "docs/a.md", "score": 0.9}]
    app = create_app(
        settings=settings,
        generator=AnswerGenerator(settings, llm),
        search_fn=lambda q, k: chunks,
    )
    client = TestClient(app)

    assert client.post("/api/ask", json={"question": "   "}).status_code == 422

    res = client.post("/api/ask", json={"question": "Вопрос?"})
    assert res.status_code == 502
    assert "Invalid API key" in res.json()["detail"]


def test_fallback_model_on_network_error() -> None:
    settings = make_settings(llm_provider="gemini")
    primary = DummyLLM(error=LLMClientError("timeout", retryable=True))
    fallback = DummyLLM(reply="Ответ от запасной модели.")
    client_llm = FallbackLLMClient(primary, fallback, "gemini-3.8-flash", "gemini-3.5-flash-lite")
    chunks = [{"content": "Текст.", "title": "Статья", "path": "docs/a.md", "score": 0.9}]

    app = create_app(
        settings=settings,
        generator=AnswerGenerator(settings, client_llm),
        search_fn=lambda q, k: chunks,
    )
    client = TestClient(app)

    res = client.post("/api/ask", json={"question": "Тест"})
    assert res.status_code == 200
    body = res.json()
    assert body["found_in_kb"] is True
    assert body["model"] == "gemini-3.5-flash-lite"


def test_local_rag_search_on_space_docs() -> None:
    settings = make_settings(rag_mode="local")
    if not settings.resolved_docs_dir().is_dir():
        pytest.skip("Папка site/docs не найдена")

    results = rag_search("Из чего состоит атмосфера Марса?", top_k=3, settings=settings)
    assert len(results) > 0
    assert any("mars.md" in item["path"] for item in results)
    assert all(item["path"] not in {"docs/index.md", "docs/assistant.md"} for item in results)

    offtopic = rag_search("Рецепт борща со сметаной", top_k=3, settings=settings)
    assert all((item["score"] or 0.0) < settings.min_relevance_score for item in offtopic)


def test_rag_java_normalization_helpers() -> None:
    assert _normalize_path({"sourcePath": "solar-system/mars.md"}) == "docs/solar-system/mars.md"
    assert _normalize_path({"sourcePath": "site/docs/solar-system/mars.md"}) == "docs/solar-system/mars.md"
    assert _normalize_score(0.0328) == 1.0
    assert _normalize_score(0.0164) == 0.5
