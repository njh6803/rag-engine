"""release-0-1 명세의 프로브. 물러난 버전의 조각이 아직 많이 남았을 때 재색인
시작(`start_reindex`)이 얼마나 걸리는지를 지금 코드로 잰다.

    uv run python .scratch/release-0-1/probes/reindex-start/leftover.py [--documents 10000]
    [--chunks-per-document 10] [--port 55610] [--image <서버 이미지>] [--out <출력 파일>]

재색인 시작은 맨 먼저 그 지식베이스의 물러난 버전에 남은 정리를 한다. 티켓 04 전의 코드는 그때 남은
조각을 요청 안에서 모두 지웠고, 뒤의 코드는 치우는 시간에 한도를 두어 남긴다. 남은 조각이
있는 때는 앞 재색인이 막 끝나 작업자가 아직 지우는 중이거나, 검색 저장소가
답하지 않아 정리를 미뤄 둔 뒤다. 이 프로브는 작업자를 띄우지 않으므로 지우는 쪽은 재색인 시작
하나뿐이다.

씨 뿌리기와 재기는 옆의 `run.py`를 그대로 쓴다. 물러난 버전에 넣는 조각은 벡터와 글이 모두 같다.
벡터는 압축하지 않고 저장하는 형식이라 행의 크기는 값이 달라도 같다. 물러난 버전에는 HNSW 색인을
만들지 않는다. 재는 자리는 리눅스 컨테이너 하나이고 한 번만 잰다.

필요한 것과 만드는 것, 치우는 것은 `run.py`와 같다.
"""

import argparse
import secrets
from pathlib import Path
from typing import Final

import psycopg
from run import (
    DIMENSIONS,
    HERE,
    Log,
    call_measure,
    docker,
    log_environment,
    seed,
    start_containers,
)

LOCATION: Final = '{"page": null, "section": [], "block_kind": "paragraph", "block_range": [0, 0]}'


def add_leftover(log: Log, url: str, chunks_per_document: int) -> None:
    with psycopg.connect(url, autocommit=True) as connection:
        connection.execute(
            "INSERT INTO chunks (id, document_id, index_version_id, ordinal, text, token_count,"
            " location, embedding, keywords, source_content_hash, group_id, updated_at)"
            " SELECT uuidv7(), d.id, v.id, o, b.body, 512, %(location)s::jsonb, e.embedding,"
            " to_tsvector('simple', b.body), d.content_hash, d.group_id, d.updated_at"
            " FROM documents d CROSS JOIN generate_series(0, %(per)s - 1) AS o"
            " CROSS JOIN (SELECT id FROM index_versions WHERE status = 'retired') AS v"
            " CROSS JOIN (SELECT array_agg(random())::vector AS embedding"
            " FROM generate_series(1, %(dimensions)s)) AS e"
            " CROSS JOIN (SELECT string_agg(md5(random()::text), ' ') AS body"
            " FROM generate_series(1, 40)) AS b",
            {"location": LOCATION, "per": chunks_per_document, "dimensions": DIMENSIONS},
        )
        connection.execute("VACUUM (ANALYZE) chunks")
    log.line(f"  물러난 버전에 남긴 조각 {count_leftover(url)}개")


def count_leftover(url: str) -> int:
    with psycopg.connect(url, autocommit=True) as connection:
        found = connection.execute(
            "SELECT count(*) FROM chunks c JOIN index_versions v ON v.id = c.index_version_id"
            " WHERE v.status = 'retired'"
        ).fetchone()
    return 0 if found is None else int(found[0])


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--documents", type=int, default=10000)
    parser.add_argument("--chunks-per-document", type=int, default=10)
    parser.add_argument("--port", type=int, default=55610)
    parser.add_argument("--image", default="rag-engine-test/rag-engine-server:0.1.0-rc.1")
    parser.add_argument("--out", type=Path, default=HERE / "leftover_out.txt")
    arguments = parser.parse_args()
    arguments.password, arguments.api_key = secrets.token_hex(16), secrets.token_hex(16)
    arguments.state = "running"
    name = f"rag-reindex-probe-{secrets.token_hex(4)}"
    base_url = f"postgresql://postgres:{arguments.password}@127.0.0.1:{arguments.port}"
    with arguments.out.open("w", encoding="utf-8", newline="\n") as handle:
        log = Log(handle)
        log_environment(log, arguments.image)
        try:
            start_containers(name, arguments.port, arguments.password, arguments.api_key)
            database = seed(log, base_url, arguments.documents)
            url = f"{base_url}/{database}"
            add_leftover(log, url, arguments.chunks_per_document)
            for found in call_measure(arguments, "container", name, [database]):
                log.line(f"  문서 {arguments.documents}건, Qdrant 돈다, container: {found}")
            log.line(f"  끝난 뒤 물러난 버전에 남은 조각 {count_leftover(url)}개")
        finally:
            for container in (f"{name}-postgres", f"{name}-qdrant"):
                docker("rm", "-f", "-v", container, check=False)
            docker("network", "rm", name, check=False)
            left = docker("ps", "-a", "--filter", f"name={name}", "--format", "{{.Names}}")
            log.line(f"-- 치우기: 남은 컨테이너 {left or '없음'} --")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
