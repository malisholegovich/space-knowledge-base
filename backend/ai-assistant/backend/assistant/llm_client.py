import logging
import os
import sys
import urllib.request

import httpx

from backend.config import Settings

logger = logging.getLogger(__name__)


class LLMClientError(RuntimeError):
    def __init__(
        self,
        message: str,
        status_code: int | None = None,
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable


def get_proxy(explicit_proxy: str = "") -> str | None:
    """Берет прокси из .env, переменных окружения или системных настроек Windows."""
    if explicit_proxy.strip():
        return explicit_proxy.strip()

    for name in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy"):
        val = os.getenv(name, "").strip()
        if val:
            return val

    if sys.platform == "win32":
        reg_proxies = urllib.request.getproxies_registry()
        return reg_proxies.get("https") or reg_proxies.get("http")

    return None


def _parse_error_message(response: httpx.Response) -> str:
    try:
        data = response.json()
        if isinstance(data, dict):
            err = data.get("error") or data.get("detail")
            if isinstance(err, dict):
                return str(err.get("message") or err)
            if err:
                return str(err)
        return str(data)
    except ValueError:
        return response.text[:300]


class OpenAICompatClient:
    """Клиент для API в формате OpenAI Chat Completions (Groq, Hugging Face)."""

    def __init__(
        self,
        provider_name: str,
        endpoint: str,
        api_key: str,
        model: str,
        temperature: float,
        max_tokens: int,
        timeout: float,
        proxy_url: str | None = None,
    ) -> None:
        self.provider_name = provider_name
        self.endpoint = endpoint
        self.api_key = api_key
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout
        self.proxy_url = proxy_url

    async def generate(self, system_prompt: str, user_prompt: str) -> str:
        if not self.api_key:
            raise LLMClientError(f"Не указан API-ключ для {self.provider_name} в .env")

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }

        try:
            async with httpx.AsyncClient(
                timeout=self.timeout,
                proxy=self.proxy_url,
                trust_env=(self.proxy_url is None),
            ) as client:
                resp = await client.post(self.endpoint, headers=headers, json=payload)
        except httpx.RequestError as exc:
            raise LLMClientError(
                f"Ошибка подключения к {self.provider_name}: {exc}",
                retryable=True,
            ) from exc

        if resp.status_code >= 400:
            raise LLMClientError(
                f"{self.provider_name} вернул {resp.status_code}: {_parse_error_message(resp)}",
                status_code=resp.status_code,
            )

        data = resp.json()
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMClientError(f"Некорректный ответ от {self.provider_name}") from exc

        return (content or "").strip()


class GeminiClient:
    def __init__(
        self,
        api_key: str,
        model: str,
        temperature: float,
        max_tokens: int,
        timeout: float,
        proxy_url: str | None = None,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout
        self.proxy_url = proxy_url

    async def generate(self, system_prompt: str, user_prompt: str) -> str:
        if not self.api_key:
            raise LLMClientError("Не указан GEMINI_API_KEY в .env")

        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": self.api_key,
        }
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": self.temperature,
                "maxOutputTokens": self.max_tokens,
            },
        }

        try:
            async with httpx.AsyncClient(
                timeout=self.timeout,
                proxy=self.proxy_url,
                trust_env=(self.proxy_url is None),
            ) as client:
                resp = await client.post(url, headers=headers, json=payload)
        except httpx.RequestError as exc:
            raise LLMClientError(
                f"Ошибка подключения к Gemini API: {exc}",
                retryable=True,
            ) from exc

        if resp.status_code >= 400:
            raise LLMClientError(
                f"Gemini API вернул {resp.status_code}: {_parse_error_message(resp)}",
                status_code=resp.status_code,
            )

        data = resp.json()
        try:
            parts = data["candidates"][0]["content"]["parts"]
            return "".join(p.get("text", "") for p in parts).strip()
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMClientError("Некорректный ответ от Gemini API") from exc


class OllamaClient:
    def __init__(
        self,
        base_url: str,
        model: str,
        temperature: float,
        max_tokens: int,
        timeout: float,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout

    async def generate(self, system_prompt: str, user_prompt: str) -> str:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False,
            "options": {
                "temperature": self.temperature,
                "num_predict": self.max_tokens,
            },
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.post(f"{self.base_url}/api/chat", json=payload)
        except httpx.RequestError as exc:
            raise LLMClientError(
                f"Не удалось подключиться к Ollama ({self.base_url}). "
                f"Проверьте, что Ollama запущена и модель {self.model} скачана."
            ) from exc

        if resp.status_code >= 400:
            raise LLMClientError(f"Ollama вернула {resp.status_code}: {_parse_error_message(resp)}")

        data = resp.json()
        try:
            return (data["message"]["content"] or "").strip()
        except (KeyError, TypeError) as exc:
            raise LLMClientError("Некорректный ответ от Ollama") from exc


class MockLLMClient:
    """Простая заглушка для локального тестирования без API-ключей."""

    async def generate(self, system_prompt: str, user_prompt: str) -> str:
        for line in user_prompt.splitlines():
            if line.startswith("Текст:"):
                snippet = line.removeprefix("Текст:").strip()
                if snippet:
                    return f"По данным базы знаний: {snippet}"
        return "NO_INFO_IN_KB"


class FallbackLLMClient:
    """Если основная модель не ответила (429/5xx или обрыв сети), пробует запасную."""

    RETRY_CODES = {429, 500, 502, 503, 504}

    def __init__(self, primary, fallback, primary_model: str, fallback_model: str) -> None:
        self.primary = primary
        self.fallback = fallback
        self.primary_model = primary_model
        self.fallback_model = fallback_model
        self.last_model_name = primary_model

    async def generate(self, system_prompt: str, user_prompt: str) -> str:
        try:
            answer = await self.primary.generate(system_prompt, user_prompt)
            self.last_model_name = self.primary_model
            return answer
        except LLMClientError as exc:
            if exc.retryable or exc.status_code in self.RETRY_CODES:
                logger.warning(
                    "Модель %s недоступна (%s), переключаюсь на %s",
                    self.primary_model,
                    exc.status_code or "network error",
                    self.fallback_model,
                )
                answer = await self.fallback.generate(system_prompt, user_prompt)
                self.last_model_name = self.fallback_model
                return answer
            raise


def create_llm_client(settings: Settings):
    provider = settings.llm_provider
    proxy = get_proxy(settings.llm_proxy_url)

    if provider == "groq":
        endpoint = "https://api.groq.com/openai/v1/chat/completions"
        primary = OpenAICompatClient(
            "Groq",
            endpoint,
            settings.groq_api_key,
            settings.groq_model,
            settings.llm_temperature,
            settings.llm_max_tokens,
            settings.llm_timeout_seconds,
            proxy,
        )
        if settings.groq_fallback_model and settings.groq_fallback_model != settings.groq_model:
            fallback = OpenAICompatClient(
                "Groq",
                endpoint,
                settings.groq_api_key,
                settings.groq_fallback_model,
                settings.llm_temperature,
                settings.llm_max_tokens,
                settings.llm_timeout_seconds,
                proxy,
            )
            return FallbackLLMClient(primary, fallback, settings.groq_model, settings.groq_fallback_model)
        return primary

    if provider == "gemini":
        primary = GeminiClient(
            settings.gemini_api_key,
            settings.gemini_model,
            settings.llm_temperature,
            settings.llm_max_tokens,
            settings.llm_timeout_seconds,
            proxy,
        )
        if settings.gemini_fallback_model and settings.gemini_fallback_model != settings.gemini_model:
            fallback = GeminiClient(
                settings.gemini_api_key,
                settings.gemini_fallback_model,
                settings.llm_temperature,
                settings.llm_max_tokens,
                settings.llm_timeout_seconds,
                proxy,
            )
            return FallbackLLMClient(primary, fallback, settings.gemini_model, settings.gemini_fallback_model)
        return primary

    if provider == "ollama":
        return OllamaClient(
            settings.ollama_base_url,
            settings.ollama_model,
            settings.llm_temperature,
            settings.llm_max_tokens,
            settings.llm_timeout_seconds,
        )

    if provider == "huggingface":
        return OpenAICompatClient(
            "Hugging Face",
            "https://router.huggingface.co/v1/chat/completions",
            settings.hf_api_key,
            settings.hf_model,
            settings.llm_temperature,
            settings.llm_max_tokens,
            settings.llm_timeout_seconds,
            proxy,
        )

    return MockLLMClient()
