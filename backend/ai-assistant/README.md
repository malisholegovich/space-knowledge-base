# Backend AI-ассистента для базы знаний

Backend на FastAPI для генерации ответов по базе знаний с привязкой к контексту и ссылками на статьи VitePress.

Что реализовано:
- `backend/assistant/llm_client.py` - подключение LLM через Groq, Gemini, Ollama, Hugging Face и тестовый режим `mock` (переключается через `.env`).
- `backend/assistant/generator.py` - системный промпт со строгим ответом по контексту, фильтрация слабых совпадений по `MIN_RELEVANCE_SCORE`, сборка ссылок на статьи VitePress.
- `backend/main.py` - FastAPI API (`POST /api/ask`, `GET /health`, встроенный Swagger `/docs` и простая тестовая страница `/demo`).
- `backend/rag/search.py` - временная заглушка поиска по тестовым статьям, чтобы backend можно было запускать до подключения реального RAG.

Инструкция для команды по подключению к сайту, RAG и деплою лежит в [КАК_ПОДКЛЮЧИТЬ.md](КАК_ПОДКЛЮЧИТЬ.md).

## Локальный запуск

1. Создать виртуальное окружение и поставить зависимости:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
```

2. Скопировать `.env.example` в `.env` и заполнить ключ нужного провайдера:

```powershell
Copy-Item .env.example .env
```

Доступные значения `LLM_PROVIDER`:
- `groq` - облачный API (нужен `GROQ_API_KEY`)
- `gemini` - Google Gemini API (нужен `GEMINI_API_KEY`)
- `ollama` - локальная модель (нужна запущенная Ollama и модель из `OLLAMA_MODEL`)
- `huggingface` - Hugging Face Inference (нужен `HF_API_KEY`)
- `mock` - локальная заглушка без нейросети

3. Запустить сервер:

```powershell
uvicorn backend.main:app --reload --port 8000
```

После запуска доступны:
- `http://127.0.0.1:8000/demo` - страница для быстрой проверки чата
- `http://127.0.0.1:8000/docs` - документация API (Swagger)
- `http://127.0.0.1:8000/health` - проверка статуса и активной модели

## Проверка работы

Автотесты:

```powershell
pytest -v
```

Прогон на наборе демо-вопросов (по базе и вне базы):

```powershell
python scripts\demo_check.py
```
