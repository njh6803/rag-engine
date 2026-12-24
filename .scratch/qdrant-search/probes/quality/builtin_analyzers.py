"""Qdrant의 키워드 검색을 평가 세트로 잰다. 낱말을 나누는 쪽만 바꾼다.

같은 조각의 같은 글(절 제목과 본문)을 우리 서버의 Kiwi와 Qdrant 1.20.0에 든 분석기 둘로 나눠 넣고,
키워드 검색만의 적중률과 벡터 순위와 합친 적중률을 낸다. 벡터 순위는 저장소에 기록된 실제 bge-m3
값을 전부 견준 것이다. 갱신일 조건이 있는 질의가 있어, 낱말로 찾은 조각을 모두 받은 뒤 조건에 맞는
것 가운데 앞의 50개를 쓴다.
"""

import json
import re
import zlib
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

import httpx
import numpy as np
import psycopg

from rag_engine.adapters.inference_records import embedding_key
from rag_engine.adapters.kiwi import tokenize_keywords
from rag_engine.domain.index_text import compose_index_text

EVALS = Path("evals/public-docs")
URL = "postgresql://rag:probe@127.0.0.1:55440/rag_eval_real"
http = httpx.Client(base_url="http://127.0.0.1:16333", trust_env=False, timeout=60)
SPACE = re.compile(r"\s+")
BUILTIN = {
    "Qdrant 분석기 multilingual": "multilingual",
    "Qdrant 분석기 word": "word",
}


def tight(text: str) -> str:
    return SPACE.sub("", text)


def lines(name: str) -> list[dict]:
    return [json.loads(line) for line in (EVALS / name).read_text().splitlines()]


def document(text: str, tokenizer: str, average: float) -> dict:
    return {
        "model": "qdrant/bm25",
        "text": text,
        "options": {
            "tokenizer": tokenizer,
            "stemmer": {"type": "none"},
            "stopwords": {"custom": []},
            "avg_len": average,
        },
    }


def kiwi_vector(words: list[str], average: float) -> dict:
    counts = Counter(zlib.crc32(word.encode()) for word in words)
    norm = 1.2 * (0.25 + 0.75 * len(words) / average)
    return {
        "indices": list(counts),
        "values": [count * 2.2 / (count + norm) for count in counts.values()],
    }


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
    place = {row[0]: at for at, row in enumerate(rows)}
    texts = [compose_index_text(tuple(row[5]), row[2]) for row in rows]
    bare = [tight(row[2]) for row in rows]
    matrix = np.array([json.loads(row[4]) for row in rows], dtype=np.float32)
    matrix /= np.linalg.norm(matrix, axis=1, keepdims=True)
    of_document = defaultdict(list)
    for at, row in enumerate(rows):
        of_document[row[1]].append(at)

    kiwi = [tokenize_keywords(text) for text in texts]
    averages = {"kiwi": float(np.mean([len(words) for words in kiwi]))}
    spaced = float(np.mean([len(text.split()) for text in texts]))
    ways = {"우리 서버의 Kiwi": None, **BUILTIN}
    for number, tokenizer in enumerate(ways.values()):
        name = f"way{number}"
        http.delete(f"/collections/{name}")
        http.put(
            f"/collections/{name}",
            json={"vectors": {}, "sparse_vectors": {"words": {"modifier": "idf"}}},
        ).raise_for_status()
        for start in range(0, len(rows), 200):
            points = [
                {
                    "id": rows[at][0],
                    "vector": {
                        "words": kiwi_vector(kiwi[at], averages["kiwi"])
                        if tokenizer is None
                        else document(texts[at], tokenizer, spaced)
                    },
                    "payload": {},
                }
                for at in range(start, min(start + 200, len(rows)))
            ]
            http.put(
                f"/collections/{name}/points", params={"wait": "true"}, json={"points": points}
            ).raise_for_status()

    print(f"조각 {len(rows)}개, 문서 {len(of_document)}개. 상위 5개 안에 정답이 든 비율")
    for list_name in ("human", "keyword"):
        hits: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        empty: Counter[str] = Counter()
        total = 0
        for row in lines(f"queries-{list_name}.jsonl"):
            right = {
                at
                for item in evidence[row["evidence_id"]]
                if item["kind"] == "passage"
                for at in of_document[item["document"]]
                if tight(item["passage"]) in bare[at]
            }
            total += 1
            allowed = np.ones(len(rows), dtype=bool)
            for name, value in (row.get("filter") or {}).items():
                limit = datetime.fromisoformat(value)
                after = np.array([one[3] >= limit for one in rows])
                allowed &= after if name == "updated_after" else ~after
            vector = asked[embedding_key("BAAI/bge-m3", row["query"])]
            scores = matrix @ (vector / np.linalg.norm(vector))
            scores[~allowed] = -9
            by_vector = [int(at) for at in np.argsort(-scores)[:50] if scores[at] > -9]
            hits["벡터만"][1] += any(at in right for at in by_vector[:5])
            for number, (label, tokenizer) in enumerate(ways.items()):
                words = sorted({zlib.crc32(w.encode()) for w in tokenize_keywords(row["query"])})
                question = (
                    {"indices": words, "values": [1.0] * len(words)}
                    if tokenizer is None
                    else document(row["query"], tokenizer, spaced)
                )
                found = http.post(
                    f"/collections/way{number}/points/query",
                    json={"query": question, "using": "words", "limit": len(rows)},
                ).json()["result"]["points"]
                by_word = [place[p["id"]] for p in found if allowed[place[p["id"]]]][:50]
                empty[label] += not by_word
                fused: dict[int, float] = defaultdict(float)
                for ranked in (by_vector, by_word):
                    for rank, at in enumerate(ranked, 1):
                        fused[at] += 1 / (60 + rank)
                best = sorted(fused, key=lambda at: (-fused[at], rows[at][0]))[:5]
                hits[label][0] += any(at in right for at in by_word[:5])
                hits[label][1] += any(at in right for at in best)
        print(f"\n질문 목록 {list_name} ({total}개), 벡터만 {hits['벡터만'][1] / total:.1%}")
        for label in ways:
            alone, both = hits[label]
            print(
                f"  {label}: 낱말 검색만 {alone / total:.1%}, 벡터와 합침 {both / total:.1%},"
                f" 낱말로 하나도 못 찾은 질문 {empty[label]}개"
            )


if __name__ == "__main__":
    main()
