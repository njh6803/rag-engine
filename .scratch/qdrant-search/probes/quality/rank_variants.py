"""키워드 순위의 점수 함수만 바꾸면 합친 검색의 적중률이 어떻게 되는지 본다.

평가 세트를 진짜 토큰 경계로 색인한 데이터베이스(`rag_eval_real`)와 저장소에 기록된 실제 bge-m3
벡터를 쓴다. 먼저 지금 제품의 방식(벡터만, ts_rank_cd만, 둘의 RRF)이 저장소의 기준 보고서와 같은
적중률을 내는지 보고, 그다음 키워드 순위만 바꾼다. 근거 글귀가 통째로 든 조각을 맞은 것으로 센다.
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
from rag_engine.adapters.postgres.vector_index import _tsquery

EVALS = Path("evals/public-docs")
URL = "postgresql://rag:probe@127.0.0.1:55440/rag_eval_real"
SPACE = re.compile(r"\s+")
CANDIDATES = 50


def tight(text: str) -> str:
    return SPACE.sub("", text)


def lines(name: str) -> list[dict]:
    return [json.loads(line) for line in (EVALS / name).read_text().splitlines()]


def recorded(name: str) -> dict[str, np.ndarray]:
    keys = (EVALS / "records" / f"{name}.keys").read_text().split()
    values = np.fromfile(EVALS / "records" / f"{name}.f32", dtype="<f4").reshape(len(keys), -1)
    return dict(zip(keys, values, strict=True))


def fuse(*ranked: list[int], weights: tuple[float, ...] | None = None) -> list[int]:
    scores: dict[int, float] = defaultdict(float)
    for at, one in enumerate(ranked):
        weight = 1.0 if weights is None else weights[at]
        for place, position in enumerate(one, 1):
            scores[position] += weight / (60 + place)
    return sorted(scores, key=lambda position: (-scores[position], position))


def main() -> None:
    evidence = {row["id"]: row["evidence"] for row in lines("evidence.jsonl")}
    asked = recorded("query-embeddings")
    with psycopg.connect(URL, autocommit=True) as connection:
        rows = connection.execute(
            "SELECT c.id, d.key, c.text, c.updated_at, c.embedding::text"
            " FROM chunks c JOIN documents d ON d.id = c.document_id"
        ).fetchall()
        number = {row[0]: position for position, row in enumerate(rows)}
        texts = [tight(row[2]) for row in rows]
        matrix = np.array([json.loads(row[4]) for row in rows], dtype=np.float32)
        matrix /= np.linalg.norm(matrix, axis=1, keepdims=True)
        by_document = defaultdict(list)
        for position, row in enumerate(rows):
            by_document[row[1]].append(position)
        postings: dict[str, dict[int, int]] = defaultdict(dict)
        lengths = np.zeros(len(rows))
        for identifier, word, places in connection.execute(
            "SELECT c.id, u.lexeme, cardinality(u.positions) FROM chunks c, unnest(c.keywords) AS u"
        ).fetchall():
            postings[word][number[identifier]] = places
            lengths[number[identifier]] += places
        average = lengths.mean()
        print(f"조각 {len(rows)}개, 문서 {len(by_document)}개")

        def allowed(row: dict) -> np.ndarray:
            mask = np.ones(len(rows), dtype=bool)
            for name, value in (row.get("filter") or {}).items():
                if name == "updated_after":
                    limit = datetime.fromisoformat(value)
                    mask &= np.array([r[3] >= limit for r in rows])
                elif name == "updated_before":
                    limit = datetime.fromisoformat(value)
                    mask &= np.array([r[3] < limit for r in rows])
                else:
                    raise SystemExit(f"모르는 필터 {name}")
            return mask

        def by_vector(row: dict, mask: np.ndarray) -> list[int]:
            vector = asked[embedding_key("BAAI/bge-m3", row["query"])]
            scores = matrix @ (vector / np.linalg.norm(vector))
            scores[~mask] = -9
            return [int(i) for i in np.argsort(-scores)[:CANDIDATES] if scores[i] > -9]

        def by_ts_rank(
            row: dict, mask: np.ndarray, score="ts_rank_cd(c.keywords, q.query)", cut=1.0
        ) -> list[int]:
            words = list(dict.fromkeys(tokenize_keywords(row["query"])))
            if not words:
                return []
            rare = [w for w in words if len(postings.get(w, {})) <= cut * len(rows)] or words
            found = connection.execute(
                "SELECT c.id FROM chunks c, to_tsquery('simple', %s) AS q(query),"
                " to_tsquery('simple', %s) AS r(query)"
                " WHERE c.keywords @@ r.query AND c.id = ANY(%s) ORDER BY "
                + score
                + " DESC, c.id LIMIT 50",
                (_tsquery(words), _tsquery(rare), [rows[i][0] for i in np.flatnonzero(mask)]),
            ).fetchall()
            return [number[one[0]] for one in found]

        def by_bm25(row: dict, mask: np.ndarray) -> list[int]:
            scores: Counter[int] = Counter()
            for word in dict.fromkeys(tokenize_keywords(row["query"])):
                holders = postings.get(word, {})
                weight = math.log(1 + (len(rows) - len(holders) + 0.5) / (len(holders) + 0.5))
                for position, count in holders.items():
                    if mask[position]:
                        scores[position] += (
                            weight
                            * count
                            * 2.2
                            / (count + 1.2 * (0.25 + 0.75 * lengths[position] / average))
                        )
            return [position for position, _ in scores.most_common(CANDIDATES)]

        baseline = json.loads((EVALS / "baseline-fast.json").read_text())["rows"]
        recorded_rows = {(r["query_list"], r["stage"]): r for r in baseline}
        for name in ("human", "keyword"):
            hits = defaultdict(lambda: [0, 0, 0, 0.0])
            total = 0
            gained = lost = 0
            versus_vector = [0, 0]
            for row in lines(f"queries-{name}.jsonl"):
                right = {
                    position
                    for item in evidence[row["evidence_id"]]
                    if item["kind"] == "passage"
                    for position in by_document[item["document"]]
                    if tight(item["passage"]) in texts[position]
                }
                total += 1
                mask = allowed(row)
                vector, now, better = (
                    by_vector(row, mask),
                    by_ts_rank(row, mask),
                    by_bm25(row, mask),
                )
                ways = {
                    "벡터만": vector,
                    "키워드만, 지금(ts_rank_cd)": now,
                    "합침, 지금 제품": fuse(vector, now),
                    "키워드만, BM25": better,
                    "합침, BM25": fuse(vector, better),
                }
                for label, score, cut in (
                    ("ts_rank로 바꿈", "ts_rank(c.keywords, q.query)", 1.0),
                    ("ts_rank + 길이 보정(1)", "ts_rank(c.keywords, q.query, 1)", 1.0),
                    ("ts_rank + 10% 조건", "ts_rank(c.keywords, q.query)", 0.10),
                    ("ts_rank_cd + 길이 보정(1)", "ts_rank_cd(c.keywords, q.query, 1)", 1.0),
                ):
                    other = by_ts_rank(row, mask, score, cut)
                    ways[f"키워드만, {label}"] = other
                    ways[f"합침, {label}"] = fuse(vector, other)
                place_of = {}
                for way, ranked in ways.items():
                    place = next(
                        (at for at, position in enumerate(ranked, 1) if position in right), None
                    )
                    place_of[way] = place or 999
                    hits[way][0] += place == 1
                    hits[way][1] += place is not None and place <= 5
                    hits[way][2] += place is not None and place <= 10
                    hits[way][3] += 1 / place if place else 0
                gained += place_of["합침, BM25"] <= 5 < place_of["합침, 지금 제품"]
                lost += place_of["합침, 지금 제품"] <= 5 < place_of["합침, BM25"]
                versus_vector[0] += place_of["합침, BM25"] <= 5 < place_of["벡터만"]
                versus_vector[1] += place_of["벡터만"] <= 5 < place_of["합침, BM25"]
            print(f"\n질의 목록 {name}: {total}개")
            for stage, way in (
                ("vector", "벡터만"),
                ("keyword", "키워드만, 지금(ts_rank_cd)"),
                ("fused", "합침, 지금 제품"),
            ):
                r = recorded_rows[(name, stage)]
                print(
                    f"  [저장소 기준 보고서] {way}: 상위 1 {r['hit_at_1']:.1%},"
                    f" 상위 5 {r['hit_at_5']:.1%}, 상위 10 {r['hit_at_10']:.1%}, MRR {r['mrr']:.3f}"
                )
            for way, (one, five, ten, reciprocal) in hits.items():
                print(
                    f"  {way}: 상위 1 {one / total:.1%}, 상위 5 {five / total:.1%},"
                    f" 상위 10 {ten / total:.1%}, MRR {reciprocal / total:.3f}"
                )
            print(
                f"  상위 5 기준, 합침에서 BM25로 바꾸면 새로 맞힌 질문 {gained}개,"
                f" 놓친 질문 {lost}개"
            )
            print(
                f"  상위 5 기준, 벡터만과 견주면 BM25 합침이 새로 맞힌 질문 {versus_vector[0]}개,"
                f" 놓친 질문 {versus_vector[1]}개"
            )


if __name__ == "__main__":
    main()
