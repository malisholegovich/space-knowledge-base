import logging
from typing import Any, Callable

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse

from backend.assistant.generator import AnswerGenerator
from backend.assistant.llm_client import LLMClientError
from backend.config import Settings, get_settings
from backend.rag import search as rag_search
from backend.schemas import AskRequest, AskResponse, HealthResponse, RetrievedChunk

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


def _parse_chunks(raw_results: list[Any]) -> list[RetrievedChunk]:
    """Приводит результаты поиска RAG к списку RetrievedChunk."""
    chunks: list[RetrievedChunk] = []
    for item in raw_results:
        if isinstance(item, RetrievedChunk):
            chunks.append(item)
            continue

        if isinstance(item, dict):
            content = item.get("content") or item.get("text")
            if not content:
                continue
            path = item.get("path") or item.get("source") or "docs/index.md"
            title = item.get("title") or str(path).replace("\\", "/").rsplit("/", 1)[-1].removesuffix(".md")
            score = item.get("score")
            if score is not None:
                score = max(0.0, min(1.0, float(score)))
            chunks.append(
                RetrievedChunk(
                    content=str(content),
                    title=str(title),
                    path=str(path),
                    score=score,
                )
            )
            continue

        raise ValueError(f"Неожиданный формат фрагмента от RAG: {type(item).__name__}")
    return chunks


def create_app(
    settings: Settings | None = None,
    generator: AnswerGenerator | None = None,
    search_fn: Callable[[str, int], list[Any]] | None = None,
) -> FastAPI:
    cfg = settings or get_settings()
    gen = generator or AnswerGenerator(cfg)
    custom_search = search_fn is not None
    do_search = search_fn or (lambda q, k: rag_search.search(q, k, settings=cfg))

    app = FastAPI(title="Knowledge Base AI Assistant API", version="1.0.0")

    origins = cfg.parsed_cors_origins()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=(origins != ["*"]),
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/")
    async def root() -> dict[str, str]:
        return {
            "service": "kb-ai-assistant",
            "docs": "/docs",
            "demo": "/demo",
            "health": "/health",
        }

    @app.get("/health", response_model=HealthResponse)
    async def health() -> HealthResponse:
        active_rag = "custom" if custom_search else rag_search.get_active_rag_mode(cfg)
        return HealthResponse(
            status="ok",
            provider=cfg.llm_provider,
            model=cfg.active_model_name(),
            site_base_url=cfg.site_base_url,
            rag_mode=active_rag,
        )

    @app.post("/api/ask", response_model=AskResponse)
    async def ask(request: AskRequest) -> AskResponse:
        try:
            raw_chunks = do_search(request.question, request.top_k)
            chunks = _parse_chunks(raw_chunks)
        except Exception as exc:
            logger.exception("Ошибка поиска в RAG")
            raise HTTPException(status_code=500, detail=f"Ошибка RAG-поиска: {exc}") from exc

        try:
            return await gen.generate_answer(request.question, chunks)
        except LLMClientError as exc:
            logger.error("Ошибка LLM: %s", exc)
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.get("/demo", response_class=HTMLResponse)
    async def demo_page() -> HTMLResponse:
        return HTMLResponse(content=DEMO_HTML)

    return app


DEMO_HTML = """<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Тест AI-ассистента</title>
  <style>
    body { font-family: system-ui, sans-serif; max-width: 720px; margin: 40px auto; padding: 0 16px; color: #222; }
    h1 { font-size: 1.4rem; margin-bottom: 4px; }
    .note { color: #666; font-size: 0.9rem; margin-bottom: 20px; }
    form { display: flex; gap: 8px; }
    input { flex: 1; padding: 10px 12px; font-size: 1rem; border: 1px solid #ccc; border-radius: 6px; }
    button { padding: 10px 18px; font-size: 1rem; border: none; border-radius: 6px; background: #2563eb; color: #fff; cursor: pointer; }
    button:disabled { opacity: 0.6; }
    #out { margin-top: 20px; padding: 14px; border: 1px solid #ddd; border-radius: 6px; background: #fafafa; display: none; }
    #answer { white-space: pre-wrap; line-height: 1.5; }
    #sources { margin-top: 12px; padding-top: 10px; border-top: 1px solid #e5e5e5; font-size: 0.92rem; }
    #sources ul { margin: 6px 0 0; padding-left: 18px; }
    #meta { margin-top: 10px; font-size: 0.8rem; color: #666; }
    .err { color: #b91c1c; }
  </style>
</head>
<body>
  <h1>Проверка AI-ассистента</h1>
  <div class="note">Локальная тестовая страница. Документация API: <a href="/docs">/docs</a></div>
  <form id="f">
    <input id="q" type="text" placeholder="Введите вопрос по базе знаний..." required />
    <button id="btn" type="submit">Спросить</button>
  </form>
  <div id="out">
    <div id="answer"></div>
    <div id="sources" style="display:none">
      <strong>Источники:</strong>
      <ul id="srcList"></ul>
    </div>
    <div id="meta"></div>
  </div>
  <script>
    const form = document.getElementById('f');
    const qInput = document.getElementById('q');
    const btn = document.getElementById('btn');
    const out = document.getElementById('out');
    const answerEl = document.getElementById('answer');
    const sourcesBox = document.getElementById('sources');
    const srcList = document.getElementById('srcList');
    const metaEl = document.getElementById('meta');

    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      const question = qInput.value.trim();
      if (!question) return;

      btn.disabled = true;
      out.style.display = 'block';
      answerEl.className = '';
      answerEl.textContent = 'Загрузка...';
      sourcesBox.style.display = 'none';
      metaEl.textContent = '';

      try {
        const res = await fetch('/api/ask', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ question, top_k: 4 })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || 'Ошибка ' + res.status);

        answerEl.textContent = data.answer;
        srcList.innerHTML = '';
        if (data.sources && data.sources.length) {
          data.sources.forEach(s => {
            const li = document.createElement('li');
            const a = document.createElement('a');
            a.href = s.url;
            a.target = '_blank';
            a.textContent = s.title;
            li.appendChild(a);
            srcList.appendChild(li);
          });
          sourcesBox.style.display = 'block';
        }
        metaEl.textContent = `${data.provider} / ${data.model} | в базе: ${data.found_in_kb ? 'да' : 'нет'}`;
      } catch (err) {
        answerEl.className = 'err';
        answerEl.textContent = 'Ошибка: ' + err.message;
      } finally {
        btn.disabled = false;
      }
    });
  </script>
</body>
</html>
"""

app = create_app()
