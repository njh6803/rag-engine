"""큰 원천을 지운 직후처럼 검색 사본에 지울 조각이 많이 남은 때, 검색 하나가 얼마나 걸리는지 잰다.

원천을 지우는 요청은 원천 행에 지움 표시만 쓰고, 조각은 작업자가 뒤에서 옮긴다. 그동안 그 원천의
조각은 조각 표에서 확인할 때 빠진다. ADR 0046의 규칙은 빠진 조각이 있으면 받는 수를 늘려 다시 찾는
것이다. 둘을 견준다.

- 늘려 찾기: 50개로 시작해 네 배씩 늘린다. 멈추는 조건은 ADR 0046의 것이고 횟수에 상한이 없다.
- 원천으로 거르기: 사본에 원천의 식별자를 함께 두고, 지운 원천을 뺀 조각만 Qdrant에 묻는다.

지우기 전에 벡터 색인을 짓기 전과 지은 뒤의 검색 시간도 잰다(`plain`). 새 색인 버전으로 바꿀 때
Qdrant가 벡터 색인을 다 짓기까지 기다려야 하는지 보려는 것이다.

쓰는 법: deleted_source.py fill, 이어서 plain, 이어서 deleted(이 차례로 한 번씩. `plain`이 색인을
지으므로 다시 재려면 `fill`부터 한다)
환경 변수: PROBE_DATABASE_URL(빈 데이터베이스), PROBE_QDRANT_URL
"""

import json
import multiprocessing
import os
import statistics
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import numpy as np
import psycopg

DATABASE = os.environ["PROBE_DATABASE_URL"]
QDRANT = os.environ["PROBE_QDRANT_URL"]
RECORDS = Path("evals/public-docs/records")
NAME, CHUNKS, PER_DOCUMENT, WANTED, WIDER = "deleted_source", 100_000, 20, 50, 4
VOCABULARY, WORDS, QUERY_WORDS, QUERIES, FILLERS = 20_000, 60, 6, 40, 4
GROUP = uuid.UUID(int=1)
http = httpx.Client(base_url=QDRANT, trust_env=False, timeout=300)
SCHEMA = """
DROP TABLE IF EXISTS chunks, documents, sources;
CREATE TABLE sources (id int PRIMARY KEY, deleted_at timestamptz);
CREATE TABLE documents (id uuid PRIMARY KEY, source_id int NOT NULL REFERENCES sources);
CREATE TABLE chunks (id uuid PRIMARY KEY, document_id uuid NOT NULL REFERENCES documents,
  group_id uuid NOT NULL, updated_at timestamptz NOT NULL DEFAULT now(), text text NOT NULL);
"""
# 원천 0~4는 조각의 50, 40, 8, 1.9, 0.1%를 든다. 앞에서부터 지우면 남는 조각이 50,000개, 10,000개,
# 2,000개, 100개가 된다.
SHARES = (0.5, 0.4, 0.08, 0.019, 0.001)


def vectors(name: str) -> np.ndarray:
    loaded = np.fromfile(RECORDS / f"{name}-embeddings.f32", dtype=np.float32).reshape(-1, 1024)
    return loaded / np.linalg.norm(loaded, axis=1, keepdims=True)


def zipf(rng: np.random.Generator, size: tuple[int, int]) -> np.ndarray:
    """흔한 낱말은 자주, 드문 낱말은 가끔 나오게 뽑는다."""
    weight = 1 / (np.arange(VOCABULARY) + 10)
    return rng.choice(VOCABULARY, size=size, p=weight / weight.sum())


def put_points(part: int, chunks: list[tuple[uuid.UUID, int]]) -> None:
    """조각(식별자와 원천의 번호)을 Qdrant에 넣는다. 벡터는 실제 벡터 둘을 섞은 것이다."""
    rng = np.random.default_rng(100 + part)
    real = vectors("chunk")
    near = np.argsort(-(real @ real.T), axis=1)[:, 1:11]
    mine = httpx.Client(base_url=QDRANT, trust_env=False, timeout=300)
    for start in range(0, len(chunks), 500):
        batch = chunks[start : start + 500]
        chosen = rng.integers(0, len(real), len(batch))
        partner = near[chosen, rng.integers(0, near.shape[1], len(batch))]
        mixed = 0.75 * real[chosen] + 0.25 * real[partner]
        mixed += rng.normal(0, 0.2 / 32, mixed.shape)
        words = zipf(rng, (len(batch), WORDS))
        points = []
        for (one, source), vector, picked in zip(batch, mixed, words, strict=True):
            numbers, counts = np.unique(picked, return_counts=True)
            sparse = {"indices": numbers.tolist(), "values": counts.tolist()}
            dense = [round(float(x), 6) for x in vector]
            points.append(
                {
                    "id": str(one),
                    "vector": {"dense": dense, "words": sparse},
                    "payload": {"group": str(GROUP), "source": source},
                }
            )
        mine.put(
            f"/collections/{NAME}/points", params={"wait": "true"}, json={"points": points}
        ).raise_for_status()


def fill() -> None:
    rng = np.random.default_rng(11)
    documents = [uuid.uuid4() for _ in range(CHUNKS // PER_DOCUMENT)]
    edges = np.cumsum([0, *SHARES]) * len(documents)
    ranks = np.searchsorted(edges, np.arange(len(documents)), side="right") - 1
    source_of = [int(ranks[at]) for at in rng.permutation(len(documents))]
    chunks = [(uuid.uuid4(), at) for at in range(len(documents)) for _ in range(PER_DOCUMENT)]
    with psycopg.connect(DATABASE, autocommit=True) as connection:
        connection.execute(SCHEMA)
        connection.execute("INSERT INTO sources SELECT generate_series(0, 4)")
        with connection.cursor().copy("COPY documents FROM STDIN") as copy:
            for one, source in zip(documents, source_of, strict=True):
                copy.write_row((one, source))
        with connection.cursor().copy(
            "COPY chunks (id, document_id, group_id, text) FROM STDIN"
        ) as copy:
            for one, at in chunks:
                copy.write_row((one, documents[at], GROUP, uuid.uuid4().hex * 30))
        connection.execute("VACUUM ANALYZE")
    http.delete(f"/collections/{NAME}")
    http.put(
        f"/collections/{NAME}",
        json={
            "vectors": {"dense": {"size": 1024, "distance": "Cosine"}},
            "sparse_vectors": {"words": {"modifier": "idf"}},
            "optimizers_config": {"indexing_threshold": 0},
        },
    ).raise_for_status()
    for field, kind in (("group", "keyword"), ("source", "integer")):
        http.put(
            f"/collections/{NAME}/index", json={"field_name": field, "field_schema": kind}
        ).raise_for_status()
    labelled = [(one, source_of[at]) for one, at in chunks]
    with multiprocessing.Pool(FILLERS) as pool:
        pool.starmap(put_points, [(part, labelled[part::FILLERS]) for part in range(FILLERS)])
    count = http.post(f"/collections/{NAME}/points/count", json={"exact": True}).json()
    print(f"조각 {count['result']['count']:,}개를 넣음")


def build_index() -> None:
    """벡터 색인을 짓게 하고 다 지을 때까지 기다린다."""
    began = time.perf_counter()
    http.patch(
        f"/collections/{NAME}", json={"optimizers_config": {"indexing_threshold": 10_000}}
    ).raise_for_status()
    quiet = 0
    while quiet < 3:
        time.sleep(1)
        info = http.get(f"/collections/{NAME}").raise_for_status().json()["result"]
        quiet = quiet + 1 if info["status"] == "green" else 0
    print(
        f"벡터 색인을 짓는 데 {time.perf_counter() - began:.0f}초"
        f" (색인된 벡터 {info['indexed_vectors_count']:,}개)",
        flush=True,
    )


CONFIRM = """
SELECT f.id::text, c.text FROM unnest(%s::uuid[]) AS f(id)
JOIN LATERAL (SELECT c.* FROM chunks c WHERE c.id = f.id AND c.group_id = %s OFFSET 0) c ON true
JOIN documents d ON d.id = c.document_id JOIN sources s ON s.id = d.source_id
WHERE s.deleted_at IS NULL
"""


def ask(vector: list[float], words: list[int], amount: int, gone: list[int]) -> list[list[str]]:
    must = [{"key": "group", "match": {"any": [str(GROUP)]}}]
    chosen: dict[str, object] = {"must": must}
    if gone:
        chosen["must_not"] = [{"key": "source", "match": {"any": gone}}]
    sparse = {"indices": words, "values": [1.0] * len(words)}
    answer = http.post(
        f"/collections/{NAME}/points/query/batch",
        json={
            "searches": [
                {"filter": chosen, "query": vector, "using": "dense", "limit": amount},
                {"filter": chosen, "query": sparse, "using": "words", "limit": amount},
            ]
        },
    )
    answer.raise_for_status()
    found = json.loads(answer.content)["result"]
    return [[point["id"] for point in one["points"]] for one in found]


def search(
    connection: psycopg.Connection, query: tuple[list[float], list[int]], gone: list[int]
) -> tuple[float, int, int]:
    """검색 하나. (걸린 밀리초, 물은 횟수, 마지막에 받은 수)를 낸다."""
    began, amount, asked, seen = time.perf_counter(), WANTED, 0, set[str]()
    while True:
        sides = ask(*query, amount, gone)
        asked += 1
        ids = list({one for side in sides for one in side})
        there = {row[0] for row in connection.execute(CONFIRM, (ids, GROUP)).fetchall()}
        dropped = set(ids) - there
        enough = all(
            sum(one in there for one in side) >= WANTED or len(side) < amount for side in sides
        )
        if dropped <= seen and enough:
            return (time.perf_counter() - began) * 1000, asked, amount
        seen |= dropped
        if not enough:
            amount *= WIDER


def queries() -> list[tuple[list[float], list[int]]]:
    rng = np.random.default_rng(5)
    words = zipf(rng, (QUERIES, QUERY_WORDS))
    return [
        (vector.tolist(), sorted({int(word) for word in mine}))
        for vector, mine in zip(vectors("query")[:QUERIES], words, strict=True)
    ]


def summary(label: str, found: list[tuple[float, int, int]], took: float) -> None:
    times = sorted(one[0] for one in found)
    late = times[max(0, round(len(times) * 0.95) - 1)]
    print(
        f"{label}: 가운데값 {statistics.median(times):,.0f}ms,"
        f" 95번째 백분위수 {late:,.0f}ms, 가장 느린 것 {times[-1]:,.0f}ms,"
        f" 물은 횟수 {statistics.median(one[1] for one in found):.0f}번,"
        f" 마지막에 받은 수 {statistics.median(one[2] for one in found):,.0f}개"
        f" (n={len(found)}, 초당 {len(found) / took:.1f}건)",
        flush=True,
    )


def run(label: str, gone: list[int], people: int = 1, each: int = QUERIES) -> None:
    asked = queries()

    def one_person(turn: int) -> list[tuple[float, int, int]]:
        with psycopg.connect(DATABASE, autocommit=True) as connection:
            mine = [asked[(turn * 5 + at) % QUERIES] for at in range(each)]
            return [search(connection, query, gone) for query in mine]

    began = time.perf_counter()
    with ThreadPoolExecutor(people) as pool:
        found = [one for part in pool.map(one_person, range(people)) for one in part]
    summary(f"{label}, 동시 {people}명", found, time.perf_counter() - began)


def main() -> None:
    match sys.argv[1]:
        case "fill":
            fill()
        case "plain":
            for people in (1, 8):
                run("벡터 색인을 짓기 전", [], people)
            build_index()
            for people in (1, 8):
                run("벡터 색인을 지은 뒤", [], people)
        case "deleted":
            for last in range(len(SHARES) - 1):
                with psycopg.connect(DATABASE, autocommit=True) as connection:
                    connection.execute(
                        "UPDATE sources SET deleted_at = CASE WHEN id <= %s THEN now() END", (last,)
                    )
                left = round(CHUNKS * (1 - sum(SHARES[: last + 1])))
                # 100개만 남은 때는 검색 하나가 몇 초라 질의 여덟 개만 잰다.
                run(f"남은 조각 {left:,}개, 늘려 찾기", [], each=8 if left < 1_000 else QUERIES)
                if left == 2_000:
                    run(f"남은 조각 {left:,}개, 늘려 찾기", [], people=8, each=8)
                run(f"남은 조각 {left:,}개, 원천으로 거르기", list(range(last + 1)))
        case other:
            raise SystemExit(f"모르는 명령: {other}")


if __name__ == "__main__":
    main()
