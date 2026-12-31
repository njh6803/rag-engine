"""문서마다 붙은 볼 수 있는 대상으로 검색을 거를 때, 후보가 모자라지 않는지와 얼마나 걸리는지 잰다.

두 방법을 견준다.

- 늘려 찾기: 검색 사본(Qdrant)에는 그룹 조건만 묻고, 대상은 받은 조각을 조각 표에서 확인할 때만
  본다. 모자라면 받는 수를 네 배씩 늘려 다시 묻는다(ADR 0046의 규칙).
- 대상으로 거르기: 사본에 문서의 대상을 번호(정수)로 함께 두고, 요청자가 가진 이름의 번호 가운데
  하나라도 든 조각만 묻는다. 번호는 소금(salt)을 넣은 HMAC-SHA256의 앞 8바이트다. 부호가 있는
  64비트 정수라 JSON을 지나며 값이 바뀌지 않는지도 이 견줌으로 드러난다(바뀌면 하나도 안 맞는다).

자료는 문서 5,000건, 조각 100,000개다. 문서를 다섯 무리로 나누고(조각의 50, 40, 8, 1.9, 0.1%)
무리의 이름을 대상으로 붙인다. 앞 무리의 이름을 빼 가며 물으면 볼 수 있는 조각이 50,000개, 10,000개,
2,000개, 100개가 된다. 문서마다 붙은 이름이 3개일 때(`few`)와 100개일 때(`many`)를 함께 담고, 대상이
하나도 없는 문서의 값 0만 든 칸(`open`)도 둔다.

Qdrant는 찾기 색인을 만든 칸의 값마다 벡터 색인에 이음을 더 짓는다(기본). 짓지 않게 하는
설정(`enable_hnsw`를 거짓으로)도 견준다. 벡터 색인을 다시 짓게 하려고 `ef_construct`를 회차마다 1씩
바꾼다(101~104).

쓰는 법: fill을 먼저 한 번. 이어서 `build few links`, `build few plain`, `build many plain`,
`build many links` 가운데 하나와 그 회차의 `measure few`나 `measure many`. `confirm`은 fill 뒤 아무
때나.
환경 변수: PROBE_DATABASE_URL(빈 데이터베이스), PROBE_QDRANT_URL, PROBE_QDRANT_CONTAINER(다시 띄우고
메모리를 읽을 컨테이너의 이름)
"""

import hashlib
import hmac
import json
import multiprocessing
import os
import random
import statistics
import subprocess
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
CONTAINER = os.environ["PROBE_QDRANT_CONTAINER"]
RECORDS = Path("evals/public-docs/records")
NAME, CHUNKS, PER_DOCUMENT, WANTED, WIDER = "target_condition", 100_000, 20, 50, 4
VOCABULARY, WORDS, QUERY_WORDS, QUERIES, FILLERS = 20_000, 60, 6, 40, 4
GROUP = uuid.UUID(int=1)
SALT = bytes(range(32))
NO_TARGETS = 0
SHARES = (0.5, 0.4, 0.08, 0.019, 0.001)
EVERYONE = [f"무리 {rank}" for rank in range(len(SHARES))]
POOL = 2_000  # 문서에 함께 붙는 남의 이름이 나오는 곳
BUILDS = {("few", "links"): 101, ("few", "plain"): 102, ("many", "plain"): 103}
BUILDS[("many", "links")] = 104
http = httpx.Client(base_url=QDRANT, trust_env=False, timeout=300)
SCHEMA = """
DROP TABLE IF EXISTS chunks, documents;
CREATE TABLE documents (id uuid PRIMARY KEY, few text[] NOT NULL, many text[] NOT NULL);
CREATE TABLE chunks (id uuid PRIMARY KEY, document_id uuid NOT NULL REFERENCES documents,
  group_id uuid NOT NULL, few text[] NOT NULL, many text[] NOT NULL, text text NOT NULL);
"""


def number(name: str) -> int:
    """대상 이름 하나의 번호. 부호 있는 64비트 정수이고 0은 대상이 없다는 뜻으로 비워 둔다."""
    digest = hmac.new(SALT, b"group\0" + name.encode(), hashlib.sha256).digest()
    return int.from_bytes(digest[:8], "big", signed=True) or 1


def vectors(name: str) -> np.ndarray:
    loaded = np.fromfile(RECORDS / f"{name}-embeddings.f32", dtype=np.float32).reshape(-1, 1024)
    return loaded / np.linalg.norm(loaded, axis=1, keepdims=True)


def zipf(rng: np.random.Generator, size: tuple[int, int]) -> np.ndarray:
    weight = 1 / (np.arange(VOCABULARY) + 10)
    return rng.choice(VOCABULARY, size=size, p=weight / weight.sum())


def names_of(rank: int, amount: int, rng: random.Random) -> list[str]:
    """문서의 대상. 무리의 이름 하나와, 아무 요청자도 갖지 않은 남의 이름이다."""
    return [EVERYONE[rank], *(f"남의 부서 {at}" for at in rng.sample(range(POOL), amount - 1))]


def put_points(part: int, chunks: list[tuple[uuid.UUID, list[int], list[int]]]) -> None:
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
        for (one, few, many), vector, picked in zip(batch, mixed, words, strict=True):
            numbers, counts = np.unique(picked, return_counts=True)
            sparse = {"indices": numbers.tolist(), "values": counts.tolist()}
            dense = [round(float(x), 5) for x in vector]
            payload = {"group": str(GROUP), "few": few, "many": many, "open": [NO_TARGETS]}
            points.append(
                {"id": str(one), "vector": {"dense": dense, "words": sparse}, "payload": payload}
            )
        mine.put(
            f"/collections/{NAME}/points", params={"wait": "true"}, json={"points": points}
        ).raise_for_status()


def fill() -> None:
    rng, picker = np.random.default_rng(11), random.Random(12)
    documents = [uuid.uuid4() for _ in range(CHUNKS // PER_DOCUMENT)]
    edges = np.cumsum([0, *SHARES]) * len(documents)
    ranks = np.searchsorted(edges, np.arange(len(documents)), side="right") - 1
    rank_of = [int(ranks[at]) for at in rng.permutation(len(documents))]
    few = [names_of(rank, 3, picker) for rank in rank_of]
    many = [names_of(rank, 100, picker) for rank in rank_of]
    chunks = [(uuid.uuid4(), at) for at in range(len(documents)) for _ in range(PER_DOCUMENT)]
    with psycopg.connect(DATABASE, autocommit=True) as connection:
        print(connection.execute("SELECT version()").fetchall()[0][0].split(" on ")[0])
        connection.execute(SCHEMA)
        with connection.cursor().copy("COPY documents FROM STDIN") as copy:
            for row in zip(documents, few, many, strict=True):
                copy.write_row(row)
        with connection.cursor().copy("COPY chunks FROM STDIN") as copy:
            for one, at in chunks:
                text = uuid.uuid4().hex * 30
                copy.write_row((one, documents[at], GROUP, few[at], many[at], text))
        connection.execute("VACUUM ANALYZE")
    print("Qdrant", http.get("/").json()["version"])
    http.delete(f"/collections/{NAME}")
    http.put(
        f"/collections/{NAME}",
        json={
            "vectors": {"dense": {"size": 1024, "distance": "Cosine"}},
            "sparse_vectors": {"words": {"modifier": "idf"}},
            "optimizers_config": {"indexing_threshold": 0},
        },
    ).raise_for_status()
    make_index("group", "keyword")
    numbered = [
        ([number(name) for name in one], [number(name) for name in other])
        for one, other in zip(few, many, strict=True)
    ]
    labelled = [(one, *numbered[at]) for one, at in chunks]
    with multiprocessing.Pool(FILLERS) as pool:
        pool.starmap(put_points, [(part, labelled[part::FILLERS]) for part in range(FILLERS)])
    print(f"조각 {CHUNKS:,}개를 넣음", flush=True)


def make_index(field: str, schema: object) -> None:
    http.put(
        f"/collections/{NAME}/index",
        params={"wait": "true"},
        json={"field_name": field, "field_schema": schema},
    ).raise_for_status()


def build(field: str, links: str) -> None:
    """대상 칸의 찾기 색인을 만들고 벡터 색인을 새로 지은 뒤, 다시 띄워 메모리를 읽는다."""
    for old in ("few", "many", "open"):
        http.delete(f"/collections/{NAME}/index/{old}", params={"wait": "true"}).raise_for_status()
    kind = {"type": "integer", "lookup": True, "range": False, "enable_hnsw": links == "links"}
    for new in (field, "open") if field == "few" else (field,):
        make_index(new, kind)
    began = time.perf_counter()
    http.patch(
        f"/collections/{NAME}",
        json={
            "optimizers_config": {"indexing_threshold": 10_000},
            "hnsw_config": {"ef_construct": BUILDS[field, links]},
        },
    ).raise_for_status()
    quiet = 0
    while quiet < 3:
        time.sleep(1)
        info = http.get(f"/collections/{NAME}").raise_for_status().json()["result"]
        quiet = quiet + 1 if info["status"] == "green" else 0
    took = time.perf_counter() - began
    subprocess.run(["docker", "restart", CONTAINER], check=True, capture_output=True)
    while True:
        time.sleep(1)
        try:
            if http.get("/readyz").is_success and http.get(f"/collections/{NAME}").is_success:
                break
        except httpx.TransportError:
            continue
    time.sleep(3)
    asked = ["docker", "stats", "--no-stream", "--format", "{{.MemUsage}}", CONTAINER]
    memory = subprocess.run(asked, check=True, capture_output=True, text=True).stdout.strip()
    print(
        f"문서마다 대상 {3 if field == 'few' else 100}개, 값마다의 이음"
        f" {'지음(기본)' if links == 'links' else '짓지 않음'}: 벡터 색인을 짓는 데 {took:.0f}초,"
        f" 색인된 벡터 {info['indexed_vectors_count']:,}개, 다시 띄운 뒤 메모리 {memory}",
        flush=True,
    )


CONFIRM = """
SELECT f.id::text, c.text FROM unnest(%(ids)s::uuid[]) AS f(id)
JOIN LATERAL (SELECT c.* FROM chunks c WHERE c.id = f.id AND c.group_id = %(group)s OFFSET 0) c
  ON true
JOIN documents d ON d.id = c.document_id
WHERE d.few && %(names)s::text[] AND c.few && %(names)s::text[]
"""


def ask(
    query: tuple[list[float], list[int]],
    amount: int,
    condition: dict[str, object] | None,
    *,
    exact: bool = False,
) -> list[list[str]]:
    must: list[dict[str, object]] = [{"key": "group", "match": {"any": [str(GROUP)]}}]
    if condition is not None:
        must.append(condition)
    vector, words = query
    chosen = {"filter": {"must": must}, "limit": amount}
    sparse = {"indices": words, "values": [1.0] * len(words)}
    answer = http.post(
        f"/collections/{NAME}/points/query/batch",
        json={
            "searches": [
                {**chosen, "query": vector, "using": "dense", "params": {"exact": exact}},
                {**chosen, "query": sparse, "using": "words"},
            ]
        },
    )
    answer.raise_for_status()
    found = json.loads(answer.content)["result"]
    return [[point["id"] for point in one["points"]] for one in found]


def search(
    connection: psycopg.Connection,
    query: tuple[list[float], list[int]],
    names: list[str],
    condition: dict[str, object] | None,
) -> tuple[float, int, int]:
    """검색 하나. (걸린 밀리초, 물은 횟수, 확인을 지난 벡터 후보의 수)를 낸다."""
    began, amount, asked, seen = time.perf_counter(), WANTED, 0, set[str]()
    while True:
        sides = ask(query, amount, condition)
        asked += 1
        ids = list({one for side in sides for one in side})
        given = {"ids": ids, "group": GROUP, "names": names}
        there = {row[0] for row in connection.execute(CONFIRM, given).fetchall()}
        dropped = set(ids) - there
        enough = all(
            sum(one in there for one in side) >= WANTED or len(side) < amount for side in sides
        )
        if dropped <= seen and enough:
            kept = min(WANTED, sum(one in there for one in sides[0]))
            return (time.perf_counter() - began) * 1000, asked, kept
        seen |= dropped
        if not enough:
            amount *= WIDER


def queries() -> list[tuple[list[float], list[int]]]:
    words = zipf(np.random.default_rng(5), (QUERIES, QUERY_WORDS))
    return [
        (vector.tolist(), sorted({int(word) for word in mine}))
        for vector, mine in zip(vectors("query")[:QUERIES], words, strict=True)
    ]


def run(
    label: str,
    names: list[str],
    condition: dict[str, object] | None,
    people: int = 1,
    each: int = QUERIES,
) -> None:
    asked = queries()

    def one_person(turn: int) -> list[tuple[float, int, int]]:
        with psycopg.connect(DATABASE, autocommit=True) as connection:
            mine = [asked[(turn * 5 + at) % QUERIES] for at in range(each)]
            return [search(connection, query, names, condition) for query in mine]

    with ThreadPoolExecutor(people) as pool:
        found = [one for part in pool.map(one_person, range(people)) for one in part]
    times = sorted(one[0] for one in found)
    late = times[max(0, round(len(times) * 0.95) - 1)]
    print(
        f"  {label}, 동시 {people}명: 가운데값 {statistics.median(times):,.0f}ms,"
        f" 95번째 백분위수 {late:,.0f}ms, 가장 느린 것 {times[-1]:,.0f}ms,"
        f" 물은 횟수 가운데값 {statistics.median(one[1] for one in found):.0f}번,"
        f" 벡터 후보가 가장 적은 때 {min(one[2] for one in found)}개 (n={len(found)})",
        flush=True,
    )


def by_number(field: str, names: list[str]) -> dict[str, object]:
    return {"key": field, "match": {"any": [NO_TARGETS, *(number(name) for name in names)]}}


def recall(condition: dict[str, object] | None) -> str:
    """벡터 후보 50개가, 조각 모두와 견줘 뽑은 50개와 얼마나 같은지."""
    shares = []
    for query in queries():
        near = set(ask(query, WANTED, condition)[0])
        right = set(ask(query, WANTED, condition, exact=True)[0])
        shares.append(len(near & right) / len(right))
    return f"평균 {statistics.mean(shares):.3f}, 가장 낮은 질의 {min(shares):.2f}"


def measure(field: str) -> None:
    run("재지 않는 첫 바퀴", EVERYONE, by_number(field, EVERYONE))
    if field == "few":
        nobody = {"key": "open", "match": {"any": [NO_TARGETS]}}
        run("모두 볼 수 있을 때, 그룹 조건만", EVERYONE, None)
        print(f"    정확한 후보와 겹치는 비율: {recall(None)}")
        run("모두 볼 수 있을 때, 대상이 없는 문서(값 0)만 묻는 조건을 더함", EVERYONE, nobody)
        print(f"    정확한 후보와 겹치는 비율: {recall(nobody)}")
    for first in range(1, len(SHARES)):
        left = round(CHUNKS * sum(SHARES[first:]))
        names, label = EVERYONE[first:], f"볼 수 있는 조각 {left:,}개"
        if field == "few":
            run(f"{label}, 늘려 찾기", names, None, each=8 if left < 1_000 else QUERIES)
            run(f"{label}, 대상으로 거르기", names, by_number(field, names), people=8)
        run(f"{label}, 대상으로 거르기", names, by_number(field, names))
        print(f"    정확한 후보와 겹치는 비율: {recall(by_number(field, names))}", flush=True)
    for amount in (10, 100, 1_000) if field == "few" else ():
        for first in (1, 3):
            left = round(CHUNKS * sum(SHARES[first:]))
            names = EVERYONE[first:]
            names = [*names, *(f"없는 부서 {at}" for at in range(amount - len(names)))]
            label = f"볼 수 있는 조각 {left:,}개, 요청자의 접근 그룹 {len(names):,}개"
            run(f"{label}, 대상으로 거르기", names, by_number(field, names))


EACH = "EXISTS (SELECT 1 FROM unnest({column}) AS t(name) WHERE %s)"
# 조각 표에서 대상을 확인하는 SQL의 모양 넷. 배열끼리 겹치는지 보는 연산자, 문서의 이름을 하나씩
# 요청자의 목록에서 찾기, 요청자의 목록을 키로 둔 JSON에서 찾기, 표로 풀어 그 안에서 찾기다.
# 이름마다 찾기는 값을 모르고 짠 일반 계획(`generic`. 같은 문장을 여러 번 돌린 연결이 고를 수
# 있다)도 잰다.
SHAPES = (
    ("배열 겹침(&&)", "{column} && %(names)s::text[]", "custom"),
    ("이름마다 찾기(= ANY)", EACH % "t.name = ANY(%(names)s::text[])", "custom"),
    ("이름마다 찾기(= ANY), 일반 계획", EACH % "t.name = ANY(%(names)s::text[])", "generic"),
    ("키로 찾기(?), 일반 계획", EACH % "%(keys)s::jsonb ? t.name", "generic"),
    (
        "묶음에서 찾기(IN), 일반 계획",
        EACH % "t.name IN (SELECT unnest(%(names)s::text[]))",
        "generic",
    ),
)


def confirm() -> None:
    """검색 한 번이 확인하는 조각 100개와 400개에서, 대상을 문서와 조각 두 곳에서 보는 시간."""
    rng = random.Random(3)
    with psycopg.connect(DATABASE, autocommit=True) as connection:
        ids = [row[0] for row in connection.execute("SELECT id FROM chunks").fetchall()]
        for column in ("few", "many"):
            for amount in (5, 1_000):
                # 아무것도 맞지 않는 요청자라, 겹침을 끝까지 견줘야 하는 가장 비싼 때다.
                names = [f"없는 부서 {at}" for at in range(amount)]
                for shape, text, plan in SHAPES:
                    connection.execute(f"SET plan_cache_mode = force_{plan}_plan")
                    for size in (100, 400):
                        times = confirm_times(connection, rng, ids, size, names, text, column)
                        print(
                            f"문서마다 대상 {3 if column == 'few' else 100}개, 요청자의 접근 그룹"
                            f" {amount:,}개, 조각 {size}개, {shape}:"
                            f" 가운데값 {statistics.median(times):,.1f}ms,"
                            f" 가장 느린 것 {max(times):,.1f}ms (n={len(times)})",
                            flush=True,
                        )


def confirm_times(
    connection: psycopg.Connection,
    rng: random.Random,
    ids: list[uuid.UUID],
    size: int,
    names: list[str],
    shape: str,
    column: str,
) -> list[float]:
    asked = f"""
    SELECT c.id, {shape.format(column=f"d.{column}")} AND {shape.format(column=f"c.{column}")}
    FROM unnest(%(ids)s::uuid[]) AS f(id)
    JOIN chunks c ON c.id = f.id JOIN documents d ON d.id = c.document_id
    """
    times, keys = [], dict.fromkeys(names, 1)
    for _ in range(20):
        given = {"ids": rng.sample(ids, size), "names": names, "keys": json.dumps(keys)}
        began = time.perf_counter()
        connection.execute(asked, given, prepare=True).fetchall()
        times.append((time.perf_counter() - began) * 1000)
    return times


def main() -> None:
    match sys.argv[1:]:
        case ["fill"]:
            fill()
        case ["build", ("few" | "many") as field, ("links" | "plain") as links]:
            build(field, links)
        case ["measure", ("few" | "many") as field]:
            measure(field)
        case ["confirm"]:
            confirm()
        case other:
            raise SystemExit(f"모르는 명령: {other}")


if __name__ == "__main__":
    main()
