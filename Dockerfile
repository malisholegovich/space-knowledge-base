FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=7860 \
    LLM_PROVIDER=groq \
    GROQ_MODEL=qwen/qwen3.8-27b \
    GROQ_FALLBACK_MODEL=openai/gpt-oss-120b \
    RAG_MODE=local \
    RAG_DOCS_PATH=../../site/docs \
    SITE_BASE_URL=https://malisholegovich.github.io/space-knowledge-base \
    CORS_ORIGINS=https://malisholegovich.github.io,http://localhost:5173

COPY backend/ai-assistant/backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ai-assistant/backend ./backend/ai-assistant/backend
COPY site/docs ./site/docs

EXPOSE 7860

CMD ["sh", "-c", "uvicorn backend.main:app --app-dir backend/ai-assistant --host 0.0.0.0 --port ${PORT:-7860}"]
