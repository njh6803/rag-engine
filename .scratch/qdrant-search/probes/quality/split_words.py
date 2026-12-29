"""날짜나 번호처럼 기호가 든 낱말을 검색 사본에서도 찾는지 본다.

조각 표의 키워드 열은 `to_tsvector('simple', …)`을 거치며 그런 낱말을 한 번 더 쪼갠다.
`2026-12-24`는 `2026`, `-12`, `-24`가 된다. 지금 제품은 질의도 PostgreSQL이 같은 규칙으로 쪼개서
찾는다. 그 열로 채운 검색 사본에서 질의의 낱말을 번호로 바꾸는 방법 둘을 지금 제품과 견준다.

`support/fill_qdrant.py`로 채운 Qdrant와 평가 세트를 색인한 데이터베이스를 읽기만 한다.
"""

import json
import statistics
import time
import zlib
from collections import defaultdict
from pathlib import Path

import httpx
import psycopg

from rag_engine.adapters.kiwi import tokenize_keywords
from rag_engine.adapters.postgres.vector_index import _tsquery

EVALS = Path("evals/public-docs")
URL = "postgresql://rag:probe@127.0.0.1:55440/rag_eval_real"
EXAMPLES = ("2026-12-24 시행", "1,000만원 이하", "별표 1503-3", "문의 010-1234-5678", "버전 0.8.7")
http = httpx.Client(base_url="http://127.0.0.1:16333", trust_env=False, timeout=60)


def pieces(connection: psycopg.Connection, words: list[str]) -> dict[str, list[str]]:
    """낱말마다 PostgreSQL이 키워드 열에 적을 모양."""
    rows = connection.execute(
        "SELECT w, tsvector_to_array(to_tsvector('simple', w)) FROM unnest(%s::text[]) AS w",
        (words,),
    ).fetchall()
    return {row[0]: row[1] for row in rows}


def found_now(connection: psycopg.Connection, version: str, word: str) -> set[str]:
    """지금 제품의 키워드 조건에 걸리는 조각."""
    rows = connection.execute(
        "SELECT id::text FROM chunks"
        " WHERE index_version_id = %s AND keywords @@ to_tsquery('simple', %s)",
        (version, _tsquery([word])),
    ).fetchall()
    return {row[0] for row in rows}


def found_in_copy(version: str, words: list[str]) -> list[str]:
    """검색 사본의 키워드 검색이 내는 후보 50개의 차례."""
    numbers = sorted({zlib.crc32(word.encode()) for word in words})
    answer = http.post(
        f"/collections/chunks_{version.replace('-', '')}/points/query",
        json={
            "query": {"indices": numbers, "values": [1.0] * len(numbers)},
            "using": "words",
            "limit": 50,
        },
    )
    answer.raise_for_status()
    return [point["id"] for point in answer.json()["result"]["points"]]


def main() -> None:
    with psycopg.connect(URL, autocommit=True) as connection:
        connection.execute("SET default_transaction_read_only = on")
        row = connection.execute(
            "SELECT current_index_version_id::text FROM knowledge_bases"
            " WHERE current_index_version_id IS NOT NULL"
        ).fetchone()
        assert row is not None
        version: str = row[0]
        texts = connection.execute(
            "SELECT id::text, text FROM chunks WHERE index_version_id = %s ORDER BY id", (version,)
        ).fetchall()
        chunks_of: dict[str, set[str]] = defaultdict(set)
        for identifier, text in texts:
            for word in tokenize_keywords(text):
                chunks_of[word].add(identifier)
        shapes = pieces(connection, list(chunks_of))
        gone = sorted(word for word, shape in shapes.items() if not shape)
        split = sorted(w for w, shape in shapes.items() if shape and w.lower() not in shape)
        touched = set().union(*(chunks_of[word] for word in split))
        print(
            f"조각 {len(texts)}개의 본문에서 뽑은 서로 다른 낱말 {len(chunks_of)}개 가운데"
            f" PostgreSQL이 다시 쪼개는 것 {len(split)}개, 그런 낱말이 든 조각 {len(touched)}개."
            f" 아예 적지 않는 것 {gone}"
        )

        asked = [
            json.loads(line)["query"]
            for name in ("human", "keyword")
            for line in (EVALS / f"queries-{name}.jsonl").read_text().splitlines()
        ]
        asked_words = sorted({word for query in asked for word in tokenize_keywords(query)})
        asked_shapes = pieces(connection, asked_words)
        again = [word for word, shape in asked_shapes.items() if word.lower() not in shape]
        print(
            f"평가 질의 {len(asked)}개의 서로 다른 낱말 {len(asked_words)}개 가운데"
            f" 다시 쪼개지는 것 {len(again)}개"
        )

        took = []
        for query in asked:
            joined = " ".join(tokenize_keywords(query))
            began = time.perf_counter()
            pieces(connection, [joined])
            took.append((time.perf_counter() - began) * 1000)
        print(
            f"질의 하나의 낱말을 PostgreSQL에 물어 쪼개는 시간:"
            f" 가운데값 {statistics.median(took):.2f}밀리초, 가장 긴 것 {max(took):.2f}밀리초"
        )

        now = kept = through = top = 0
        for word in split:
            wanted = found_now(connection, version, word)
            now += bool(wanted)
            kept += bool(wanted & set(found_in_copy(version, [word])))
            places = found_in_copy(version, shapes[word])
            through += bool(wanted & set(places))
            top += bool(wanted & set(places[:5]))
        print(f"\n다시 쪼개지는 낱말 {len(split)}개를 하나씩 찾는다")
        print(f"  지금 제품이 찾은 낱말: {now}개")
        print("  지금 제품이 찾는 조각이 검색 사본의 후보 50개에 든 낱말")
        print(f"    질의의 낱말을 그대로 번호로 바꿀 때: {kept}개")
        print(
            f"    질의의 낱말도 같은 함수로 쪼갠 뒤 번호로 바꿀 때: {through}개"
            f"(위쪽 5개 안 {top}개)"
        )

        print("\n예")
        for text in EXAMPLES:
            words = tokenize_keywords(text)
            joined = " ".join(words)
            stored = pieces(connection, [joined])[joined]
            for word, shape in pieces(connection, words).items():
                asked_now = _tsquery([word])
                match = connection.execute(
                    "SELECT to_tsvector('simple', %s) @@ q, q::text"
                    " FROM to_tsquery('simple', %s) AS q",
                    (joined, asked_now),
                ).fetchone()
                assert match is not None
                print(
                    f"  {text!r}의 {word!r} → {shape}. 이 글이 든 조각을 찾는가:"
                    f" 지금 제품 {'예' if match[0] else '아니요'}(질의 {match[1]}),"
                    f" 그대로 번호로 {'예' if word in stored else '아니요'},"
                    f" 같은 함수로 쪼갠 뒤 {'예' if set(shape) <= set(stored) else '아니요'}"
                )


if __name__ == "__main__":
    main()
