"""키워드 점수에 쓰는 "조각의 평균 길이"를 틀리게 적으면 적중률이 얼마나 달라지는지 본다.

문서가 늘면 진짜 평균은 조금씩 바뀌지만, 이미 넣은 조각의 값은 넣을 때의 평균으로 셈한 것이다.
그래서 평균을 일부러 틀리게 적었을 때(절반, 두 배, 네 배, Qdrant의 기본값) 상위 5 적중률이 얼마나
움직이는지와, 상위 5개 안에 정답이 들었는지가 달라진 질의의 수를 잰다. 상위 5개의 순서나 다른 조각이
바뀐 것은 세지 않는다. 점수 식은 Qdrant가 내는 것과 같다(k1=1.2, b=0.75, 무게는
ln((N-n+0.5)/(n+0.5)+1)).
"""

import json
import math
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

import numpy as np
import psycopg

from rag_engine.adapters.inference_records import embedding_key
from rag_engine.adapters.kiwi import tokenize_keywords
from rag_engine.domain.index_text import compose_index_text

EVALS = Path("evals/public-docs")
URL = "postgresql://rag:probe@127.0.0.1:55440/rag_eval_real"
SPACE = re.compile(r"\s+")


def tight(text: str) -> str:
    return SPACE.sub("", text)


def lines(name: str) -> list[dict]:
    return [json.loads(line) for line in (EVALS / name).read_text().splitlines()]


def main() -> None:
    evidence = {row["id"]: row["evidence"] for row in lines("evidence.jsonl")}
    keys = (EVALS / "records/query-embeddings.keys").read_text().split()
    values = np.fromfile(EVALS / "records/query-embeddings.f32", dtype="<f4").reshape(len(keys), -1)
    asked = dict(zip(keys, values, strict=True))
    with psycopg.connect(URL) as connection:
        rows = connection.execute(
            "SELECT c.id::text, d.key, c.text, c.updated_at, c.embedding::text,"
            " c.location->'section'"
            " FROM chunks c JOIN documents d ON d.id = c.document_id"
        ).fetchall()
    bare = [tight(row[2]) for row in rows]
    matrix = np.array([json.loads(row[4]) for row in rows], dtype=np.float32)
    matrix /= np.linalg.norm(matrix, axis=1, keepdims=True)
    of_document = defaultdict(list)
    for at, row in enumerate(rows):
        of_document[row[1]].append(at)
    counted = [Counter(tokenize_keywords(compose_index_text(tuple(r[5]), r[2]))) for r in rows]
    lengths = np.array([sum(c.values()) for c in counted], dtype=np.float64)
    real = float(lengths.mean())
    holding: dict[str, list[tuple[int, int]]] = defaultdict(list)
    for at, counts in enumerate(counted):
        for word, count in counts.items():
            holding[word].append((at, count))

    questions = []
    for list_name in ("human", "keyword"):
        for row in lines(f"queries-{list_name}.jsonl"):
            right = {
                at
                for item in evidence[row["evidence_id"]]
                if item["kind"] == "passage"
                for at in of_document[item["document"]]
                if tight(item["passage"]) in bare[at]
            }
            allowed = np.ones(len(rows), dtype=bool)
            for name, value in (row.get("filter") or {}).items():
                limit = datetime.fromisoformat(value)
                after = np.array([one[3] >= limit for one in rows])
                allowed &= after if name == "updated_after" else ~after
            vector = asked[embedding_key("BAAI/bge-m3", row["query"])]
            scores = matrix @ (vector / np.linalg.norm(vector))
            scores[~allowed] = -9
            by_vector = [int(at) for at in np.argsort(-scores)[:50] if scores[at] > -9]
            words = sorted(set(tokenize_keywords(row["query"])))
            questions.append((list_name, right, allowed, by_vector, words))

    print(f"조각 {len(rows)}개, 진짜 평균 길이 {real:.1f}낱말")
    ways = [
        ("진짜 평균", real),
        ("절반으로 적음", real / 2),
        ("두 배로 적음", real * 2),
        ("네 배로 적음", real * 4),
        ("Qdrant의 기본값 256", 256.0),
    ]
    first: list[bool] = []
    for label, average in ways:
        norms = 1.2 * (0.25 + 0.75 * lengths / average)
        found: dict[str, list[bool]] = defaultdict(list)
        for list_name, right, allowed, by_vector, words in questions:
            scores = np.zeros(len(rows))
            for word in words:
                posting = holding.get(word, [])
                weight = math.log((len(rows) - len(posting) + 0.5) / (len(posting) + 0.5) + 1)
                for at, count in posting:
                    scores[at] += weight * count * 2.2 / (count + norms[at])
            scores[~allowed] = 0
            by_word = [int(at) for at in np.argsort(-scores, kind="stable")[:50] if scores[at] > 0]
            fused: dict[int, float] = defaultdict(float)
            for ranked in (by_vector, by_word):
                for rank, at in enumerate(ranked, 1):
                    fused[at] += 1 / (60 + rank)
            best = sorted(fused, key=lambda at: (-fused[at], rows[at][0]))[:5]
            found[list_name].append(any(at in right for at in best))
        every = found["human"] + found["keyword"]
        first = first or every
        changed = sum(one != other for one, other in zip(first, every, strict=True))
        print(
            f"{label} ({average:.0f}): 문장 {np.mean(found['human']):.1%},"
            f" 낱말 {np.mean(found['keyword']):.1%},"
            f" 상위 5개 안에 정답이 들었는지가 진짜 평균과 다른 질문 {len(every)}개 가운데"
            f" {changed}개"
        )


if __name__ == "__main__":
    main()
