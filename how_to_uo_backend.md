# Инструкция по развёртыванию бэкенда (`space-knowledge-base`)

## Архитектура и порты

Бэкенд состоит из четырёх сервисов, которые запускаются последовательно (каждый следующий зависит от предыдущего):

| Порядок | Сервис | Папка | Порт | Назначение |
| :--- | :--- | :--- | :--- | :--- |
| 1 | **Ollama** (`bge-m3`) | системный сервис | `11434` | Генерация векторных эмбеддингов |
| 2 | **PostgreSQL + pgvector** (`astronomy-rag-db`) | `backend/rag-java` | `5432` | Хранение чанков статей и векторный поиск |
| 3 | **Java RAG** (Spring Boot) | `backend/rag-java` | `8081` | Индексация `site/docs` и гибридный поиск |
| 4 | **Python FastAPI** (`ai-assistant`) | `backend/ai-assistant` | `8000` | Приём вопросов с сайта, запрос к RAG, генерация ответа через LLM |

Снаружи (для сайта на GitHub Pages) публикуется **только порт `8000`** по HTTPS. Остальные порты остаются локальными.

---

## Предварительные требования

Перед началом установите:

- **Git**
- **Docker** и **Docker Compose** (на Windows/macOS — Docker Desktop)
- **Ollama** — <https://ollama.com/download>
- **Java 21 (JDK)** — строго 21-я версия (например, Eclipse Temurin 21); Spring Boot 3.3 не поддерживает более старые версии и может падать на Java 25+
- **Apache Maven 3.9+** (`mvn -v` должен отображать Java 21)
- **Python 3.11+** (с `pip` и `venv`)

Проверка окружения:

```bash
docker --version
java -version     # должна быть 21.x
mvn -v            # Apache Maven 3.9.x и Java version: 21.x
python --version  # 3.11+ (на Linux/macOS — python3)
```

---

## Пошаговый запуск

### 1. Клонирование репозитория

```bash
git clone <URL_РЕПОЗИТОРИЯ>
cd space-knowledge-base
```

Убедитесь, что папка `site/docs` присутствует — Java-сервис читает статьи по относительному пути `../../site/docs`.

---

### 2. Запуск Ollama и загрузка модели эмбеддингов

1. Запустите сервер Ollama:
    - **Windows / macOS:** через приложение Ollama (иконка в трее).
    - **Linux:**
      ```bash
      sudo systemctl enable --now ollama
      # или вручную:
      ollama serve
      ```
2. Проверьте доступность:
   ```bash
   curl http://localhost:11434
   # Ожидаемый ответ: Ollama is running
   ```
3. Скачайте модель `bge-m3`:
   ```bash
   ollama pull bge-m3
   ```
   После загрузки интернет для работы модели эмбеддингов не требуется.

---

### 3. Запуск PostgreSQL (`pgvector`) в Docker

```bash
cd backend/rag-java
docker compose up -d
```

Проверьте, что контейнер перешёл в статус `Up (healthy)`:

```bash
docker compose ps
```

> **Важно про порт `5432`:** если на машине уже работает локальный PostgreSQL (на Windows — служба `postgresql-x64-...`, на Linux — `postgresql.service`), он перехватит порт `5432`, и Java упадёт с ошибкой авторизации.
>
> Решения:
> - Остановить локальную службу PostgreSQL; **или**
> - Изменить проброс порта в `backend/rag-java/docker-compose.yml` на `"5433:5432"` и запускать Java с переменной `DB_URL=jdbc:postgresql://localhost:5433/astronomy_rag`.

---

### 4. Запуск Java RAG-сервиса и индексация базы знаний

В папке `backend/rag-java` запустите Spring Boot:

```bash
mvn spring-boot:run
```

> Если в системе установлено несколько версий JDK, перед запуском укажите Java 21:
> ```bash
> export JAVA_HOME="/путь/к/jdk-21"
> export PATH="$JAVA_HOME/bin:$PATH"
> ```

Дождитесь в логах сообщения `Started ...Application` на порту `8081`. Не закрывая это окно, откройте **новый терминал** и запустите первичную индексацию:

```bash
curl -X POST http://localhost:8081/api/rag/reindex
```

Пример успешного ответа:

```json
{"articlesProcessed":24,"chunksCreated":585,"totalChunksInDatabase":585}
```

Проверьте статус и поиск:

```bash
curl http://localhost:8081/api/rag/status
# {"indexedChunks":585,"status":"UP"}

curl -X POST http://localhost:8081/api/rag/search \
  -H "Content-Type: application/json; charset=utf-8" \
  -d '{"question": "Mars", "limit": 3}'
```

> Повторно запускать `/api/rag/reindex` после перезагрузки не нужно — векторы хранятся в Docker-томе `rag_postgres_data`. Запускайте переиндексацию только после добавления или изменения статей в `site/docs`.

---

### 5. Настройка и запуск Python FastAPI (`ai-assistant`)

Откройте **новый терминал** и перейдите в папку `backend/ai-assistant`:

```bash
cd backend/ai-assistant
```

#### 5.1. Виртуальное окружение и зависимости

**Linux / macOS:**
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
```

**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt
```

**Windows (Git Bash):**
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
```

Убедитесь, что в окружении установлен пакет `httpx` (используется в `backend/rag/search.py` для обращения к `rag-java`). Если его нет в `requirements.txt`, установите отдельно:

```bash
pip install httpx
```

#### 5.2. Конфигурация `.env`

Создайте файл `backend/ai-assistant/.env` (на основе `.env.example`, если он есть) и заполните переменные:

```env
# Провайдер LLM и API-ключ (пример для Groq)
LLM_PROVIDER=groq
GROQ_API_KEY=<ВАШ_API_КЛЮЧ>
GROQ_MODEL=qwen/qwen3.8-27b

# Базовый URL сайта (для формирования ссылок на статьи в источниках)
SITE_BASE_URL=https://malisholegovich.github.io/space-knowledge-base

# Разрешённые источники для CORS (домен GitHub Pages без пути и локальный VitePress)
CORS_ORIGINS=https://malisholegovich.github.io,http://localhost:5173

# Режим RAG: auto (использует rag-java, а если он не запущен — локальный поиск по site/docs), rag-java или local
RAG_MODE=auto
RAG_SERVICE_URL=http://127.0.0.1:8081
RAG_DOCS_PATH=../../site/docs
```

> Точные имена переменных LLM при необходимости сверьте с `backend/ai-assistant/backend/config.py`.

#### 5.3. Запуск сервера FastAPI

```bash
uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

*(Если в проекте используется фабрика приложения, запускайте с флагом `--factory`: `uvicorn backend.main:create_app --factory --host 0.0.0.0 --port 8000`.)*

---

### 6. Сквозная локальная проверка

1. Проверьте статус и активный режим RAG:
   ```bash
   curl http://127.0.0.1:8000/health
   ```
   В ответе будет `"rag_mode": "rag-java"` (если запущен и проиндексирован Java RAG) или `"local-docs"` (встроенный поиск по `site/docs`).

2. Отправьте тестовый вопрос на русском (через Python, чтобы избежать искажения кодировки кириллицы в консоли Windows):
   ```bash
   python -c "import httpx; r = httpx.post('http://127.0.0.1:8000/api/ask', json={'question': 'Как выглядит Марс с Земли?'}, timeout=60, trust_env=False); print(r.status_code); print(r.json())"
   ```
   Ожидаемый результат: статус `200`, `"found_in_kb": True`, ответ по материалам статьи и валидные ссылки в массиве `sources`.

---

## Публикация по HTTPS и подключение к GitHub Pages

GitHub Pages работает по HTTPS, поэтому браузер блокирует запросы на незащищённый `http://IP:8000`. Для работы сайта бэкенд на порту `8000` нужно опубликовать по **HTTPS**.

### Вариант А. Запуск на ПК без белого IP (Tailscale Funnel)

1. Установите [Tailscale](https://tailscale.com/download) и войдите в аккаунт.
2. В панели управления Tailscale включите **MagicDNS**, **HTTPS Certificates** и разрешите **Funnel** в настройках ACL.
3. Опубликуйте локальный порт `8000`:
   ```bash
   tailscale funnel 8000
   ```
4. Скопируйте выданный HTTPS-адрес вида `https://<машина>.<tailnet>.ts.net`.

### Вариант Б. Запуск на VPS с доменом (Caddy)

Установите **Caddy** (автоматически получает и продлевает SSL-сертификат Let's Encrypt) и создайте `Caddyfile`:

```caddy
api.your-domain.ru {
    reverse_proxy 127.0.0.1:8000
}
```

### Привязка адреса к GitHub Pages

1. Откройте репозиторий на GitHub → **Settings → Secrets and variables → Actions → Variables → Repository variables**.
2. Создайте или обновите переменную:
    - **Name:** `VITE_ASSISTANT_API_URL`
    - **Value:** `https://<ВАШ_HTTPS_ДОМЕН>/api/ask`
3. Пересоберите сайт: **Actions → Deploy VitePress site to Pages → Run workflow**.
4. Откройте страницу ассистента на сайте в режиме инкогнито и проверьте ответы по статьям из базы знаний.

---

## Порядок перезапуска после перезагрузки машины

1. Убедитесь, что запущен Docker и контейнер БД активен (`cd backend/rag-java && docker compose up -d`).
2. Проверьте, что запущена **Ollama** (`curl http://localhost:11434`).
3. Запустите **Java RAG** (`cd backend/rag-java && mvn spring-boot:run`).
4. Запустите **FastAPI** (`cd backend/ai-assistant` → активация `.venv` → `uvicorn ... --port 8000`).
5. Убедитесь, что активен **Tailscale Funnel** (`tailscale funnel status`) или **Caddy/Nginx**.

> На Linux-сервере `rag-java` (собранный через `mvn package` и запускаемый через `java -jar target/*.jar`) и `uvicorn` рекомендуется оформить как `systemd`-сервисы для автозапуска.

---

## Частые проблемы и решения

| Проблема | Причина | Решение |
| :--- | :--- | :--- |
| `ollama pull bge-m3` падает с `resolves to non-public 198.18.x.x` | Работает VPN в режиме TUN + Fake-IP | Отключите VPN или Fake-IP на время скачивания модели |
| `rag-java` падает с `PSQLException` (ошибка пароля / кракозябры) | Порт `5432` занят локальным PostgreSQL на хосте | Остановите локальную службу Postgres или переведите контейнер на порт `5433` |
| `rag-java` не собирается или падает на старте | Используется не Java 21 | Проверьте `mvn -v`, задайте `JAVA_HOME` на JDK 21 |
| `400 Bad Request` при ручном `curl` с русским текстом в Windows | Консоль Windows передаёт кириллицу не в UTF-8 | Тестируйте через Python (`httpx`) или передавайте JSON из UTF-8 файла через `--data-binary @body.json` |
| Ассистент отвечает, что информации нет в базе | База данных не проиндексирована | Выполните `curl -X POST http://localhost:8081/api/rag/reindex` и проверьте `GET /api/rag/status` |
| На сайте ошибка `CORS` или `Failed to fetch` | Неверный `CORS_ORIGINS` или `VITE_ASSISTANT_API_URL` | В `CORS_ORIGINS` укажите домен без пути (`https://malisholegovich.github.io`), в `VITE_ASSISTANT_API_URL` — полный `https://.../api/ask`, затем пересоберите GitHub Pages |