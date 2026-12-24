"""평가 세트의 조각을 불려 조각이 많은 자료 파일을 만든다. 데이터베이스에는 넣지 않는다.

바탕은 제품의 색인 작업이 평가 세트(`evals/public-docs`)에서 만든 조각이다. 글과 벡터(실제 bge-m3의
값)를 조각 표의 같은 행에서 읽으므로 둘은 언제나 같은 조각의 것이다. 새 조각의 벡터는 가까운 두 실제
벡터의 사이에 작은 잡음을 더해 만들고, 낱말은 그 두 조각의 실제 낱말을 섞는다. 주제를 열로 나눠,
여러 문서에 두루 나오지 않는 낱말에는 주제 꼬리표를 붙인다(주제 0은 그대로). 검색 질의는 주제 0의
실제 질의라 열에 하나꼴의 조각이 내용으로도 맞는다.

만든 자료는 `speed/fill_postgres.py`가 데이터베이스에 넣는다.

쓰는 법: build_many_chunks.py [파일 수, 기본 10. 파일 하나에 조각 10,000개]
환경 변수: RAG_EVAL_DATABASE_URL(평가 세트를 색인한 데이터베이스), PROBE_DATA_DIR(자료를 둘 폴더)
"""

import os
import pickle
import random
import sys
import time
import uuid
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import psycopg

from rag_engine.adapters.kiwi import tokenize_keywords
from rag_engine.domain.index_text import compose_index_text

OUT = Path(os.environ["PROBE_DATA_DIR"])
FILES = int(sys.argv[1]) if len(sys.argv) > 1 else 10
TOPICS = 10
PER_DOCUMENT = 20
BATCH = 10_000


def read_base() -> tuple[list[uuid.UUID], np.ndarray, list[list[str]], set[str]]:
    """평가 세트의 조각마다 식별자, 길이를 1로 맞춘 벡터, 낱말을 읽는다. 넷째는 문서 셋 가운데 하나
    넘게 나오는 낱말이다. 낱말은 제품의 색인 작업처럼 절 제목과 본문을 이은 글에서 뽑는다."""
    with psycopg.connect(os.environ["RAG_EVAL_DATABASE_URL"]) as connection:
        rows = connection.execute(
            "SELECT id, document_id, text, location->'section', embedding::real[] FROM chunks"
            " ORDER BY document_id, ordinal"
        ).fetchall()
    words = [tokenize_keywords(compose_index_text(tuple(row[3]), row[2])) for row in rows]
    where: dict[str, set[uuid.UUID]] = defaultdict(set)
    for row, mine in zip(rows, words, strict=True):
        for word in mine:
            where[word].add(row[1])
    documents = len({row[1] for row in rows})
    general = {word for word, seen in where.items() if len(seen) >= documents / 3}
    vectors = np.array([row[4] for row in rows], dtype=np.float32)
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    print(f"바탕: 조각 {len(rows)}개, 문서 {documents}개, 두루 나오는 낱말 {len(general)}개")
    return [row[0] for row in rows], vectors, words, general


def main() -> None:
    began = time.perf_counter()
    OUT.mkdir(parents=True, exist_ok=True)
    base, real, base_words, general = read_base()
    neighbours = np.argsort(-(real @ real.T), axis=1)[:, 1:11]
    rng = np.random.default_rng(7)
    picker = random.Random(7)
    shifts = rng.normal(size=(TOPICS, real.shape[1]))
    shifts /= np.linalg.norm(shifts, axis=1, keepdims=True)
    shifts[0] = 0.0
    for number in range(FILES):
        documents = BATCH // PER_DOCUMENT
        chosen = rng.integers(0, len(base), BATCH)
        partner = neighbours[chosen, rng.integers(0, neighbours.shape[1], BATCH)]
        weight = rng.uniform(0.0, 0.5, BATCH)[:, None]
        topics = np.repeat(rng.integers(0, TOPICS, documents), PER_DOCUMENT)
        vectors = (1 - weight) * real[chosen] + weight * real[partner] + 0.6 * shifts[topics]
        vectors += rng.normal(0, 0.20 / np.sqrt(real.shape[1]), vectors.shape)
        vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
        words = []
        for mine, other, topic in zip(chosen, partner, topics, strict=True):
            mixed = [
                picker.choice(base_words[other])
                if base_words[other] and picker.random() < 0.25
                else word
                for word in base_words[mine]
            ]
            words.append(
                mixed if topic == 0 else [w if w in general else f"{w}t{topic}" for w in mixed]
            )
        days = np.repeat(rng.uniform(0, 1080, documents), PER_DOCUMENT)
        np.save(OUT / f"vec_{number:04d}.npy", vectors.astype(np.float32))
        meta = {
            "ids": [uuid.uuid4() for _ in range(BATCH)],
            "base": [base[at] for at in chosen],
            "words": words,
            "updated": [datetime(2024, 1, 1, tzinfo=UTC) + timedelta(days=float(d)) for d in days],
        }
        (OUT / f"meta_{number:04d}.pkl").write_bytes(pickle.dumps(meta))
    print(f"자료 파일 {FILES}벌(조각 {FILES * BATCH:,}개), {time.perf_counter() - began:.0f}초")


if __name__ == "__main__":
    main()
