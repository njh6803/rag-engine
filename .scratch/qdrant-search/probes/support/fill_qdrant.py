"""조각 표에서 Qdrant 사본을 채운다. 임베딩도 형태소 분석도 다시 하지 않는다. 있던 사본을 지우고
처음부터 채우므로 몇 번을 돌려도 같다. 벡터 색인을 다 지을 때까지 기다린 뒤 끝낸다.

환경 변수: RAG_EVAL_DATABASE_URL, RAG_QDRANT_URL
"""

import json
import os
import time
import zlib
from itertools import batched

import httpx
import psycopg

URL = os.environ["RAG_EVAL_DATABASE_URL"]
WAIT_SECONDS = 900
http = httpx.Client(base_url=os.environ["RAG_QDRANT_URL"], trust_env=False, timeout=60)


def create_collection(name: str, dimensions: int) -> None:
    http.delete(f"/collections/{name}").raise_for_status()
    http.put(
        f"/collections/{name}",
        json={
            "vectors": {"dense": {"size": dimensions, "distance": "Cosine"}},
            "sparse_vectors": {"words": {"modifier": "idf"}},
        },
    ).raise_for_status()
    for field, kind in (("group", "keyword"), ("updated", "datetime")):
        http.put(
            f"/collections/{name}/index", json={"field_name": field, "field_schema": kind}
        ).raise_for_status()


def point(row: tuple, average: float) -> dict:
    identifier, group, updated, embedding, words = row
    norm = 1.2 * (0.25 + 0.75 * sum(words.values()) / average)
    counts: dict[int, float] = {}
    for word, count in words.items():
        counts[zlib.crc32(word.encode())] = count * 2.2 / (count + norm)
    return {
        "id": identifier,
        "vector": {
            "dense": json.loads(embedding),
            "words": {"indices": list(counts), "values": list(counts.values())},
        },
        "payload": {"group": group, "updated": updated.isoformat()},
    }


def wait_until_indexed(name: str) -> dict:
    """세 번 이어서 green이면 색인을 다 지은 것으로 본다. 기한을 넘기면 실패한다."""
    until, quiet = time.monotonic() + WAIT_SECONDS, 0
    while True:
        info = http.get(f"/collections/{name}").raise_for_status().json()["result"]
        quiet = quiet + 1 if info["status"] == "green" else 0
        if quiet == 3:
            return info
        if time.monotonic() > until:
            raise TimeoutError(f"{name}: {WAIT_SECONDS}초가 지나도 색인이 끝나지 않았다")
        time.sleep(1)


def main() -> None:
    with psycopg.connect(URL) as connection:
        for version, dimensions in connection.execute(
            "SELECT v.id, v.embedding_dimensions FROM index_versions v"
            " JOIN knowledge_bases k ON k.current_index_version_id = v.id"
        ).fetchall():
            name = f"chunks_{version.hex}"
            create_collection(name, dimensions)
            began = time.perf_counter()
            total, words = connection.execute(
                "SELECT count(*), sum((SELECT sum(cardinality(u.positions))"
                " FROM unnest(c.keywords) AS u)) FROM chunks c WHERE c.index_version_id = %s",
                (version,),
            ).fetchone()
            with connection.cursor(name="chunks") as cursor:
                cursor.itersize = 200
                cursor.execute(
                    "SELECT c.id::text, c.group_id::text, c.updated_at, c.embedding::text,"
                    " (SELECT coalesce(json_object_agg(u.lexeme, cardinality(u.positions)), '{}')"
                    " FROM unnest(c.keywords) AS u) FROM chunks c WHERE c.index_version_id = %s",
                    (version,),
                )
                for rows in batched(cursor, 200):
                    http.put(
                        f"/collections/{name}/points",
                        params={"wait": "true"},
                        json={"points": [point(row, int(words) / total) for row in rows]},
                    ).raise_for_status()
            moved = time.perf_counter() - began
            info = wait_until_indexed(name)
            assert info["points_count"] == total, (info["points_count"], total)
            print(
                f"{name}: 조각 {total}개를 {moved:.0f}초에 옮김, 색인까지"
                f" {time.perf_counter() - began:.0f}초, Qdrant 안의 조각 {info['points_count']}개"
                f" (색인된 벡터 {info['indexed_vectors_count']}개)"
            )


if __name__ == "__main__":
    main()
