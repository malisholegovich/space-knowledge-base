"""
Скрипт проверки ассистента на наборе тестовых вопросов (по базе о космосе и вне базы).

Запуск локально:
    python scripts/demo_check.py
Против запущенного сервера:
    python scripts/demo_check.py --url http://127.0.0.1:8000
"""

import argparse
import asyncio
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.main import app  # noqa: E402

TEST_QUESTIONS = [
    ("Марс", "Из чего состоит атмосфера Марса?", True),
    ("Сатурн", "Из чего состоят кольца Сатурна и как он выглядит в телескоп?", True),
    ("Белка и Стрелка", "Когда летали Белка и Стрелка и на каком корабле?", True),
    ("Солнечное затмение", "Как происходит солнечное затмение?", True),
    ("Вне базы #1", "Напиши рецепт борща со сметаной.", False),
    ("Вне базы #2", "Кто выиграл чемпионат мира по футболу в 2022 году?", False),
]


async def run_checks(base_url: str | None) -> int:
    if base_url:
        client = httpx.AsyncClient(base_url=base_url.rstrip("/"), timeout=60.0)
    else:
        transport = httpx.ASGITransport(app=app)
        client = httpx.AsyncClient(transport=transport, base_url="http://testserver", timeout=60.0)

    passed = 0
    async with client:
        health = (await client.get("/health")).json()
        print(f"API OK | provider={health['provider']} | model={health['model']} | rag={health['rag_mode']}")
        print("-" * 60)

        for tag, question, expect_found in TEST_QUESTIONS:
            res = await client.post("/api/ask", json={"question": question, "top_k": 4})
            print(f"\n[{tag}] {question}")
            if res.status_code != 200:
                print(f"Ошибка HTTP {res.status_code}: {res.text}")
                continue

            data = res.json()
            ok = data["found_in_kb"] == expect_found
            if ok:
                passed += 1
            print(f"Результат: {'OK' if ok else 'FAIL'} (found_in_kb={data['found_in_kb']})")
            print(f"Ответ: {data['answer']}")
            if data["sources"]:
                print("Источники:")
                for src in data["sources"]:
                    print(f"  - {src['title']}: {src['url']}")
            else:
                print("Источники: нет")

    print("\n" + "-" * 60)
    print(f"Пройдено: {passed}/{len(TEST_QUESTIONS)}")
    return 0 if passed == len(TEST_QUESTIONS) else 1


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default=None, help="URL запущенного сервера (если не задан - запуск напрямую)")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(run_checks(args.url)))


if __name__ == "__main__":
    main()
