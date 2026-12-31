"""볼 수 있는 조각만 묻는 벡터 검색이, 정확히 가까운 조각을 얼마나 빠뜨리는지 진짜 한국어 벡터로
잰다.

`target-condition` 프로브의 벡터는 평가 세트의 조각 2,193개를 불려 만든 것이라 비슷한 것이 수십
개씩 뭉쳐 있다. 그런 자료에서는 벡터 색인이 원래도 잘 빠뜨린다. 여기서는 한국어 위키백과의 문단을
사람이 쓴 그대로 임베딩한 공개 자료를 쓴다(1,024차원. 이 제품의 임베딩 모델이 만든 것은 아니다).

볼 수 있는 조각이 흩어진 모양 넷을 본다. 이름 하나가 거느린 조각은 적은데 그런 이름을 여럿 가진
요청자가 보는 조각은 많은 때가 어렵다. Qdrant는 이름마다 벡터 색인에 이음을 더 짓지만, 이름 하나의
조각이 적으면 짓지 않는다.

- 그룹 100개에 문서를 아무렇게나 나눔(`random`)
- 그룹 100개를 주제가 가까운 것끼리 나눔(`topic`)
- 문서마다 부서 1,000개 가운데 셋을 대상으로 붙임(`targets`)
- 문서마다 부서 100개 가운데 셋을 대상으로 붙이되, 주제가 가까운 부서만 붙임(`near`)

견주는 설정은 넷이다. 이름마다 이음을 더 지을지(`links`가 기본, `plain`이 짓지 않음), 색인을 만들 때
정하는 `full_scan_threshold`(거르고 남을 조각이 이보다 적으면 벡터 색인을 쓰지 않고 남은 것을 모두
견준다. 단위는 KB이고 1,024차원 벡터 하나가 4KB다), 물을 때 켜는 `acorn`(걸러져 끊긴 이음을 한 칸 더
건너가 본다. 남을 조각이 40%보다 많으면 Qdrant가 쓰지 않고, `acorn(늘)`은 그 한도를 없앤 것이다),
물을 때 켜는 `exact`(언제나 모두 견준다).

쓰는 법: 먼저 자료를 받아 둔다.
  https://huggingface.co/datasets/CohereLabs/wikipedia-2023-11-embed-multilingual-v3 의
  `ko/0000.parquet`. 커밋은 ade45fb52bd549f5e8c065636fe4160a43c2af36이고 sha256은
  b38f748ca791961f002fae2385486eb059743e77c5488220292d1f6ef3c2c291이다.
  uv run --with pyarrow python filter_recall.py fill <받은 파일>
  uv run python filter_recall.py measure <full_scan_threshold(KB)> <links | plain>
환경 변수: PROBE_QDRANT_URL, PROBE_VECTORS(fill이 벡터를 적고 measure가 읽는 .npz의 경로)
"""

import json
import multiprocessing
import os
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import numpy as np

QDRANT = os.environ["PROBE_QDRANT_URL"]
VECTORS = Path(os.environ["PROBE_VECTORS"])
NAME, ROWS, QUERIES, WANTED, FILLERS = "filter_recall", 100_000, 100, 50, 4
CHUNKS = ROWS - QUERIES  # 질의로 쓸 문단 100개는 넣지 않고 빼 둔다
GROUPS, DEPARTMENTS, PER_DOCUMENT = 100, 1_000, 3
FIELDS = ("random", "topic", "targets", "near")
# 답을 압축해 받으면 답이 1.4KB에서 5.2KB일 때 42ms가 더 걸린다(`answer-delay` 프로브). 그 시간이
# 섞이지 않게 압축하지 말라고 한다.
PLAIN = {"accept-encoding": "identity"}
http = httpx.Client(base_url=QDRANT, trust_env=False, timeout=300, headers=PLAIN)


def normalized(vectors: np.ndarray) -> np.ndarray:
    return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


def read_file(path: str) -> tuple[np.ndarray, np.ndarray]:
    """파일의 벡터와, 조각마다의 문서 번호(위키백과 문서의 제목이 같으면 같은 문서)."""
    import pyarrow.parquet as parquet

    table = parquet.read_table(path, columns=["title", "emb"]).slice(0, ROWS)
    flat = table["emb"].combine_chunks().values.to_numpy(zero_copy_only=False)
    vectors = normalized(flat.reshape(table.num_rows, -1).astype(np.float32))
    _, documents = np.unique(np.array(table["title"].to_pylist()), return_inverse=True)
    print(f"파일에서 읽은 조각 {table.num_rows:,}개, 벡터 {vectors.shape[1]:,}차원", flush=True)
    return vectors, documents


def assign(vectors: np.ndarray, documents: np.ndarray) -> dict[str, np.ndarray]:
    """조각마다의 이름. 같은 문서의 조각은 같은 이름을 받는다. 값은 (조각 수, 이름 수) 모양이다."""
    rng = np.random.default_rng(7)
    amount = int(documents.max()) + 1
    first = np.zeros(amount, dtype=np.int64)
    first[documents[::-1]] = np.arange(len(documents))[::-1]
    centers = vectors[rng.choice(len(vectors), GROUPS, replace=False)]
    order = np.argsort(-(vectors[first] @ centers.T), axis=1)
    by_document = {
        "random": rng.integers(0, GROUPS, (amount, 1)),
        "topic": order[:, :1],
        "targets": np.array(
            [rng.choice(DEPARTMENTS, PER_DOCUMENT, replace=False) for _ in range(amount)]
        ),
        "near": order[:, :PER_DOCUMENT],
    }
    return {field: names[documents] for field, names in by_document.items()}


def put_points(part: int, vectors: np.ndarray, names: dict[str, np.ndarray]) -> None:
    mine = httpx.Client(base_url=QDRANT, trust_env=False, timeout=300)
    for start in range(0, len(vectors), 500):
        points = [
            {
                "id": part + (start + at) * FILLERS,
                "vector": {"dense": [round(float(x), 6) for x in vector]},
                "payload": {field: names[field][start + at].tolist() for field in FIELDS},
            }
            for at, vector in enumerate(vectors[start : start + 500])
        ]
        mine.put(
            f"/collections/{NAME}/points", params={"wait": "true"}, json={"points": points}
        ).raise_for_status()


def fill(path: str) -> None:
    vectors, documents = read_file(path)
    asked = np.zeros(ROWS, dtype=bool)
    asked[np.random.default_rng(3).choice(ROWS, QUERIES, replace=False)] = True
    queries, vectors, documents = vectors[asked], vectors[~asked], documents[~asked]
    _, documents = np.unique(documents, return_inverse=True)
    names = assign(vectors, documents)
    np.savez(VECTORS, queries=queries, vectors=vectors, **names)
    print("Qdrant", http.get("/").json()["version"], f"문서 {len(np.unique(documents)):,}건")
    http.delete(f"/collections/{NAME}")
    http.put(
        f"/collections/{NAME}",
        json={
            "vectors": {"dense": {"size": vectors.shape[1], "distance": "Cosine"}},
            "optimizers_config": {"indexing_threshold": 0},
        },
    ).raise_for_status()
    parts = [
        (part, vectors[part::FILLERS], {one: names[one][part::FILLERS] for one in FIELDS})
        for part in range(FILLERS)
    ]
    with multiprocessing.Pool(FILLERS) as pool:
        pool.starmap(put_points, parts)
    print(f"조각 {CHUNKS:,}개를 넣음", flush=True)


def build(threshold: int, links: str) -> None:
    """이름 칸의 찾기 색인을 새로 만들고 벡터 색인을 새로 짓는다. 벡터 색인은 설정이 하나라도
    달라져야 다시 지어지므로 `ef_construct`를 하나씩 올린다."""
    for field in FIELDS:
        there = f"/collections/{NAME}/index/{field}"
        http.delete(there, params={"wait": "true"}).raise_for_status()
        kind = {"type": "integer", "lookup": True, "range": False, "enable_hnsw": links == "links"}
        http.put(
            f"/collections/{NAME}/index",
            params={"wait": "true"},
            json={"field_name": field, "field_schema": kind},
        ).raise_for_status()
    now = http.get(f"/collections/{NAME}").raise_for_status().json()["result"]["config"]
    began = time.perf_counter()
    http.patch(
        f"/collections/{NAME}",
        json={
            "optimizers_config": {"indexing_threshold": 10_000},
            "hnsw_config": {
                "full_scan_threshold": threshold,
                "ef_construct": now["hnsw_config"]["ef_construct"] + 1,
            },
        },
    ).raise_for_status()
    quiet = 0
    while quiet < 3:
        time.sleep(1)
        info = http.get(f"/collections/{NAME}").raise_for_status().json()["result"]
        quiet = quiet + 1 if info["status"] == "green" else 0
    print(
        f"full_scan_threshold {threshold:,}KB(벡터 {threshold // 4:,}개), 이름마다의 이음"
        f" {'지음(기본)' if links == 'links' else '짓지 않음'}: 색인을 짓는 데"
        f" {time.perf_counter() - began:.0f}초, 색인된 벡터 {info['indexed_vectors_count']:,}개",
        flush=True,
    )


def ask(vector: np.ndarray, condition: object, params: dict[str, object]) -> list[int]:
    answer = http.post(
        f"/collections/{NAME}/points/query",
        json={
            "query": [round(float(x), 6) for x in vector],
            "using": "dense",
            "limit": WANTED,
            "filter": condition,
            "params": params,
        },
    )
    answer.raise_for_status()
    return [point["id"] for point in json.loads(answer.content)["result"]["points"]]


PARAMS: dict[str, dict[str, object]] = {
    "기본": {},
    "acorn": {"acorn": {"enable": True}},
    "acorn(늘)": {"acorn": {"enable": True, "max_selectivity": 1.0}},
    "exact": {"exact": True},
}


def cases() -> list[tuple[str, str, list[int]]]:
    """(설명, 칸, 요청자가 가진 이름)."""
    rng = np.random.default_rng(9)
    chosen = []
    for field, label, amounts, of in (
        ("random", "그룹을 아무렇게나 나눔, 볼 수 있는 그룹", (1, 5, 10, 30), GROUPS),
        ("topic", "그룹을 주제로 나눔, 볼 수 있는 그룹", (1, 5, 10, 30), GROUPS),
        (
            "targets",
            "문서마다 부서 1,000개 가운데 셋, 요청자의 부서",
            (1, 10, 30, 100),
            DEPARTMENTS,
        ),
        ("near", "문서마다 주제가 가까운 부서 셋, 요청자의 부서", (1, 3, 10, 30), GROUPS),
    ):
        for amount in amounts:
            chosen.append(
                (f"{label} {amount}개", field, rng.choice(of, amount, replace=False).tolist())
            )
    # 조건은 있는데 거를 것이 없는 때. 그룹을 좁히지 않은 설치의 검색이 모두 이렇다.
    everything = list(range(GROUPS))
    chosen.append(("그룹을 아무렇게나 나눔, 볼 수 있는 그룹 100개(모두)", "random", everything))
    return chosen


def measure(threshold: int, links: str) -> None:
    build(threshold, links)
    whole = (threshold, links) == (10_000, "links")
    chosen = PARAMS if whole else {label: PARAMS[label] for label in ("기본", "acorn(늘)")}
    loaded = np.load(VECTORS)
    queries, vectors = loaded["queries"], loaded["vectors"]
    scores = queries @ vectors.T
    for label, params in chosen.items():
        report("거르지 않음", None, np.ones(CHUNKS, dtype=bool), queries, scores, label, params)
    for text, field, mine in cases():
        seen = np.isin(loaded[field], mine).any(axis=1)
        condition = {"must": [{"key": field, "match": {"any": mine}}]}
        for label, params in chosen.items():
            report(text, condition, seen, queries, scores, label, params)


def report(
    text: str,
    condition: object,
    seen: np.ndarray,
    queries: np.ndarray,
    scores: np.ndarray,
    label: str,
    params: dict[str, object],
) -> None:
    allowed = np.where(seen[None, :], scores, -9)
    right = [set(np.argpartition(-row, WANTED)[:WANTED].tolist()) for row in allowed]
    for query in queries[:10]:
        ask(query, condition, params)

    def one(at: int) -> tuple[float, int, float]:
        began = time.perf_counter()
        found = ask(queries[at], condition, params)
        took = (time.perf_counter() - began) * 1000
        return took, len(found), len(right[at] & set(found)) / WANTED

    alone = [one(at) for at in range(QUERIES)]
    with ThreadPoolExecutor(8) as pool:
        together = list(pool.map(one, [at % QUERIES for at in range(QUERIES * 2)]))
    print(
        f"  {text} (조각 {int(seen.sum()):,}개), {label}: 맞힌 비율 평균"
        f" {statistics.mean(one[2] for one in alone):.3f},"
        f" 가장 낮은 질의 {min(one[2] for one in alone):.2f},"
        f" 받은 조각이 가장 적은 때 {min(one[1] for one in alone)}개,"
        f" 한 명 가운데값 {statistics.median(one[0] for one in alone):.1f}ms,"
        f" 여덟 명 가운데값 {statistics.median(one[0] for one in together):.1f}ms",
        flush=True,
    )


def main() -> None:
    match sys.argv[1:]:
        case ["fill", path]:
            fill(path)
        case ["measure", threshold, "links" | "plain" as links]:
            measure(int(threshold), links)
        case other:
            raise SystemExit(f"모르는 명령: {other}")


if __name__ == "__main__":
    main()
