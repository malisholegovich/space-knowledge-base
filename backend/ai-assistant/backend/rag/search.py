"""
Поиск по базе знаний:
- rag-java: обращается к внешнему Java RAG-сервису (backend/rag-java)
- local: ищет напрямую по Markdown-статьям из site/docs (без Docker/Ollama/Java)
- auto (по умолчанию): сначала пробует rag-java, а если он не запущен или пуст - ищет локально по site/docs
"""

from collections import Counter
from dataclasses import dataclass
import logging
import math
from pathlib import Path
import re
import time
from typing import Any

import httpx

from backend.config import Settings, get_settings

logger = logging.getLogger(__name__)

RAG_MODE = "auto"

# rag-java возвращает RRF-скор (k=60 по двум спискам, максимум ~2/61 ≈ 0.0328)
_RRF_MAX_SCORE = 2.0 / 61.0

_SKIP_FILES = {"index.md", "assistant.md"}
_FRONTMATTER_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n?", re.DOTALL)
_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")
_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_WORD_RE = re.compile(r"[а-яёa-z0-9]+", re.IGNORECASE)

_STOP_WORDS = {
    "что", "как", "где", "когда", "почему", "зачем", "какой", "какая", "какие", "какое",
    "это", "для", "или", "при", "про", "надо", "нужно", "можно", "такое", "есть", "быть",
    "был", "была", "были", "чтобы", "если", "его", "она", "они", "оно", "чем", "через",
    "также", "очень", "только", "более", "менее", "между", "после", "перед", "около",
    "из", "от", "до", "на", "по", "за", "не", "но", "да", "ли", "же", "бы", "со", "во",
    "the", "and", "for", "with", "what", "how", "why", "are", "was", "from", "that", "this",
}


def _stem(word: str) -> str:
    w = word.lower().replace("ё", "е")
    if len(w) <= 3:
        return w
    if len(w) <= 5:
        return w[:4]
    return w[:5]


def _tokenize(text: str) -> list[str]:
    tokens = []
    for raw in _WORD_RE.findall(text.lower().replace("ё", "е")):
        if len(raw) < 2 or raw in _STOP_WORDS:
            continue
        tokens.append(_stem(raw))
    return tokens


@dataclass
class _LocalChunk:
    title: str
    path: str
    heading: str
    content: str
    chunk_index: int
    title_tokens: set[str]
    heading_tokens: set[str]
    tag_tokens: set[str]
    body_counts: Counter[str]
    body_len: int


class _LocalMarkdownIndex:
    """Легкий in-memory индекс по Markdown-статьям из site/docs."""

    def __init__(self) -> None:
        self._docs_dir: Path | None = None
        self._signature: tuple[tuple[str, int], ...] = ()
        self._chunks: list[_LocalChunk] = []
        self._idf: dict[str, float] = {}
        self._avg_len: float = 1.0

    def _scan_files(self, docs_dir: Path) -> list[Path]:
        if not docs_dir.is_dir():
            return []
        files = []
        for path in sorted(docs_dir.rglob("*.md")):
            rel_parts = path.relative_to(docs_dir).parts
            if any(part.startswith(".") for part in rel_parts):
                continue
            if path.name.lower() in _SKIP_FILES and len(rel_parts) == 1:
                continue
            files.append(path)
        return files

    def _ensure_loaded(self, docs_dir: Path) -> None:
        files = self._scan_files(docs_dir)
        sig = tuple((str(p), p.stat().st_mtime_ns) for p in files)
        if self._docs_dir == docs_dir and self._signature == sig:
            return

        chunks: list[_LocalChunk] = []
        for file_path in files:
            rel_path = file_path.relative_to(docs_dir).as_posix()
            raw = file_path.read_text(encoding="utf-8", errors="ignore")
            chunks.extend(self._parse_article(raw, rel_path))

        doc_freq: Counter[str] = Counter()
        total_len = 0
        for ch in chunks:
            unique_terms = set(ch.body_counts.keys()) | ch.title_tokens | ch.heading_tokens | ch.tag_tokens
            for term in unique_terms:
                doc_freq[term] += 1
            total_len += ch.body_len

        n_docs = max(len(chunks), 1)
        idf = {
            term: math.log(1.0 + (n_docs - df + 0.5) / (df + 0.5))
            for term, df in doc_freq.items()
        }

        self._docs_dir = docs_dir
        self._signature = sig
        self._chunks = chunks
        self._idf = idf
        self._avg_len = max(total_len / n_docs, 1.0)
        logger.info("Локальный индекс загружен: %d фрагментов из %d статей (%s)", len(chunks), len(files), docs_dir)

    def _parse_article(self, raw: str, rel_path: str) -> list[_LocalChunk]:
        title = ""
        tags_text = ""

        fm_match = _FRONTMATTER_RE.match(raw)
        body = raw
        if fm_match:
            fm = fm_match.group(1)
            body = raw[fm_match.end():]
            title_m = re.search(r'^title:\s*["\']?(.+?)["\']?\s*$', fm, re.MULTILINE)
            if title_m:
                title = title_m.group(1).strip()
            tags_m = re.findall(r"^\s*-\s+(.+?)\s*$", fm, re.MULTILINE)
            if tags_m:
                tags_text = " ".join(tags_m)

        # Очищаем разметку картинок и HTML
        body = _IMAGE_RE.sub("", body)
        body = _LINK_RE.sub(r"\1", body)
        body = _HTML_TAG_RE.sub(" ", body)

        sections: list[tuple[str, list[str]]] = []
        current_heading = ""
        current_lines: list[str] = []

        for line in body.splitlines():
            m = _HEADING_RE.match(line.strip())
            if m:
                level = len(m.group(1))
                heading_text = m.group(2).strip()
                if level == 1 and not title:
                    title = heading_text
                    continue
                if current_lines:
                    sections.append((current_heading, current_lines))
                    current_lines = []
                current_heading = heading_text
            else:
                stripped = line.strip()
                if stripped:
                    current_lines.append(stripped)

        if current_lines:
            sections.append((current_heading, current_lines))

        if not title:
            title = Path(rel_path).stem.replace("-", " ").replace("_", " ").capitalize()

        title_tokens = set(_tokenize(title))
        tag_tokens = set(_tokenize(tags_text))
        full_path = f"docs/{rel_path}"

        result: list[_LocalChunk] = []
        for heading, lines in sections:
            for piece in self._split_lines(lines, max_chars=1100):
                content = f"Раздел: {heading}\n\n{piece}" if heading else piece
                body_tokens = _tokenize(piece)
                if not body_tokens:
                    continue
                result.append(
                    _LocalChunk(
                        title=title,
                        path=full_path,
                        heading=heading,
                        content=content,
                        chunk_index=len(result),
                        title_tokens=title_tokens,
                        heading_tokens=set(_tokenize(heading)),
                        tag_tokens=tag_tokens,
                        body_counts=Counter(body_tokens),
                        body_len=len(body_tokens),
                    )
                )
        return result

    @staticmethod
    def _split_lines(lines: list[str], max_chars: int = 1100) -> list[str]:
        pieces: list[str] = []
        buf: list[str] = []
        buf_len = 0
        for line in lines:
            if buf and buf_len + len(line) + 1 > max_chars:
                pieces.append("\n".join(buf))
                # Небольшое перекрытие (последний абзац)
                buf = [buf[-1], line] if len(buf[-1]) < 300 else [line]
                buf_len = sum(len(x) for x in buf) + len(buf)
            else:
                buf.append(line)
                buf_len += len(line) + 1
        if buf:
            pieces.append("\n".join(buf))
        return pieces

    def search(self, query: str, top_k: int, docs_dir: Path) -> list[dict[str, Any]]:
        self._ensure_loaded(docs_dir)
        if not self._chunks:
            return []

        q_tokens = _tokenize(query)
        if not q_tokens:
            return []
        q_unique = set(q_tokens)

        # Нормировочная база BM25 для текущего запроса
        k1 = 1.5
        b = 0.75
        max_possible_idf = sum(self._idf.get(t, 0.5) for t in q_unique) or 1.0

        scored: list[tuple[float, float, _LocalChunk]] = []
        for ch in self._chunks:
            matched = 0
            bm25 = 0.0
            for t in q_unique:
                idf = self._idf.get(t, 0.5)
                tf = ch.body_counts.get(t, 0)
                in_title = t in ch.title_tokens
                in_heading = t in ch.heading_tokens
                in_tags = t in ch.tag_tokens

                if tf > 0 or in_title or in_heading or in_tags:
                    matched += 1

                if tf > 0:
                    denom = tf + k1 * (1.0 - b + b * (ch.body_len / self._avg_len))
                    bm25 += idf * ((tf * (k1 + 1.0)) / denom)
                if in_title:
                    bm25 += idf * 2.4
                if in_heading:
                    bm25 += idf * 1.2
                if in_tags:
                    bm25 += idf * 0.3

            if matched == 0:
                continue

            coverage = matched / len(q_unique)
            # Если из длинного запроса совпало слишком мало значимых слов, снижаем оценку
            if len(q_unique) >= 3 and matched == 1 and not (q_unique & ch.title_tokens):
                continue

            # Для коротких обзорных вопросов ("Что такое Марс?") поднимаем введение статьи
            if len(q_unique) <= 2 and (q_unique & ch.title_tokens):
                if ch.chunk_index == 0:
                    bm25 += max_possible_idf * 2.0
                elif ch.chunk_index == 1:
                    bm25 += max_possible_idf * 1.2

            rank_score = bm25 * (0.45 + 0.55 * coverage)
            norm_score = rank_score / (max_possible_idf * 3.0)
            score = max(0.0, min(1.0, round(norm_score, 3)))
            if score > 0.0:
                scored.append((rank_score, score, ch))

        scored.sort(key=lambda item: item[0], reverse=True)
        return [
            {
                "content": ch.content,
                "title": ch.title,
                "path": ch.path,
                "score": score,
            }
            for _, score, ch in scored[:top_k]
        ]


_local_index = _LocalMarkdownIndex()
_rag_java_unavailable_until: float = 0.0
_RAG_JAVA_COOLDOWN_SEC = 30.0


def _normalize_path(item: dict[str, Any]) -> str:
    source_path = str(item.get("sourcePath") or "").strip().replace("\\", "/").lstrip("/")
    if not source_path:
        source_url = str(item.get("sourceUrl") or "index").strip().strip("/")
        source_path = f"{source_url}.md" if not source_url.endswith(".md") else source_url
    if source_path.startswith("site/docs/"):
        source_path = source_path[len("site/"):]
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


def _search_rag_java(query: str, top_k: int, settings: Settings, connect_timeout: float = 2.0) -> list[dict[str, Any]]:
    rag_url = settings.rag_service_url.rstrip("/")
    timeout = httpx.Timeout(settings.rag_timeout_seconds, connect=connect_timeout)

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
        path = _normalize_path(item)
        # Пропускаем служебные страницы, если попали в индекс
        if path in {"docs/index.md", "docs/assistant.md"}:
            continue
        chunks.append(
            {
                "content": str(content),
                "title": str(item.get("articleTitle") or ""),
                "path": path,
                "score": _normalize_score(item.get("score")),
            }
        )
    return chunks


def get_active_rag_mode(settings: Settings | None = None) -> str:
    cfg = settings or get_settings()
    if cfg.rag_mode == "local":
        return "local-docs"
    if cfg.rag_mode == "rag-java":
        return "rag-java"

    # В режиме auto быстро проверяем доступность rag-java
    try:
        url = f"{cfg.rag_service_url.rstrip('/')}/api/rag/status"
        with httpx.Client(timeout=httpx.Timeout(1.0, connect=0.5), trust_env=False) as client:
            resp = client.get(url)
            if resp.status_code == 200 and resp.json().get("indexedChunks", 0) > 0:
                return "rag-java"
    except Exception:
        pass
    return "local-docs"


def search(query: str, top_k: int = 4, settings: Settings | None = None) -> list[dict[str, Any]]:
    query = query.strip()
    if not query:
        return []

    cfg = settings or get_settings()

    if cfg.rag_mode == "rag-java":
        return _search_rag_java(query, top_k, cfg, connect_timeout=cfg.rag_timeout_seconds)

    if cfg.rag_mode == "local":
        return _local_index.search(query, top_k, cfg.resolved_docs_dir())

    # Режим auto: пробуем rag-java, при недоступности или пустом индексе переключаемся на local
    global _rag_java_unavailable_until
    now = time.monotonic()
    if now >= _rag_java_unavailable_until:
        try:
            results = _search_rag_java(query, top_k, cfg, connect_timeout=1.0)
            if results:
                return results
            logger.warning("rag-java вернул пустой список (индекс не построен?), использую локальный поиск по site/docs")
            _rag_java_unavailable_until = now + _RAG_JAVA_COOLDOWN_SEC
        except Exception as exc:
            logger.info("rag-java недоступен (%s), использую локальный поиск по site/docs", exc)
            _rag_java_unavailable_until = now + _RAG_JAVA_COOLDOWN_SEC

    return _local_index.search(query, top_k, cfg.resolved_docs_dir())
