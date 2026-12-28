"""기대 근거의 확인에 걸리는 시간(eval-screen 티켓 05, 명세 "재지 않은 것과 어림"의 둘째 항목).

실행(저장소 루트에서, 테스트 PostgreSQL을 띄우고 `RAG_TEST_DATABASE_URL`을 준 뒤):
    uv run python -X utf8 .scratch/eval-screen/probes/evidence-check-time/run.py
출력은 `out.txt`다.

서버가 쓰는 유스케이스 함수를 실제 PostgreSQL에 대고 부른다. HTTP와 로그인은 재지 않는다. 문서는
지어낸 한글 글이고, 질의마다 기대 근거가 둘(글귀 하나, 쪽 하나)이다. 문서의 모양 둘에서 잰다.

- 문서 1,000건, 문서마다 30쪽: 질의마다 다른 문서를 가리킨다.
- 문서 100건, 문서마다 300쪽: 질의 열 건이 큰 문서 하나를 함께 가리킨다.

한 쪽은 문단 다섯, 글자 약 1,000자다. "처음"은 확인 결과가 하나도 적히지 않은 때이고 "두 번째"는
바로 뒤에 한 번 더 부른 것이다. 문서의 셋째마다 글귀 하나가 문서에 없게 두어, 끝까지 훑고도 찾지
못하는 경우를 섞는다. 모양마다 빈 데이터베이스를 새로 만들고 세 번 되풀이한다. 되풀이할 때마다 적힌
확인 결과를 비운다. 문서 본문은 앞선 되풀이가 데이터베이스의 캐시에 올려 둔 채다.

"이벤트 루프가 멈춘 가장 긴 시간"은 처음 읽기가 도는 동안 5ms마다 깨어나는 코루틴이 늦게 깨어난
가장 긴 시간이다. 이 시간만큼 서버의 다른 요청이 기다린다.
"""

import asyncio
import json
import os
import sys
import time
from collections.abc import Awaitable, Callable
from contextlib import suppress
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from uuid import UUID, uuid4

import psycopg
from psycopg import sql

_REPO_ROOT = Path(__file__).resolve().parents[4]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from tests.harness import replace_database  # noqa: E402

from rag_engine.adapters.postgres.engine import create_engine  # noqa: E402
from rag_engine.adapters.postgres.migrate import upgrade_to_head  # noqa: E402
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork  # noqa: E402
from rag_engine.app.evaluation_queries import (  # noqa: E402
    list_evaluation_queries,
    list_queries_to_check,
)
from rag_engine.app.evaluation_sets import get_evaluation_set, list_evaluation_sets  # noqa: E402
from rag_engine.domain.evaluation_queries import QueryFilter  # noqa: E402
from rag_engine.domain.identifiers import new_id  # noqa: E402

NOW = datetime(2026, 12, 28, tzinfo=UTC)
QUERIES = 1000
SETS = 5
ROUNDS = 3
SHAPES = ((1000, 30), (100, 300))
LINE = "부서장은 연차 휴가 신청을 접수한 날부터 사흘 안에 승인 여부를 알리고 그 까닭을 기록한다. "


def _blocks(document: int, pages: int) -> str:
    blocks: list[dict[str, object]] = []
    for page in range(1, pages + 1):
        for part in range(5):
            text = f"{document}번 문서 {page}쪽 {part}째 문단. " + LINE * 4
            blocks.append(
                {"kind": "paragraph", "text": text, "level": None, "page": page}
                | {"ordinal": len(blocks)}
            )
    return json.dumps(blocks, ensure_ascii=False)


def _seed(url: str, documents: int, pages: int) -> list[UUID]:
    source, group = new_id(), new_id()
    with psycopg.connect(url) as connection, connection.cursor() as cursor:
        cursor.execute("INSERT INTO sources (id, name, kind) VALUES (%s, 'docs', 'push')", [source])
        cursor.execute("INSERT INTO groups (id, name, description) VALUES (%s, 'g', '')", [group])
        for number in range(documents):
            document = new_id()
            cursor.execute(
                "INSERT INTO documents (id, source_id, key, group_id, title, mime, size_bytes,"
                " content_hash, updated_at, status, generation, created_at, modified_at)"
                " VALUES (%s, %s, %s, %s, 't', 'application/pdf', 1, 'h', %s, 'parsed', 1,"
                " %s, %s)",
                [document, source, f"{number}.pdf", group, NOW, NOW, NOW],
            )
            cursor.execute(
                "INSERT INTO document_contents (document_id, parser_name,"
                " parser_interface_version, parser_library_version, blocks, parsed_content_hash,"
                " text_hash, parsed_at) VALUES (%s, 'p', '1', '1', %s, 'h', 'h', %s)",
                [document, _blocks(number, pages), NOW],
            )
        sets = [new_id() for _ in range(SETS)]
        for number, set_id in enumerate(sets):
            _seed_set(cursor, set_id, f"세트 {number}", documents, pages)
    with psycopg.connect(url, autocommit=True) as connection:
        connection.execute("ANALYZE")
    return sets


def _seed_set(
    cursor: psycopg.Cursor[tuple[object, ...]], set_id: UUID, name: str, documents: int, pages: int
) -> None:
    cursor.execute(
        "INSERT INTO eval_sets (id, name, description, modified_at, created_at)"
        " VALUES (%s, %s, '', %s, %s)",
        [set_id, name, NOW, NOW],
    )
    for position in range(QUERIES):
        query, document = new_id(), position % documents
        missing = document % 3 == 0 and position < documents
        page = position % pages + 1
        passage = "문서에 없는 글귀" if missing else f"{document}번 문서 {page}쪽 4째 문단"
        cursor.execute(
            "INSERT INTO eval_queries (id, eval_set_id, position, query, style, style_auto,"
            " fingerprint) VALUES (%s, %s, %s, %s, 'keyword', false, 'f')",
            [query, set_id, position, f"질의 {position}"],
        )
        cursor.execute(
            "INSERT INTO eval_evidence (id, query_id, position, source_name, document_key, kind,"
            " passage, page) VALUES (%s, %s, 0, 'docs', %s, 'passage', %s, NULL),"
            " (%s, %s, 1, 'docs', %s, 'page', NULL, %s)",
            [new_id(), query, f"{document}.pdf", passage]
            + [new_id(), query, f"{document}.pdf", page],
        )


async def _timed(work: Callable[[], Awaitable[object]]) -> tuple[float, float]:
    """걸린 시간과 그동안 이벤트 루프가 멈춘 가장 긴 시간(초)."""
    longest = 0.0

    async def watch() -> None:
        nonlocal longest
        while True:
            before = time.perf_counter()
            await asyncio.sleep(0.005)
            longest = max(longest, time.perf_counter() - before - 0.005)

    watcher = asyncio.create_task(watch())
    started = time.perf_counter()
    await work()
    elapsed = time.perf_counter() - started
    # 마지막 `await` 뒤의 계산이 막은 시간까지 감시 코루틴이 재게 한 번 깨운다.
    await asyncio.sleep(0.01)
    watcher.cancel()
    with suppress(asyncio.CancelledError):
        await watcher
    return elapsed, longest


async def _measure(url: str, sets: list[UUID]) -> None:
    engine = create_engine(url)
    unit_of_work = PostgresUnitOfWork(engine)
    first = sets[0]
    everything = QueryFilter()
    readings: list[tuple[str, Callable[[], Awaitable[object]]]] = [
        ("세트 하나", lambda: get_evaluation_set(unit_of_work, first)),
        (
            "질의 목록 50건",
            lambda: list_evaluation_queries(unit_of_work, first, everything, 50, None),
        ),
        (
            "확인 필요만 50건",
            lambda: list_queries_to_check(unit_of_work, first, everything, 50, None),
        ),
        (f"세트 {SETS}개의 목록", lambda: list_evaluation_sets(unit_of_work, 50, None)),
    ]
    try:
        for label, read in readings:
            rows: list[tuple[float, float, float]] = []
            for _ in range(ROUNDS):
                async with engine.begin() as connection:
                    await connection.exec_driver_sql(
                        "UPDATE eval_evidence SET check_found = NULL, checked_parsed_at = NULL"
                    )
                cold, gap = await _timed(read)
                warm, _ = await _timed(read)
                rows.append((cold, warm, gap))
            print(f"  {label}")
            print("    처음(초): " + ", ".join(f"{cold:.2f}" for cold, _, _ in rows))
            print("    두 번째(초): " + ", ".join(f"{warm:.3f}" for _, warm, _ in rows))
            print(
                "    처음 읽는 동안 이벤트 루프가 멈춘 가장 긴 시간(ms): "
                + ", ".join(f"{gap * 1000:.0f}" for _, _, gap in rows)
            )
        report = await get_evaluation_set(unit_of_work, first)
        print(f"  확인 필요로 센 질의: {report.attention.query_count}건")
    finally:
        await engine.dispose()


def main() -> None:
    admin_url = os.environ["RAG_TEST_DATABASE_URL"]
    with psycopg.connect(admin_url) as connection:
        server = connection.info.server_version
    print(
        f"파이썬 {sys.version.split()[0]}, SQLAlchemy {version('sqlalchemy')},"
        f" psycopg {version('psycopg')}, PostgreSQL {server}, CPU {os.cpu_count()}개"
    )
    print(f"질의 {QUERIES}건, 기대 근거 {QUERIES * 2}건, 되풀이 {ROUNDS}번")
    for documents, pages in SHAPES:
        name = f"rag_probe_{uuid4().hex}"
        with psycopg.connect(admin_url, autocommit=True) as admin:
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        try:
            url = replace_database(admin_url, name)
            upgrade_to_head(url)
            sets = _seed(url, documents, pages)
            print(f"\n문서 {documents}건, 문서마다 {pages}쪽(쪽마다 글자 약 1,000자)")
            asyncio.run(_measure(url, sets), loop_factory=asyncio.SelectorEventLoop)
        finally:
            with psycopg.connect(admin_url, autocommit=True) as admin:
                admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))


if __name__ == "__main__":
    main()
