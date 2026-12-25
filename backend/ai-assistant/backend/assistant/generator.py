import re

from backend.assistant.llm_client import create_llm_client
from backend.config import Settings
from backend.schemas import AskResponse, RetrievedChunk, SourceItem

NO_INFO_SENTINEL = "NO_INFO_IN_KB"

NO_INFO_ANSWER_RU = (
    "К сожалению, в базе знаний недостаточно информации для ответа на этот вопрос. "
    "Попробуйте переформулировать запрос или уточнить тему."
)

SYSTEM_PROMPT = f"""Ты - ассистент базы знаний.

Правила:
1. Отвечай только на основе переданных фрагментов из базы знаний.
2. Не придумывай факты и не добавляй информацию извне, которой нет в контексте.
3. Если в фрагментах нет ответа на вопрос, верни ровно одну строку: {NO_INFO_SENTINEL}
4. Если контекст покрывает вопрос частично, ответь по имеющимся фактам и коротко укажи, чего не хватает.
5. Отвечай на русском языке, кратко и по делу. Указывай названия использованных статей.
"""

_NO_INFO_PHRASES = (
    "no_info_in_kb",
    "в базе знаний нет информации",
    "в предоставленном контексте нет информации",
    "в переданном контексте нет информации",
    "информации недостаточно для ответа",
)

_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


def build_vitepress_url(path: str, site_base_url: str) -> str:
    """Переводит путь к .md файлу в ссылку на страницу VitePress."""
    cleaned = path.strip().replace("\\", "/")
    if cleaned.startswith(("http://", "https://")):
        return cleaned

    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    cleaned = cleaned.lstrip("/")

    # В VitePress статьи лежат в docs/ (или site/docs/), в URL этот префикс не попадает
    if cleaned.startswith("site/docs/"):
        cleaned = cleaned[len("site/docs/"):]
    elif cleaned.startswith("docs/"):
        cleaned = cleaned[len("docs/"):]

    if cleaned.endswith("/index.md"):
        cleaned = cleaned[: -len("index.md")]
    elif cleaned == "index.md":
        cleaned = ""
    elif cleaned.endswith(".md"):
        cleaned = cleaned[: -len(".md")]

    base = site_base_url.strip().rstrip("/")
    if not base:
        return f"/{cleaned}" if cleaned else "/"
    return f"{base}/{cleaned}" if cleaned else f"{base}/"


def _collect_sources(chunks: list[RetrievedChunk], site_base_url: str) -> list[SourceItem]:
    by_url: dict[str, SourceItem] = {}
    for chunk in chunks:
        url = build_vitepress_url(chunk.path, site_base_url)
        existing = by_url.get(url)
        if existing is None:
            by_url[url] = SourceItem(
                title=chunk.title,
                url=url,
                path=chunk.path,
                score=chunk.score,
            )
        elif chunk.score is not None and (existing.score is None or chunk.score > existing.score):
            by_url[url] = existing.model_copy(update={"score": chunk.score})
    return list(by_url.values())


def _build_user_prompt(question: str, chunks: list[RetrievedChunk]) -> str:
    parts = []
    for i, chunk in enumerate(chunks, start=1):
        parts.append(
            f"[{i}] Статья: {chunk.title}\n"
            f"Текст: {chunk.content.strip()}"
        )
    context = "\n\n".join(parts)
    return (
        f"Вопрос: {question}\n\n"
        f"Фрагменты из базы знаний:\n\n{context}\n\n"
        f"Ответь строго по контексту. Если ответа нет, верни только {NO_INFO_SENTINEL}."
    )


def _is_no_info(text: str) -> bool:
    low = text.strip().lower()
    if not low:
        return True
    return any(phrase in low for phrase in _NO_INFO_PHRASES)


class AnswerGenerator:
    def __init__(self, settings: Settings, llm_client=None) -> None:
        self.settings = settings
        self.llm_client = llm_client or create_llm_client(settings)

    async def generate_answer(
        self,
        question: str,
        chunks: list[RetrievedChunk],
    ) -> AskResponse:
        relevant = [
            c for c in chunks
            if c.score is None or c.score >= self.settings.min_relevance_score
        ]

        if not relevant:
            return AskResponse(
                answer=NO_INFO_ANSWER_RU,
                sources=[],
                found_in_kb=False,
                provider=self.settings.llm_provider,
                model=self.settings.active_model_name(),
            )

        user_prompt = _build_user_prompt(question, relevant)
        raw_reply = await self.llm_client.generate(SYSTEM_PROMPT, user_prompt)
        answer_text = _THINK_RE.sub("", raw_reply).strip()
        used_model = getattr(self.llm_client, "last_model_name", None) or self.settings.active_model_name()

        if _is_no_info(answer_text):
            return AskResponse(
                answer=NO_INFO_ANSWER_RU,
                sources=[],
                found_in_kb=False,
                provider=self.settings.llm_provider,
                model=used_model,
            )

        sources = _collect_sources(relevant, self.settings.site_base_url)
        return AskResponse(
            answer=answer_text,
            sources=sources,
            found_in_kb=True,
            provider=self.settings.llm_provider,
            model=used_model,
        )
