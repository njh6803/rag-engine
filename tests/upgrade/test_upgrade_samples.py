"""옛 릴리스가 만든 데이터를 지금 코드에 넣어 보는 업그레이드 시험(backup-upgrade 티켓 15, 스토리
66~68, 명세 "Testing Decisions").

견본(`tests/upgrade/samples/<릴리스 번호>/`)마다 시험 데이터베이스에 덤프를 넣고 원본을 파일
저장소에 놓은 뒤 `migrate`를 돌린다. 보는 것은 넷이다. `migrate`가 끝나는 것, `migrate`가
지식베이스마다 찍는 한 줄이 견본에 적어 둔 기대와 같은 것, 정해 둔 질의에 정해 둔 조각이 나오는 것,
지식베이스의 `reindex_reasons`가 견본에 적어 둔 기대와 같은 것이다. 보관한 원본이 지금 코드의 파일
저장소에서 읽히는 것도 본다. 검색은 Qdrant의 사본을 읽으므로, 질의 앞에서 반영 반복을 밀린 것이 없을
때까지 돌린다(qdrant-search 18). 임베딩 서버는 쓰지 않는다. 질의 파일에 적힌 벡터를 돌려주는 가짜를
끼우고, 사본을 채우는 동안 임베딩 서버로 요청이 가지 않는 것도 본다.

진짜 백업 파일인 견본(백업 명령이 있는 릴리스부터)을 복원 명령으로 넣는 갈래는 그런 견본을 처음
더하는 PR이 함께 짓는다. 이 티켓에는 그런 견본이 없어 그 갈래를 시험할 길이 없다(원칙 I).
"""

import asyncio
import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import psycopg
import pytest
from tests.support.copy_world import drain_database, drop_database_collections
from tests.support.local_services import answering, serve
from tests.support.upgrade_samples import (
    ExpectationsFile,
    QueriesFile,
    VectorEmbedder,
    load_expectations,
    load_queries,
    place_originals,
    restore_dump,
    sample_folders,
)

from rag_engine.adapters.blob_store import LocalBlobStore
from rag_engine.adapters.kiwi import tokenize_keywords
from rag_engine.adapters.postgres.bootstrap import read_reindex_reasons
from rag_engine.adapters.postgres.database_url import database_name
from rag_engine.adapters.postgres.engine import create_engine
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.adapters.qdrant import QdrantSearchCopy
from rag_engine.adapters.settings import Settings
from rag_engine.app.search import SearchDeps, SearchRequest, search_documents
from rag_engine.main import main

type SettingsFactory = Callable[..., Settings]

TOP_K = 3


@dataclass(frozen=True)
class MigratedSample:
    """`migrate`까지 돌린 견본."""

    folder: Path
    database_url: str
    data_dir: Path
    queries: QueriesFile
    expectations: ExpectationsFile
    migrate_lines: tuple[str, ...]


@pytest.fixture(params=sample_folders(), ids=lambda folder: folder.name)
def migrated(
    request: pytest.FixtureRequest,
    command_environment: None,
    empty_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> MigratedSample:
    """견본의 덤프를 빈 데이터베이스에 넣고 원본을 놓은 뒤 `migrate` 명령을 돌린다."""
    folder: Path = request.param
    restore_dump(folder, empty_database_url)
    data_dir = tmp_path / "data"
    place_originals(folder, data_dir)
    monkeypatch.setenv("RAG_DATA_DIR", str(data_dir))
    capsys.readouterr()

    main(["migrate"])

    return MigratedSample(
        folder=folder,
        database_url=empty_database_url,
        data_dir=data_dir,
        queries=load_queries(folder),
        expectations=load_expectations(folder),
        migrate_lines=tuple(capsys.readouterr().out.splitlines()),
    )


def test_migrate가_지식베이스마다_찍는_한_줄이_견본의_기대와_같다(migrated: MigratedSample) -> None:
    assert migrated.migrate_lines == migrated.expectations.migrate_lines


def test_지식베이스의_재색인_까닭이_견본의_기대와_같다(
    migrated: MigratedSample, make_settings: SettingsFactory
) -> None:
    found = read_reindex_reasons(make_settings(migrated.database_url))

    assert {name: tuple(str(reason) for reason in reasons) for name, _, reasons in found} == dict(
        migrated.expectations.reindex_reasons
    )


def test_기본_그룹과_기본_지식베이스에_기본_표시가_서고_리랭커_사용은_주소의_유무를_따른다(
    migrated: MigratedSample,
) -> None:
    # 견본은 마이그레이션 0008 앞의 버전이다. 올라온 뒤에도 이름이 `default`인 둘이 그대로 기본으로
    # 남고, 리랭커 사용은 견본의 리랭커 주소가 있었는지를 따른다.
    with psycopg.connect(migrated.database_url, autocommit=True) as connection:
        groups = connection.execute("SELECT name, is_default FROM groups").fetchall()
        knowledge_bases = connection.execute(
            "SELECT name, is_default, reranker_enabled, reranker_endpoint IS NOT NULL"
            " FROM knowledge_bases"
        ).fetchall()

    assert [name for name, marked in groups if marked] == ["default"]
    assert [name for name, marked, _, _ in knowledge_bases if marked] == ["default"]
    assert all(enabled == has_endpoint for _, _, enabled, has_endpoint in knowledge_bases)


def test_작업_표에_맞추기_작업의_대기_유일_색인이_서고_맞추기_작업_행은_아직_없다(
    migrated: MigratedSample,
) -> None:
    # 견본은 마이그레이션 0009 앞의 버전이다. 올라온 뒤에도 새 종류의 작업 행은 없고(하루 한 번 도는
    # 정리 작업이 처음 돌 때 넣는다), 지식베이스마다 대기 중인 맞추기 작업 하나라는 제약만 선다.
    with psycopg.connect(migrated.database_url, autocommit=True) as connection:
        indexes = connection.execute(
            "SELECT indexname FROM pg_indexes"
            " WHERE tablename = 'jobs' AND indexname = 'uq_jobs_reconcile_knowledge_base_queued'"
        ).fetchall()
        reconcile_jobs = connection.execute(
            "SELECT count(*) FROM jobs WHERE kind = 'reconcile_knowledge_base'"
        ).fetchall()

    assert indexes == [("uq_jobs_reconcile_knowledge_base_queued",)]
    assert reconcile_jobs == [(0,)]


def test_작업_표의_제약이_그룹_옮기기_작업을_받고_그_작업_행은_아직_없다(
    migrated: MigratedSample,
) -> None:
    # 견본은 마이그레이션 0011 앞의 버전이다. 올라온 뒤에도 그룹 옮기기 작업 행은 없고(원천의 그룹을
    # 바꾸는 요청만 넣는다), 종류를 적은 제약 둘이 새 종류를 받는다.
    with psycopg.connect(migrated.database_url, autocommit=True) as connection:
        constraints = connection.execute(
            "SELECT pg_get_constraintdef(oid) FROM pg_constraint"
            " WHERE conrelid = 'jobs'::regclass AND contype = 'c'"
        ).fetchall()
        move_jobs = connection.execute(
            "SELECT count(*) FROM jobs WHERE kind = 'move_source_group'"
        ).fetchall()

    assert sum("move_source_group" in str(row) for row in constraints) == 2
    assert move_jobs == [(0,)]


def test_LLM_내보내기_허용은_모두_거짓이고_평가의_표는_빈_채_선다(
    migrated: MigratedSample,
) -> None:
    # 견본은 마이그레이션 0012 앞의 버전이다. 올라온 지식베이스는 아무것도 내보내지 않고(운영자가
    # 켜야 열린다), 종류를 적은 제약 둘이 평가의 작업 종류를 받는다.
    with psycopg.connect(migrated.database_url, autocommit=True) as connection:
        allowed = connection.execute("SELECT llm_export_allowed FROM knowledge_bases").fetchall()
        constraints = connection.execute(
            "SELECT pg_get_constraintdef(oid) FROM pg_constraint"
            " WHERE conrelid = 'jobs'::regclass AND contype = 'c'"
        ).fetchall()
        sets = connection.execute("SELECT count(*) FROM eval_sets").fetchall()

    assert allowed, "견본에 지식베이스가 없어 아무것도 보지 않았다"
    assert set(allowed) == {(False,)}
    for kind in ("run_evaluation", "judge_evaluation"):
        assert sum(kind in str(row) for row in constraints) == 2, kind
    assert sets == [(0,)]


def test_색인_버전의_지식베이스_칸은_비울_수_있게_되고_주인_없는_버전은_아직_없다(
    migrated: MigratedSample,
) -> None:
    # 견본은 마이그레이션 0010 앞의 버전이다. 올라온 버전은 모두 지식베이스를 그대로 가리키고,
    # 그 칸은 이제 빈 값을 받는다.
    with psycopg.connect(migrated.database_url, autocommit=True) as connection:
        nullable = connection.execute(
            "SELECT is_nullable FROM information_schema.columns"
            " WHERE table_name = 'index_versions' AND column_name = 'knowledge_base_id'"
        ).fetchall()
        versions = connection.execute(
            "SELECT count(knowledge_base_id), count(*) FROM index_versions"
        ).fetchone()

    assert nullable == [("YES",)]
    assert versions is not None
    owned, total = versions
    assert total > 0, "견본에 색인 버전이 없어 아무것도 보지 않았다"
    assert owned == total, f"올라온 뒤에 주인 없는 버전이 생겼다({total - owned}개)"


async def _fill_copies(database_url: str, qdrant_url: str, qdrant_api_key: str) -> None:
    """반영 반복을 밀린 것이 없을 때까지 돌린다. 색인 버전이 적은 임베딩 끝점은 받은 요청을 세는
    서버로 바꿔 두고, 채우는 동안 한 번도 불리지 않는지 본다."""
    async with serve(answering("500 Internal Server Error")) as (port, seen):
        with psycopg.connect(database_url, autocommit=True) as connection:
            connection.execute(
                "UPDATE index_versions SET embedding_endpoint = %s", [f"http://127.0.0.1:{port}"]
            )
        await drain_database(database_url, qdrant_url, qdrant_api_key)

    assert seen.requests == []


async def test_정해_둔_질의에_정해_둔_조각이_차례대로_나온다(
    migrated: MigratedSample, qdrant_url: str, qdrant_api_key: str
) -> None:
    assert migrated.queries.queries, "견본에 질의가 하나도 없다"
    embedder = VectorEmbedder(migrated.queries)
    engine = create_engine(migrated.database_url)
    search_copy = QdrantSearchCopy(qdrant_url, qdrant_api_key, database_name(migrated.database_url))
    try:
        await _fill_copies(migrated.database_url, qdrant_url, qdrant_api_key)
        deps = SearchDeps(
            unit_of_work=PostgresUnitOfWork(engine),
            embedder_for=lambda _version: embedder,
            reranker_for=lambda _knowledge_base: None,
            tokenize_keywords=tokenize_keywords,
            search_copy=search_copy,
            candidates=50,
            max_top_k=50,
            timeout_seconds=30.0,
        )
        for query in migrated.queries.queries:
            found = await search_documents(
                deps,
                SearchRequest(
                    query=query.text,
                    top_k=TOP_K,
                    knowledge_base=None,
                    allowed_knowledge_base_ids=(),
                ),
            )

            assert [
                (hit.source, hit.key, hashlib.sha256(hit.text.encode()).hexdigest())
                for hit in found.hits
            ] == [(chunk.source, chunk.key, chunk.text_sha256) for chunk in query.expected], (
                query.text
            )
    finally:
        await search_copy.aclose()
        await engine.dispose()
        drop_database_collections(migrated.database_url, qdrant_url, qdrant_api_key)


async def test_보관한_원본이_지금_코드의_파일_저장소에서_읽힌다(migrated: MigratedSample) -> None:
    with psycopg.connect(migrated.database_url, autocommit=True) as connection:
        stored = connection.execute(
            "SELECT key, blob_path, content_hash FROM documents WHERE blob_path IS NOT NULL"
        ).fetchall()
    assert stored, "견본에 원본을 보관한 문서가 하나도 없다"
    blobs = LocalBlobStore(migrated.data_dir)

    for key, blob_path, content_hash in stored:
        data = await asyncio.wait_for(blobs.read(blob_path), timeout=30)
        assert hashlib.sha256(data).hexdigest() == content_hash, key
