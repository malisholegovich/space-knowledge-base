# Космос рядом — база знаний с AI-ассистентом

База знаний о космосе и астрономии на базе **VitePress**, **Python FastAPI** (LLM-ассистент) и **Java Spring Boot** (RAG-поиск с PostgreSQL и Ollama).

**Опубликованный сайт:** https://malisholegovich.github.io/space-knowledge-base/

---

## Структура проекта

```text
space-knowledge-base/
├── site/                         # Статический сайт на VitePress (Vue 3)
│   ├── docs/                     # Единая папка с контентом (Markdown-статьи и изображения)
│   │   └── .vitepress/           # Конфигурация сайта (config.mts) и виджет ассистента
│   ├── .env.example              # Шаблон переменных окружения фронтенда
│   ├── package.json
│   └── package-lock.json
├── backend/
│   ├── ai-assistant/             # Python-бэкенд (FastAPI, порт 8000, POST /api/ask)
│   └── rag-java/                 # RAG-модуль (Java 21 / Spring Boot, порт 8081, читает ../../site/docs)
├── .github/workflows/
│   ├── deploy.yml                # Автоматическая сборка и публикация сайта на GitHub Pages
│   └── reindex-rag.yml           # Автоматическое обновление индекса RAG при изменении статей
├── .gitignore
└── README.md
```

---

## Инструкция по работе с Git для команды

Ветка `main` защищена правилами репозитория — прямые пуши в неё запрещены. Все изменения вносятся через **отдельные ветки и Pull Request (PR)**.

### Базовые операции Git

1. **Скачать репозиторий (`clone`) — выполняется один раз:**
   ```bash
   git clone [https://github.com/malisholegovich/space-knowledge-base.git](https://github.com/malisholegovich/space-knowledge-base.git)
   cd space-knowledge-base
   ```

2. **Обновить локальный `main` перед началом задачи (`pull`):**
   ```bash
   git checkout main
   git pull origin main
   ```

3. **Создать новую ветку под свою задачу:**
   ```bash
   git checkout -b docs/mars-update
   ```
   Рекомендуемые префиксы веток: `docs/` — статьи, `site/` — вёрстка и компоненты, `backend/` — Python/Java, `ci/` — GitHub Actions.

4. **Проверить изменения, добавить файлы и зафиксировать коммит (`add`, `commit`):**
   ```bash
   git status
   git add .
   git commit -m "docs: дополнена статья о Марсе"
   ```

5. **Отправить ветку на GitHub (`push`):**
   ```bash
   git push -u origin docs/mars-update
   ```

6. **Создать Pull Request:** откройте репозиторий на GitHub, нажмите **Compare & pull request** → **Create pull request** → после проверки нажмите **Merge pull request** и удалите временную ветку.

### Разрешение конфликтов слияния

Если двое участников отредактировали одни и те же строки в одном файле и GitHub сообщает о конфликте:

```bash
git checkout имя-вашей-ветки
git pull origin main
```

1. Откройте файлы с конфликтом — спорные блоки будут выделены маркерами `<<<<<<<`, `=======`, `>>>>>>>`.
2. Оставьте актуальный вариант текста и полностью удалите строки с маркерами.
3. Сохраните файлы, закоммитьте решение и отправьте ветку повторно:
   ```bash
   git add .
   git commit -m "resolve merge conflicts"
   git push
   ```

---

## Локальный запуск компонентов

### 1. Сайт (VitePress)
Требуется Node.js 20+.
```bash
cd site
npm install
npm run docs:dev
```
* Локальный адрес: `http://localhost:5173/space-knowledge-base/`
* Страница ассистента: `http://localhost:5173/space-knowledge-base/assistant`
* Сборка статики: `npm run docs:build` (вывод в `site/docs/.vitepress/dist`)

### 2. RAG-модуль (Java + PostgreSQL + Ollama)
Требуются Java 21, Docker и [Ollama](https://ollama.com/) с моделью `bge-m3` (`ollama pull bge-m3`).
```bash
cd backend/rag-java
docker compose up -d
./mvnw spring-boot:run          # Windows: .\mvnw.cmd spring-boot:run
```
Модуль автоматически читает единую папку контента `../../site/docs` (переопределяется переменной `RAG_DOCUMENTS_PATH`). Первичная и ручная переиндексация:
```bash
curl -X POST http://localhost:8081/api/rag/reindex
```

### 3. AI-ассистент (Python FastAPI)
Требуется Python 3.11+.
```bash
cd backend/ai-assistant
python -m venv .venv
# Активация: .venv\Scripts\Activate.ps1 (Windows) или source .venv/bin/activate (Linux/macOS)
pip install -r backend/requirements.txt
cp .env.example .env            # заполните GROQ_API_KEY / GEMINI_API_KEY
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```
* Эндпоинт чата: `POST http://127.0.0.1:8000/api/ask`
* Документация API (Swagger): `http://127.0.0.1:8000/docs`
* Тестовый интерфейс: `http://127.0.0.1:8000/demo`

---

## Секретные ключи и переменные окружения

* Реальные файлы `.env` добавлены в `.gitignore` и **никогда не коммитятся в Git**. В репозитории хранятся только шаблоны `.env.example`.
* API-ключи нейросетей (`GROQ_API_KEY`, `GEMINI_API_KEY`, `HF_API_KEY`) используются **только на стороне бэкенда** — их нельзя прокидывать во фронтенд через переменные `VITE_*`.
* Для CI/CD переменные разделены в **GitHub → Settings → Secrets and variables → Actions**:
    * **Secrets:** `GROQ_API_KEY`, `GEMINI_API_KEY`, `RAG_REINDEX_URL`, `RAG_REINDEX_TOKEN`.
    * **Variables:** `VITE_ASSISTANT_API_URL` — публичный HTTPS-адрес эндпоинта `.../api/ask` для сборки сайта (локально по умолчанию используется `http://127.0.0.1:8000/api/ask`).
* При подключении бэкенда к опубликованному сайту в его боевом `.env` задаются:
  ```env
  SITE_BASE_URL=https://malisholegovich.github.io/space-knowledge-base
  CORS_ORIGINS=https://malisholegovich.github.io
  ```

---

## CI/CD, деплой и обновление индекса RAG

* **Автопубликация сайта (`.github/workflows/deploy.yml`):** при каждом обновлении ветки `main` (затрагивающем `site/**` или сам workflow) GitHub Actions устанавливает зависимости, собирает VitePress с учётом `VITE_ASSISTANT_API_URL` и публикует статику на GitHub Pages. Также доступен ручной запуск через `workflow_dispatch`.
* **Обновление индекса RAG (`.github/workflows/reindex-rag.yml`):** при изменении `.md`-файлов в `site/docs/` автоматически запускается задача переиндексации.
    * **На сервере:** при заданных секретах `RAG_REINDEX_URL` и `RAG_REINDEX_TOKEN` workflow отправляет защищённый `POST`-запрос на сервер, где выполняется `git pull` и переиндексация базы знаний. Если секрет не задан, шаг корректно пропускается без падения сборки.
    * **Локально:** после `git pull` выполняется `curl -X POST http://localhost:8081/api/rag/reindex`.
* **Хостинг бэкенда:** GitHub Pages предназначен только для статического сайта и не может запускать Python/Java-сервисы. Для работы AI-ассистента и RAG в продакшене используется отдельный хостинг (VPS от 4 ГБ RAM с Docker Compose и HTTPS-прокси Nginx/Caddy) либо HTTPS-туннель (например, Cloudflare Tunnel) для демонстрации.