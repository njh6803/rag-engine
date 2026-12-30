"""반영 반복이 밀린 표시를 사본에 반영하고 까닭을 적는 것을 본다(qdrant-search 11, 명세 "밀린
표시를 훑는 반영 반복", 장면 "거절의 까닭", "문서 하나의 잘못된 값", "나눠 보내다 거절당함",
"문서 행이 없어진 뒤").

실제 테스트 PostgreSQL과 Qdrant 위에서 반영 반복을 돌린다.
"""

import asyncio
from dataclasses import replace
from datetime import timedelta
from uuid import UUID

import pytest
import sqlalchemy as sa
from tests.app.test_cleanup import push_source, run_cleanup_at
from tests.support.copy_world import CopyWorld
from tests.support.docx_files import docx_bytes
from tests.support.search_copy import Operation
from tests.support.search_copy_marks import Mark, all_marks

from rag_engine.adapters.postgres.copy_locks import PostgresCopyLocks
from rag_engine.adapters.postgres.engine import create_engine
from rag_engine.app.copy_cycle import Comparison, run_copy_cycle
from rag_engine.app.delete_source import request_source_deletion
from rag_engine.app.ingest import IngestRequest, ingest_document
from rag_engine.domain.errors import CopyFailureReason
from rag_engine.domain.identifiers import new_id

MANY_CHUNKS = 201


async def _marks(copy_world: CopyWorld) -> dict[UUID, Mark]:
    """현재 버전의 표시를 문서로 묶는다."""
    version = copy_world.pipeline.version.id
    return {
        mark.document_id: mark
        for mark in await all_marks(copy_world.pipeline.engine)
        if mark.index_version_id == version
    }


async def _codes(copy_world: CopyWorld) -> dict[UUID, str | None]:
    return {key: mark.failure_code for key, mark in (await _marks(copy_world)).items()}


async def _filled_world(copy_world: CopyWorld, *names: str) -> list[UUID]:
    """사본을 다 채운 뒤 문서를 넣은 세계. 넣은 문서의 표시는 남아 있다."""
    await copy_world.drain()
    return [await copy_world.index(name, f"{name}의 글이다.") for name in names]


async def test_넣은_문서를_사본에_반영하고_표시를_지운다(copy_world: CopyWorld) -> None:
    documents = await _filled_world(copy_world, "규정.docx", "휴가.docx")

    await copy_world.drain()

    stored = await copy_world.stored()
    assert stored == await copy_world.expected()
    assert {values[0] for values in stored.values()} == set(documents)
    assert await all_marks(copy_world.pipeline.engine) == []


async def test_지운_문서의_조각은_사본에서도_지운다(copy_world: CopyWorld) -> None:
    (document, kept) = await _filled_world(copy_world, "규정.docx", "휴가.docx")
    await copy_world.drain()

    await copy_world.pipeline.delete("규정.docx")
    await copy_world.drain()

    stored = await copy_world.stored()
    assert {values[0] for values in stored.values()} == {kept}
    assert document not in await _marks(copy_world)


async def test_조각이_201개인_문서는_나눠_보내_모두_넣는다(copy_world: CopyWorld) -> None:
    (document,) = await _filled_world(copy_world, "규정.docx")
    await copy_world.fill_chunks(document, MANY_CHUNKS)

    await copy_world.drain()

    assert len(await copy_world.stored()) == MANY_CHUNKS
    assert await copy_world.stored() == await copy_world.expected()


async def test_반영하는_사이에_바뀐_문서는_표시가_남아_다시_반영한다(
    copy_world: CopyWorld,
) -> None:
    (document,) = await _filled_world(copy_world, "규정.docx")
    hold = copy_world.faulty.hold(Operation.DELETE_OTHER_CHUNKS)
    first = asyncio.create_task(
        run_copy_cycle(copy_world.deps, comparison=Comparison.NOT_DUE, stopping=_no)
    )
    await hold.entered.wait()
    # 내용을 바꾸면 색인 작업이 멈춰 있는 반복의 사본 잠금을 기다려 끝나지 않는다. 갱신일만 바꾸면
    # 작업 없이 조각 표가 바뀐다.
    await copy_world.pipeline.ingest(
        docx_bytes("규정.docx", "규정.docx의 글이다."),
        "규정.docx",
        updated_at=copy_world.pipeline.clock[0] + timedelta(days=1),
    )
    hold.release.set()
    await first

    assert document in await _marks(copy_world)

    await copy_world.drain()

    assert await copy_world.stored() == await copy_world.expected()


@pytest.mark.parametrize(
    "reason",
    [CopyFailureReason.UNREACHABLE, CopyFailureReason.BAD_KEY, CopyFailureReason.NO_SPACE],
)
async def test_문서와_상관없는_까닭은_남은_표시_모두에_적는다(
    copy_world: CopyWorld, reason: CopyFailureReason
) -> None:
    documents = await _filled_world(copy_world, "규정.docx", "휴가.docx", "출장.docx")
    copy_world.faulty.fail(reason, Operation.UPSERT_CHUNKS)

    await copy_world.drain()

    assert await _codes(copy_world) == {document: reason.value for document in documents}


@pytest.mark.parametrize("reason", [CopyFailureReason.INVALID, CopyFailureReason.REJECTED])
async def test_그_문서의_거절은_그_문서에만_적고_나머지는_반영한다(
    copy_world: CopyWorld, reason: CopyFailureReason
) -> None:
    (bad, good) = await _filled_world(copy_world, "규정.docx", "휴가.docx")
    copy_world.faulty.fail_document(bad, reason)

    await copy_world.drain()

    assert await _codes(copy_world) == {bad: reason.value}
    assert {values[0] for values in (await copy_world.stored()).values()} == {good}


async def test_문서_하나의_까닭은_그_뒤에_닿지_못해도_덮지_않는다(copy_world: CopyWorld) -> None:
    (bad,) = await _filled_world(copy_world, "규정.docx")
    copy_world.faulty.fail_document(bad, CopyFailureReason.REJECTED)
    await copy_world.drain()
    later = await copy_world.index("휴가.docx", "휴가 규정이다.")
    copy_world.faulty.fail(CopyFailureReason.UNREACHABLE, Operation.UPSERT_CHUNKS)

    await copy_world.drain()

    assert await _codes(copy_world) == {
        bad: CopyFailureReason.REJECTED.value,
        later: CopyFailureReason.UNREACHABLE.value,
    }


async def test_조각을_넣는_데_성공하면_남은_표시의_자리_없음을_지운다(
    copy_world: CopyWorld,
) -> None:
    (first,) = await _filled_world(copy_world, "규정.docx")
    copy_world.faulty.fail(CopyFailureReason.NO_SPACE, Operation.UPSERT_CHUNKS)
    await copy_world.drain()
    copy_world.faulty.recover()
    copy_world.faulty.fail_document(first, CopyFailureReason.REJECTED)
    await copy_world.index("휴가.docx", "휴가 규정이다.")

    await copy_world.drain()

    assert await _codes(copy_world) == {first: CopyFailureReason.REJECTED.value}


@pytest.mark.parametrize(
    ("reason", "left"),
    [
        (CopyFailureReason.UNREACHABLE, None),
        (CopyFailureReason.BAD_KEY, None),
        (CopyFailureReason.NO_SPACE, CopyFailureReason.NO_SPACE.value),
    ],
)
async def test_지우기만_성공하면_닿지_못함과_키가_다름만_지워지고_자리_없음은_남는다(
    copy_world: CopyWorld, reason: CopyFailureReason, left: str | None
) -> None:
    (waiting, _) = await _filled_world(copy_world, "규정.docx", "휴가.docx")
    copy_world.faulty.fail(reason, Operation.UPSERT_CHUNKS)
    await copy_world.drain()
    copy_world.faulty.recover()
    await copy_world.pipeline.delete("휴가.docx")

    # 다른 작업자가 첫 문서의 사본 잠금을 쥔 모양이라 지운 문서만 반영된다.
    async with copy_world.deps.locks.try_hold(waiting) as held:
        assert held
        await copy_world.drain()

    assert await _codes(copy_world) == {waiting: left}


async def test_모든_문서의_값이_거절당하면_다_채운_것으로_보지_않는다(
    copy_world: CopyWorld,
) -> None:
    first = await copy_world.index("규정.docx")
    second = await copy_world.index("휴가.docx", "휴가 규정이다.")
    copy_world.faulty.fail_document(first, CopyFailureReason.INVALID)
    copy_world.faulty.fail_document(second, CopyFailureReason.INVALID)

    await copy_world.drain()

    state = await copy_world.state()
    assert state is not None
    assert state.filled_at is None


async def test_문서_하나의_값만_거절당하면_채우기가_끝나고_그_문서만_남는다(
    copy_world: CopyWorld,
) -> None:
    bad = await copy_world.index("규정.docx")
    good = await copy_world.index("휴가.docx", "휴가 규정이다.")
    copy_world.faulty.fail_document(bad, CopyFailureReason.INVALID)

    await copy_world.drain()

    state = await copy_world.state()
    assert state is not None
    assert state.filled_at is not None
    assert await _codes(copy_world) == {bad: CopyFailureReason.INVALID.value}
    assert {values[0] for values in (await copy_world.stored()).values()} == {good}


async def test_그_밖의_거절이_남으면_채우기가_끝나지_않는다(copy_world: CopyWorld) -> None:
    bad = await copy_world.index("규정.docx")
    broken = await copy_world.index("휴가.docx", "휴가 규정이다.")
    await copy_world.index("출장.docx", "출장 규정이다.")
    copy_world.faulty.fail_document(bad, CopyFailureReason.INVALID)
    copy_world.faulty.fail_document(broken, CopyFailureReason.REJECTED)

    await copy_world.drain()

    state = await copy_world.state()
    assert state is not None
    assert state.filled_at is None


async def test_마지막_요청만_거절당하면_사본에_그_문서의_조각이_하나도_없다(
    copy_world: CopyWorld,
) -> None:
    (document,) = await _filled_world(copy_world, "규정.docx")
    await copy_world.fill_chunks(document, MANY_CHUNKS)
    copy_world.faulty.fail_document(document, CopyFailureReason.INVALID, after=1)

    await copy_world.drain()

    assert await copy_world.stored() == {}
    assert await _codes(copy_world) == {document: CopyFailureReason.INVALID.value}


async def test_거절_뒤의_지우기까지_실패하면_지우지_못한_까닭을_적고_다_채우지_않는다(
    copy_world: CopyWorld,
) -> None:
    document = await copy_world.index("규정.docx")
    await copy_world.index("휴가.docx", "휴가 규정이다.")
    await copy_world.fill_chunks(document, MANY_CHUNKS)
    copy_world.faulty.fail_document(document, CopyFailureReason.INVALID, after=1)
    copy_world.faulty.fail_document(
        document, CopyFailureReason.UNREACHABLE, Operation.DELETE_OTHER_CHUNKS
    )

    await copy_world.drain()

    assert (await _codes(copy_world))[document] == CopyFailureReason.UNREACHABLE.value
    state = await copy_world.state()
    assert state is not None
    assert state.filled_at is None


async def test_값이_잘못됨이_적힌_문서를_다시_넣다_지우지_못하면_그_까닭으로_바꾼다(
    copy_world: CopyWorld,
) -> None:
    (document,) = await _filled_world(copy_world, "규정.docx")
    copy_world.faulty.fail_document(document, CopyFailureReason.INVALID)
    await copy_world.drain()
    copy_world.faulty.recover()
    copy_world.faulty.fail_document(document, CopyFailureReason.INVALID)
    copy_world.faulty.fail_document(
        document, CopyFailureReason.REJECTED, Operation.DELETE_OTHER_CHUNKS
    )
    copy_world.pipeline.clock[0] += timedelta(minutes=2)

    await copy_world.drain()

    assert await _codes(copy_world) == {document: CopyFailureReason.REJECTED.value}


async def test_컬렉션을_만들지_못한_까닭을_사본의_줄과_남은_표시에_적고_만들면_지운다(
    copy_world: CopyWorld,
) -> None:
    document = await copy_world.index("규정.docx")
    copy_world.faulty.fail(CopyFailureReason.UNREACHABLE, Operation.CREATE_COLLECTION)

    await copy_world.drain()

    state = await copy_world.state()
    assert state is not None
    assert state.rejection_code == CopyFailureReason.UNREACHABLE.value
    assert state.rejected_at == copy_world.pipeline.clock[0]
    assert await _codes(copy_world) == {document: CopyFailureReason.UNREACHABLE.value}

    copy_world.faulty.recover()
    copy_world.faulty.fail(CopyFailureReason.REJECTED, Operation.UPSERT_CHUNKS)
    await copy_world.drain()

    state = await copy_world.state()
    assert state is not None
    assert state.rejection_code is None
    assert state.rejected_at is None
    assert await _codes(copy_world) == {document: CopyFailureReason.REJECTED.value}


async def test_정리_작업이_원천을_완전히_지운_뒤에도_사본의_조각을_지운다(
    copy_world: CopyWorld,
) -> None:
    pipeline = copy_world.pipeline
    source = await push_source(pipeline, "사내")
    result = await ingest_document(
        pipeline.unit_of_work,
        pipeline.blob_store,
        IngestRequest(
            filename="규정.docx",
            data=docx_bytes("규정", "원천에서 지울 글이다."),
            key=None,
            group=None,
            metadata={},
            updated_at=None,
            source=source.name,
        ),
        request_id=new_id(),
        now=pipeline.clock[0],
        max_upload_bytes=10 * 1024 * 1024,
    )
    await copy_world.work()
    await copy_world.drain()
    assert await copy_world.stored() != {}

    await request_source_deletion(
        pipeline.unit_of_work, source.name, request_id=new_id(), now=pipeline.clock[0]
    )
    await copy_world.work()
    await run_cleanup_at(pipeline, days_later=31)

    async with pipeline.engine.connect() as connection:
        left = await connection.scalar(
            sa.text("SELECT count(*) FROM documents WHERE id = :document"),
            {"document": result.document_id},
        )
    assert left == 0
    assert result.document_id in await _marks(copy_world)

    await copy_world.drain()

    assert await copy_world.stored() == {}
    assert await all_marks(pipeline.engine) == []


def _no() -> bool:
    return False


async def test_넣은_값이_조각_표와_다르면_번호가_같아도_표시를_둔다(copy_world: CopyWorld) -> None:
    (document,) = await _filled_world(copy_world, "규정.docx")
    hold = copy_world.faulty.hold(Operation.DELETE_OTHER_CHUNKS)
    first = asyncio.create_task(
        run_copy_cycle(copy_world.deps, comparison=Comparison.NOT_DUE, stopping=_no)
    )
    await hold.entered.wait()
    # 표시를 남기지 않고 조각의 값만 달라진 모양이다. 어댑터의 길로는 만들 수 없어 SQL로 고친다.
    async with copy_world.pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text(
                "UPDATE chunks SET updated_at = updated_at + interval '1 second'"
                " WHERE document_id = :document"
            ),
            {"document": document},
        )
    hold.release.set()

    await first

    assert document in await _marks(copy_world)


async def test_사본_잠금의_연결에_닿지_못하면_남은_문서를_두고_쉰다(copy_world: CopyWorld) -> None:
    await _filled_world(copy_world, *(f"{number}.docx" for number in range(6)))
    unreachable = create_engine("postgresql://user:secret@127.0.0.1:1/nothing?connect_timeout=2")

    try:
        report = await run_copy_cycle(
            replace(copy_world.deps, locks=PostgresCopyLocks(unreachable)),
            comparison=Comparison.NOT_DUE,
            stopping=_no,
        )
    finally:
        await unreachable.dispose()

    assert report.resting
    # 함께 도는 넷이 한 번씩만 해 보고 멈춘다.
    assert len(report.errors) <= 4
