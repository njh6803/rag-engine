"""`rag-engine migrate` 는 스키마를 올리고 기본 레코드를 설정값으로 보장한다(명세 "관리 명령").

시험은 빈 데이터베이스에서 시작한다. 버전 요소의 비교로 "재색인 필요" 를 판정하는 것(관리 API의
`reindex_needed` 표시)은 `tests/server/test_admin_knowledge_bases.py`가 보고, 여기서는 요소가 현재
버전과 달라지는지까지만 본다.
"""

import asyncio
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

import psycopg
import pytest
from psycopg import sql

from rag_engine.adapters.index_elements import compute_index_elements
from rag_engine.adapters.postgres.bootstrap import migrate_database, read_reindex_reasons
from rag_engine.adapters.postgres.catalog import KNOWLEDGE_BASE_SETTINGS_LOCK_KEY
from rag_engine.adapters.postgres.engine import create_engine
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.adapters.postgres.vector_index import version_index_name
from rag_engine.adapters.settings import Settings
from rag_engine.domain.entities import (
    IndexVersion,
    IndexVersionStatus,
    KnowledgeBase,
)
from rag_engine.domain.errors import ConfigurationError
from rag_engine.domain.identifiers import new_id
from rag_engine.main import main

type SettingsFactory = Callable[..., Settings]


async def _read(settings: Settings) -> tuple[KnowledgeBase, list[IndexVersion]]:
    engine = create_engine(settings.database_url)
    try:
        async with PostgresUnitOfWork(engine).begin() as transaction:
            knowledge_base = await transaction.catalog.get_knowledge_base("default")
            assert knowledge_base is not None
            versions = await transaction.catalog.list_live_index_versions(knowledge_base.id)
    finally:
        await engine.dispose()
    return knowledge_base, versions


def _count(database_url: str, table: str) -> int:
    with psycopg.connect(database_url, autocommit=True) as connection:
        row = connection.execute(
            sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(table))
        ).fetchone()
    assert row is not None
    count: int = row[0]
    return count


async def test_빈_데이터베이스에_기본_원천과_그룹과_지식베이스와_첫_현재_버전을_만든다(
    empty_database_url: str, make_settings: SettingsFactory
) -> None:
    settings = make_settings(empty_database_url)

    await asyncio.to_thread(migrate_database, settings)

    knowledge_base, versions = await _read(settings)
    assert (knowledge_base.name, knowledge_base.is_default) == ("default", True)
    assert knowledge_base.embedding_endpoint == "http://tei:80"
    assert knowledge_base.reranker_endpoint == "http://reranker:80"
    assert knowledge_base.reranker_model == "BAAI/bge-reranker-v2-m3"
    assert [version.status for version in versions] == [IndexVersionStatus.CURRENT]
    assert knowledge_base.current_index_version_id == versions[0].id
    assert versions[0].elements == compute_index_elements(
        "BAAI/bge-m3", 1024, knowledge_base.chunking
    )
    with psycopg.connect(empty_database_url, autocommit=True) as connection:
        assert connection.execute("SELECT name, kind FROM sources ORDER BY name").fetchall() == [
            ("default", "push"),
            ("upload", "push"),
        ]
        assert connection.execute(
            "SELECT g.name FROM knowledge_base_groups l JOIN groups g ON g.id = l.group_id"
        ).fetchall() == [("default",)]
        assert connection.execute(
            "SELECT indexname FROM pg_indexes WHERE indexname = %s",
            [version_index_name(versions[0].id)],
        ).fetchall() == [(version_index_name(versions[0].id),)]


async def test_다시_돌려도_같은_상태이고_버전은_하나뿐이다(
    empty_database_url: str, make_settings: SettingsFactory
) -> None:
    settings = make_settings(empty_database_url)
    await asyncio.to_thread(migrate_database, settings)
    first = await _read(settings)

    await asyncio.to_thread(migrate_database, settings)

    assert await _read(settings) == first
    assert [
        _count(empty_database_url, table) for table in ("sources", "groups", "index_versions")
    ] == [
        2,
        1,
        1,
    ]


async def test_모델과_차원을_바꾸고_다시_돌리면_새_값을_들고_버전_요소가_현재_버전과_달라진다(
    empty_database_url: str, make_settings: SettingsFactory
) -> None:
    await asyncio.to_thread(migrate_database, make_settings(empty_database_url))
    changed = make_settings(
        empty_database_url,
        default_embedding_model="org/other-model",
        default_embedding_dimensions=768,
    )

    await asyncio.to_thread(migrate_database, changed)

    knowledge_base, versions = await _read(changed)
    assert (knowledge_base.embedding_model, knowledge_base.embedding_dimensions) == (
        "org/other-model",
        768,
    )
    assert len(versions) == 1
    current = versions[0]
    wanted = compute_index_elements(
        knowledge_base.embedding_model, knowledge_base.embedding_dimensions, knowledge_base.chunking
    )
    assert wanted != current.elements
    assert wanted.embedding_model != current.elements.embedding_model
    assert wanted.chunking_hash == current.elements.chunking_hash


async def test_끝점만_바뀐_설정은_살아_있는_버전의_끝점을_고치고_재색인_요소는_그대로다(
    empty_database_url: str, make_settings: SettingsFactory
) -> None:
    settings = make_settings(empty_database_url)
    await asyncio.to_thread(migrate_database, settings)
    knowledge_base, (current,) = await _read(settings)
    building = replace(current, id=new_id(), status=IndexVersionStatus.BUILDING)
    unrelated = replace(
        building, id=new_id(), embedding_model="org/other-model", embedding_dimensions=768
    )
    engine = create_engine(empty_database_url)
    try:
        async with PostgresUnitOfWork(engine).begin() as transaction:
            await transaction.catalog.add_index_version(building)
            await transaction.catalog.add_index_version(unrelated)
    finally:
        await engine.dispose()

    moved = make_settings(empty_database_url, default_embedding_url="http://new-tei:80")
    await asyncio.to_thread(migrate_database, moved)

    reloaded, versions = await _read(moved)
    endpoints = {version.id: version.embedding_endpoint for version in versions}
    assert reloaded.embedding_endpoint == "http://new-tei:80"
    assert endpoints == {
        current.id: "http://new-tei:80",
        building.id: "http://new-tei:80",
        unrelated.id: "http://tei:80",
    }
    wanted = compute_index_elements(
        reloaded.embedding_model, reloaded.embedding_dimensions, reloaded.chunking
    )
    assert all(
        version.elements == wanted
        for version in versions
        if version.id in (current.id, building.id)
    )
    assert knowledge_base.current_index_version_id == reloaded.current_index_version_id


async def test_차원이_2000을_넘으면_설정_오류로_지식베이스를_만들지도_고치지도_않는다(
    empty_database_url: str, make_settings: SettingsFactory
) -> None:
    too_large = make_settings(empty_database_url, default_embedding_dimensions=2001)

    with pytest.raises(ConfigurationError, match="2000"):
        await asyncio.to_thread(migrate_database, too_large)
    assert _count(empty_database_url, "knowledge_bases") == 0

    ok = make_settings(empty_database_url)
    await asyncio.to_thread(migrate_database, ok)
    before = await _read(ok)
    with pytest.raises(ConfigurationError, match="2000"):
        await asyncio.to_thread(migrate_database, too_large)
    assert await _read(ok) == before


async def _by_id(database_url: str, knowledge_base_id: UUID) -> KnowledgeBase:
    engine = create_engine(database_url)
    try:
        async with PostgresUnitOfWork(engine).begin() as transaction:
            found = await transaction.catalog.get_knowledge_base_by_id(knowledge_base_id)
    finally:
        await engine.dispose()
    assert found is not None
    return found


async def _edit_knowledge_base(database_url: str, name: str, **columns: object) -> None:
    """지식베이스의 칸을 직접 고쳐 화면에서 고친 값을 흉내 낸다."""
    assignments = sql.SQL(", ").join(
        sql.SQL("{} = %s").format(sql.Identifier(column)) for column in columns
    )
    with psycopg.connect(database_url, autocommit=True) as connection:
        connection.execute(
            sql.SQL("UPDATE knowledge_bases SET {} WHERE name = %s").format(assignments),
            [*columns.values(), name],
        )


async def _insert_second_knowledge_base(
    database_url: str, name: str = "second", **columns: object
) -> UUID:
    """기본 지식베이스 말고 하나를 더 넣는다. 둘째 지식베이스를 만드는 길은 뒤의 티켓이 연다."""
    values: dict[str, object] = {
        "id": new_id(),
        "name": name,
        "embedding_endpoint": "http://old-tei:80",
        "embedding_model": "old/model",
        "embedding_dimensions": 16,
        "chunking_strategy": "structure_first",
        "chunk_tokens": 512,
        "chunk_overlap_tokens": 0,
    }
    values.update(columns)
    statement = sql.SQL("INSERT INTO knowledge_bases ({}) VALUES ({})").format(
        sql.SQL(", ").join(sql.Identifier(column) for column in values),
        sql.SQL(", ").join(sql.Placeholder() for _ in values),
    )
    with psycopg.connect(database_url, autocommit=True) as connection:
        connection.execute(statement, list(values.values()))
    identifier = values["id"]
    assert isinstance(identifier, UUID)
    return identifier


async def _insert_current_version(database_url: str, knowledge_base_id: UUID) -> UUID:
    """둘째 지식베이스에 현재 버전 하나를 넣는다. 주소만 옛 값인 버전을 흉내 낸다."""
    knowledge_base = await _by_id(database_url, knowledge_base_id)
    elements = compute_index_elements(
        knowledge_base.embedding_model, knowledge_base.embedding_dimensions, knowledge_base.chunking
    )
    version = IndexVersion(
        id=new_id(),
        knowledge_base_id=knowledge_base_id,
        schema_version=elements.schema_version,
        embedding_endpoint=knowledge_base.embedding_endpoint,
        embedding_model=elements.embedding_model,
        embedding_dimensions=elements.embedding_dimensions,
        chunking=knowledge_base.chunking,
        chunking_hash=elements.chunking_hash,
        tokenizer_version=elements.tokenizer_version,
        status=IndexVersionStatus.CURRENT,
        created_at=datetime(2026, 12, 17, tzinfo=UTC),
        retired_at=None,
    )
    engine = create_engine(database_url)
    try:
        async with PostgresUnitOfWork(engine).begin() as transaction:
            await transaction.catalog.add_index_version(version)
            await transaction.catalog.switch_current_version(knowledge_base_id, version.id)
    finally:
        await engine.dispose()
    return version.id


async def _reranker_columns(
    database_url: str, knowledge_base_id: UUID
) -> tuple[bool, str | None, str | None]:
    found = await _by_id(database_url, knowledge_base_id)
    return (found.reranker_enabled, found.reranker_endpoint, found.reranker_model)


async def test_설정의_청킹과_최소_점수는_기본_지식베이스를_처음_만들_때만_쓰인다(
    empty_database_url: str, make_settings: SettingsFactory
) -> None:
    first = make_settings(
        empty_database_url,
        default_chunk_tokens=256,
        default_chunk_overlap_tokens=32,
        default_min_score=0.3,
    )
    await asyncio.to_thread(migrate_database, first)
    at_first = (await _read(first))[0]
    # 화면에서 고친 값을 흉내 낸다. 이 티켓에는 고치는 경로가 없어 데이터베이스 어댑터로 고친다.
    await _edit_knowledge_base(
        empty_database_url, "default", chunk_tokens=1024, chunk_overlap_tokens=128, min_score=0.8
    )
    second_id = await _insert_second_knowledge_base(empty_database_url, chunk_tokens=700)

    changed = make_settings(
        empty_database_url,
        default_chunk_tokens=128,
        default_chunk_overlap_tokens=16,
        default_min_score=0.1,
    )
    await asyncio.to_thread(migrate_database, changed)

    after, _ = await _read(changed)
    assert (at_first.chunking.max_tokens, at_first.chunking.overlap_tokens, at_first.min_score) == (
        256,
        32,
        0.3,
    )
    assert (after.chunking.max_tokens, after.chunking.overlap_tokens, after.min_score) == (
        1024,
        128,
        0.8,
    )
    assert (await _by_id(empty_database_url, second_id)).chunking.max_tokens == 700


async def test_설정의_최소_점수를_비우고_다시_돌려도_기본_지식베이스의_값은_남는다(
    empty_database_url: str, make_settings: SettingsFactory
) -> None:
    given = make_settings(empty_database_url, default_min_score=0.3)
    await asyncio.to_thread(migrate_database, given)

    await asyncio.to_thread(migrate_database, make_settings(empty_database_url))

    assert (await _read(given))[0].min_score == 0.3


async def test_리랭커가_없는데_최소_점수가_있으면_설정_오류로_기본_지식베이스를_만들지_않는다(
    empty_database_url: str, make_settings: SettingsFactory
) -> None:
    without_reranker = make_settings(
        empty_database_url, default_reranker_url=None, default_min_score=0.37
    )

    with pytest.raises(ConfigurationError, match="RAG_DEFAULT_MIN_SCORE") as caught:
        await asyncio.to_thread(migrate_database, without_reranker)

    assert "0.37" not in str(caught.value)
    assert [
        _count(empty_database_url, table) for table in ("knowledge_bases", "groups", "sources")
    ] == [0, 0, 0]


async def test_리랭커를_빼면서_최소_점수를_비우지_않은_설정도_이미_만든_뒤에는_거부되지_않는다(
    empty_database_url: str, make_settings: SettingsFactory
) -> None:
    await asyncio.to_thread(migrate_database, make_settings(empty_database_url))
    without_reranker = make_settings(
        empty_database_url, default_reranker_url=None, default_min_score=0.37
    )

    await asyncio.to_thread(migrate_database, without_reranker)

    knowledge_base, _ = await _read(without_reranker)
    assert (knowledge_base.reranker_endpoint, knowledge_base.reranker_model) == (None, None)


async def test_준비_명령은_다른_연결이_지식베이스_설정의_잠금을_쥔_동안_기다리고_풀리면_끝낸다(
    empty_database_url: str, make_settings: SettingsFactory
) -> None:
    settings = make_settings(empty_database_url)
    await asyncio.to_thread(migrate_database, settings)

    async with await psycopg.AsyncConnection.connect(empty_database_url) as holder:
        # 지식베이스를 만드는 요청이나 리랭커 사용을 끄는 수정이 쥐는 잠금과 같은 키다.
        await holder.execute(
            "SELECT pg_advisory_xact_lock(%s)", (KNOWLEDGE_BASE_SETTINGS_LOCK_KEY,)
        )
        waiting = asyncio.create_task(asyncio.to_thread(migrate_database, settings))

        finished, _ = await asyncio.wait({waiting}, timeout=3)
        assert finished == set()

        await holder.commit()
    await asyncio.wait_for(waiting, timeout=120)


async def test_임베딩_서버의_주소와_모델과_차원이_모든_지식베이스에_맞춰진다(
    empty_database_url: str, make_settings: SettingsFactory
) -> None:
    await asyncio.to_thread(migrate_database, make_settings(empty_database_url))
    second_id = await _insert_second_knowledge_base(empty_database_url)
    moved = make_settings(
        empty_database_url,
        default_embedding_url="http://new-tei:80",
        default_embedding_model="org/other-model",
        default_embedding_dimensions=768,
    )

    await asyncio.to_thread(migrate_database, moved)

    default, _ = await _read(moved)
    second = await _by_id(empty_database_url, second_id)
    for knowledge_base in (default, second):
        assert (
            knowledge_base.embedding_endpoint,
            knowledge_base.embedding_model,
            knowledge_base.embedding_dimensions,
        ) == ("http://new-tei:80", "org/other-model", 768)


async def test_주소만_바뀌면_모든_지식베이스의_살아_있는_버전_주소가_바뀌고_재색인은_필요하지_않다(
    empty_database_url: str, make_settings: SettingsFactory
) -> None:
    settings = make_settings(empty_database_url)
    await asyncio.to_thread(migrate_database, settings)
    second_id = await _insert_second_knowledge_base(
        empty_database_url, embedding_model="BAAI/bge-m3", embedding_dimensions=1024
    )
    second_version_id = await _insert_current_version(empty_database_url, second_id)

    moved = make_settings(empty_database_url, default_embedding_url="http://new-tei:80")
    await asyncio.to_thread(migrate_database, moved)

    with psycopg.connect(empty_database_url, autocommit=True) as connection:
        endpoints = connection.execute(
            "SELECT id, embedding_endpoint FROM index_versions"
        ).fetchall()
    assert {endpoint for _, endpoint in endpoints} == {"http://new-tei:80"}
    assert second_version_id in {identifier for identifier, _ in endpoints}
    reasons = await asyncio.to_thread(read_reindex_reasons, moved)
    assert [(name, found) for name, _, found in reasons] == [("default", ()), ("second", ())]


async def test_리랭커를_뺐다가_다시_넣으면_리랭커_사용이_참인_지식베이스에만_주소가_돌아온다(
    empty_database_url: str, make_settings: SettingsFactory
) -> None:
    with_reranker = make_settings(empty_database_url)
    await asyncio.to_thread(migrate_database, with_reranker)
    enabled_id = await _insert_second_knowledge_base(
        empty_database_url,
        name="켠것",
        reranker_enabled=True,
        reranker_endpoint="http://reranker:80",
        reranker_model="BAAI/bge-reranker-v2-m3",
    )
    disabled_id = await _insert_second_knowledge_base(empty_database_url, name="끈것")

    without = make_settings(empty_database_url, default_reranker_url=None)
    await asyncio.to_thread(migrate_database, without)
    removed = [
        await _reranker_columns(empty_database_url, identifier)
        for identifier in (enabled_id, disabled_id)
    ]
    default_removed = (await _read(without))[0]
    await asyncio.to_thread(migrate_database, with_reranker)

    assert removed == [(True, None, None), (False, None, None)]
    assert (default_removed.reranker_endpoint, default_removed.reranker_model) == (None, None)
    assert await _reranker_columns(empty_database_url, enabled_id) == (
        True,
        "http://reranker:80",
        "BAAI/bge-reranker-v2-m3",
    )
    assert await _reranker_columns(empty_database_url, disabled_id) == (False, None, None)
    restored_default = (await _read(with_reranker))[0]
    assert restored_default.reranker_endpoint == "http://reranker:80"
    assert restored_default.reranker_enabled is True


async def test_처음_만든_기본_지식베이스는_설치에_리랭커가_있으면_리랭커_사용이_켜진다(
    empty_database_url: str, make_settings: SettingsFactory
) -> None:
    settings = make_settings(empty_database_url)

    await asyncio.to_thread(migrate_database, settings)

    assert (await _read(settings))[0].reranker_enabled is True


async def test_처음_만든_기본_지식베이스는_설치에_리랭커가_없으면_리랭커_사용이_꺼진다(
    empty_database_url: str, make_settings: SettingsFactory
) -> None:
    settings = make_settings(empty_database_url, default_reranker_url=None)

    await asyncio.to_thread(migrate_database, settings)

    assert (await _read(settings))[0].reranker_enabled is False


async def test_기본_지식베이스에서_기본_그룹을_뺀_뒤_다시_돌려도_다시_잇지_않는다(
    empty_database_url: str, make_settings: SettingsFactory
) -> None:
    settings = make_settings(empty_database_url)
    await asyncio.to_thread(migrate_database, settings)
    with psycopg.connect(empty_database_url, autocommit=True) as connection:
        connection.execute("DELETE FROM knowledge_base_groups")

    await asyncio.to_thread(migrate_database, settings)

    assert _count(empty_database_url, "knowledge_base_groups") == 0


async def test_기본_그룹과_지식베이스의_이름을_바꾼_뒤_다시_돌려도_default가_새로_생기지_않는다(
    empty_database_url: str, make_settings: SettingsFactory
) -> None:
    settings = make_settings(empty_database_url)
    await asyncio.to_thread(migrate_database, settings)
    with psycopg.connect(empty_database_url, autocommit=True) as connection:
        connection.execute("UPDATE groups SET name = '전체' WHERE is_default")
        connection.execute("UPDATE knowledge_bases SET name = '사규' WHERE is_default")

    await asyncio.to_thread(migrate_database, settings)

    with psycopg.connect(empty_database_url, autocommit=True) as connection:
        groups = connection.execute("SELECT name, is_default FROM groups").fetchall()
        knowledge_bases = connection.execute(
            "SELECT name, is_default FROM knowledge_bases"
        ).fetchall()
        links = connection.execute("SELECT count(*) FROM knowledge_base_groups").fetchone()
    assert groups == [("전체", True)]
    assert knowledge_bases == [("사규", True)]
    assert links == (1,)


async def test_기본_그룹이_없으면_새로_만들고_지식베이스가_이미_있으면_둘을_이어_준다(
    empty_database_url: str, make_settings: SettingsFactory
) -> None:
    settings = make_settings(empty_database_url)
    await asyncio.to_thread(migrate_database, settings)
    with psycopg.connect(empty_database_url, autocommit=True) as connection:
        connection.execute("DELETE FROM knowledge_base_groups")
        # 0007 이전의 옛 설치처럼 기본 그룹이 아직 표시 없이 이름만 `default`인 상태는
        # 마이그레이션이 표시를 세우므로 시험할 수 없다. 여기서는 기본 그룹을 통째로 잃은 설치를
        # 본다.
        connection.execute("DELETE FROM groups")

    await asyncio.to_thread(migrate_database, settings)

    with psycopg.connect(empty_database_url, autocommit=True) as connection:
        groups = connection.execute("SELECT name, is_default FROM groups").fetchall()
        links = connection.execute("SELECT count(*) FROM knowledge_base_groups").fetchone()
    assert groups == [("default", True)]
    assert links == (1,)


async def test_2000차원은_받는다(empty_database_url: str, make_settings: SettingsFactory) -> None:
    settings = make_settings(empty_database_url, default_embedding_dimensions=2000)

    await asyncio.to_thread(migrate_database, settings)

    knowledge_base, _ = await _read(settings)
    assert knowledge_base.embedding_dimensions == 2000


def test_migrate_명령은_성공하면_기본_지식베이스를_만들고_정상_종료한다(
    command_environment: None, empty_database_url: str
) -> None:
    main(["migrate"])

    with psycopg.connect(empty_database_url, autocommit=True) as connection:
        rows = connection.execute(
            "SELECT k.name, v.status FROM knowledge_bases k"
            " JOIN index_versions v ON v.id = k.current_index_version_id"
        ).fetchall()
    assert rows == [("default", "current")]


def _alter_current_version(database_url: str, **columns: object) -> None:
    """현재 버전의 칸을 직접 고쳐 옛 릴리스가 만든 버전을 흉내 낸다."""
    assignments = sql.SQL(", ").join(
        sql.SQL("{} = %s").format(sql.Identifier(name)) for name in columns
    )
    with psycopg.connect(database_url, autocommit=True) as connection:
        connection.execute(
            sql.SQL("UPDATE index_versions SET {} WHERE status = 'current'").format(assignments),
            list(columns.values()),
        )


def _default_knowledge_base_id(database_url: str) -> UUID:
    with psycopg.connect(database_url, autocommit=True) as connection:
        row = connection.execute("SELECT id FROM knowledge_bases WHERE is_default").fetchone()
    assert row is not None
    identifier: UUID = row[0]
    return identifier


def test_migrate_명령은_색인을_그대로_쓰면_지식베이스마다_그_한_줄을_찍는다(
    command_environment: None, capsys: pytest.CaptureFixture[str]
) -> None:
    main(["migrate"])

    assert capsys.readouterr().out.splitlines() == ["색인을 그대로 씁니다: default"]


def test_migrate_명령은_재색인이_필요하면_까닭_코드들과_할_일을_한_줄로_찍는다(
    command_environment: None, empty_database_url: str, capsys: pytest.CaptureFixture[str]
) -> None:
    main(["migrate"])
    capsys.readouterr()
    _alter_current_version(
        empty_database_url, chunking_hash="옛-해시", tokenizer_version="옛-분석기"
    )

    main(["migrate"])

    assert capsys.readouterr().out.splitlines() == [
        f"재색인 필요: default ({_default_knowledge_base_id(empty_database_url)})"
        " (chunker_changed, tokenizer_changed)."
        " 관리자 페이지의 대시보드에서 '재색인 시작'을 누르세요."
    ]


def test_migrate_명령은_지식베이스마다_한_줄씩_찍고_재색인을_스스로_시작하지_않는다(
    command_environment: None, empty_database_url: str, capsys: pytest.CaptureFixture[str]
) -> None:
    main(["migrate"])
    _alter_current_version(empty_database_url, schema_version=0)
    with psycopg.connect(empty_database_url, autocommit=True) as connection:
        connection.execute(
            "INSERT INTO knowledge_bases (id, name, embedding_endpoint, embedding_model,"
            " embedding_dimensions, chunking_strategy, chunk_tokens, chunk_overlap_tokens)"
            " VALUES (gen_random_uuid(), 'second', 'http://tei:80', 'm', 16,"
            " 'structure_first', 512, 0)"
        )
    capsys.readouterr()

    main(["migrate"])

    assert sorted(capsys.readouterr().out.splitlines()) == [
        "색인을 그대로 씁니다: second",
        f"재색인 필요: default ({_default_knowledge_base_id(empty_database_url)})"
        " (schema_changed). 관리자 페이지의 대시보드에서 '재색인 시작'을 누르세요.",
    ]
    with psycopg.connect(empty_database_url, autocommit=True) as connection:
        statuses = connection.execute("SELECT status FROM index_versions").fetchall()
    assert statuses == [("current",)]


def test_migrate_명령은_백업_폴더가_없어도_성공한다(
    command_environment: None,
    empty_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    # compose의 마이그레이션 컨테이너는 백업 볼륨을 붙이지 않는다. 폴더 확인은 서버와 작업자의
    # 몫이다.
    monkeypatch.setenv("RAG_BACKUP_DIR", str(tmp_path / "없는-폴더"))

    main(["migrate"])

    with psycopg.connect(empty_database_url, autocommit=True) as connection:
        count = connection.execute("SELECT count(*) FROM knowledge_bases").fetchone()
    assert count == (1,)


def test_migrate_명령은_임베딩_끝점이_없으면_스키마를_올리기_전에_종료_코드_1이다(
    command_environment: None,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    empty_database_url: str,
) -> None:
    monkeypatch.delenv("RAG_DEFAULT_EMBEDDING_URL")

    with pytest.raises(SystemExit) as caught:
        main(["migrate"])

    assert caught.value.code == 1
    assert "RAG_DEFAULT_EMBEDDING_URL" in capsys.readouterr().err
    with psycopg.connect(empty_database_url, autocommit=True) as connection:
        tables = connection.execute(
            "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public'"
        ).fetchall()
    assert tables == [(0,)]


def test_migrate_명령은_차원이_2000을_넘으면_종료_코드_1이다(
    command_environment: None, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("RAG_DEFAULT_EMBEDDING_DIMENSIONS", "2001")

    with pytest.raises(SystemExit) as caught:
        main(["migrate"])

    assert caught.value.code == 1
    assert "2000" in capsys.readouterr().err


def test_migrate_명령은_리랭커가_없는데_최소_점수가_있으면_변수_이름만_찍고_종료_코드_1이다(
    command_environment: None,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    empty_database_url: str,
) -> None:
    monkeypatch.setenv("RAG_DEFAULT_RERANKER_URL", "")
    monkeypatch.setenv("RAG_DEFAULT_MIN_SCORE", "0.37")

    with pytest.raises(SystemExit) as caught:
        main(["migrate"])

    error = capsys.readouterr().err
    assert caught.value.code == 1
    assert "RAG_DEFAULT_MIN_SCORE" in error
    assert "0.37" not in error
    assert _count(empty_database_url, "knowledge_bases") == 0


def test_migrate_명령은_필수_설정이_없으면_값을_찍지_않고_종료_코드_1이다(
    command_environment: None, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("RAG_ALLOWED_HOSTS")
    monkeypatch.setenv("RAG_DATABASE_URL", "postgresql://user:비밀번호@nowhere/db")

    with pytest.raises(SystemExit) as caught:
        main(["migrate"])

    error = capsys.readouterr().err
    assert caught.value.code == 1
    assert "RAG_ALLOWED_HOSTS" in error
    assert "비밀번호" not in error
