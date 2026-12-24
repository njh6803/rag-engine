"""같은 조각 10만 개를 Qdrant 사본에 더한다. 평가 세트의 조각은 `support/fill_qdrant.py`가 먼저 넣어
둔다.

쓰는 법: uv run --with qdrant-client==1.21.0 python \
    .scratch/qdrant-search/probes/speed/fill_qdrant.py <버전 id 16진수> <그룹 id> <파일 수>
환경 변수: PROBE_DATA_DIR
"""

import os
import pickle
import sys
import time
import zlib
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from qdrant_client import QdrantClient, models

DATA = Path(os.environ["PROBE_DATA_DIR"])
NAME, GROUP, FILES = f"chunks_{sys.argv[1]}", sys.argv[2], int(sys.argv[3])


def client() -> QdrantClient:
    return QdrantClient(
        host="127.0.0.1", port=16333, grpc_port=16336, prefer_grpc=True, timeout=120
    )


def sparse(words: list[str], average: float) -> models.SparseVector:
    counts = Counter(zlib.crc32(word.encode()) for word in words)
    norm = 1.2 * (0.25 + 0.75 * len(words) / average)
    return models.SparseVector(
        indices=list(counts), values=[count * 2.2 / (count + norm) for count in counts.values()]
    )


def one(number: int) -> None:
    mine = client()
    vectors = np.load(DATA / f"vec_{number:04d}.npy")
    meta = pickle.loads((DATA / f"meta_{number:04d}.pkl").read_bytes())
    for start in range(0, len(meta["ids"]), 250):
        mine.upsert(
            NAME,
            wait=False,
            points=[
                models.PointStruct(
                    id=str(meta["ids"][at]),
                    vector={"dense": vectors[at].tolist(), "words": sparse(meta["words"][at], 200)},
                    payload={
                        "group": GROUP,
                        "updated": datetime.fromtimestamp(
                            float(meta["updated"][at]), UTC
                        ).isoformat(),
                    },
                )
                for at in range(start, min(start + 250, len(meta["ids"])))
            ],
        )


def main() -> None:
    began = time.perf_counter()
    qdrant = client()
    before = qdrant.count(NAME).count
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(one, range(FILES)))
    print(f"Qdrant: 올리기 {time.perf_counter() - began:.0f}초", flush=True)
    quiet = 0
    while quiet < 3:
        info = qdrant.get_collection(NAME)
        done = (
            info.status == models.CollectionStatus.GREEN
            and info.points_count >= before + FILES * 10_000
        )
        quiet = quiet + 1 if done else 0
        time.sleep(1)
    print(f"Qdrant: 조각 {info.points_count}개, 색인까지 {time.perf_counter() - began:.0f}초")


if __name__ == "__main__":
    main()
