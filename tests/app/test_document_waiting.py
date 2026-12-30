"""검색 사본(Qdrant)이 조각을 받기 전의 문서가 화면과 `ingest --wait`에 어떻게 보이는지
(qdrant-search 티켓 17, 명세의 장면 "문서의 상태와 한 줄", "닿지 않음", "끝나기를 기다리는 명령",
"문서 하나의 잘못된 값").

실제 테스트 PostgreSQL과 Qdrant 위에서 색인 작업과 반영 반복을 돌려 표시를 만든다. Qdrant가 멈추거나
거절하는 것은 `FaultySearchCopy`가 만든다. 표시 모양마다의 상태와 한 줄은
`test_document_notice.py`의 표가 본다.
"""

import asyncio
from collections.abc import Awaitable, Callable
from uuid import UUID

import pytest
import sqlalchemy as sa
from tests.support.copy_world import CopyWorld
from tests.support.reindex import set_chunk_tokens, start
from tests.support.search_copy import Operation

from rag_engine.app.admin_queries import get_document_report
from rag_engine.app.await_documents import WaitStatus, WaitUntil, wait_for_documents
from rag_engine.app.reflect_marks import reflect_marks
from rag_engine.domain.entities import CopyWaiting, DocumentNotice, OverallStatus
from rag_engine.domain.errors import CopyFailureReason

POLL_SECONDS = 1.0
# 붙잡아 둔 요청을 기다리는 상한. 결함이 있으면 시험이 매달리지 않고 실패한다.
HOLD_SECONDS = 60.0


class _Clock:
    """잠을 자면 시계가 그만큼 가는 가짜 시계. 잠이 불린 횟수를 센다. 기다림이 끝나지 않는 결함이
    있으면 시험이 매달리지 않고 실패한다."""

    def __init__(self, on_sleep: Callable[[int], Awaitable[None]] | None = None) -> None:
        self.now = 0.0
        self.sleeps = 0
        self._on_sleep = on_sleep

    def monotonic(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.now += seconds
        self.sleeps += 1
        assert self.sleeps <= 20, "기다림이 끝나지 않는다"
        if self._on_sleep is not None:
            await self._on_sleep(self.sleeps)


async def _wait(
    world: CopyWorld,
    *document_ids: UUID,
    clock: _Clock,
    timeout_seconds: float = 0.0,
    until: WaitUntil = WaitUntil.REFLECTED,
) -> tuple[WaitStatus, list[UUID]]:
    """기다림의 결과와 검색 저장소가 거절한 문서를 낸다. 색인이 실패한 문서는 없어야 한다."""
    outcome = await wait_for_documents(
        world.pipeline.unit_of_work,
        document_ids,
        poll_seconds=POLL_SECONDS,
        timeout_seconds=timeout_seconds,
        sleep=clock.sleep,
        monotonic=clock.monotonic,
        until=until,
    )
    assert not outcome.failed
    return outcome.status, list(outcome.copy_rejected)


def _draining_clock(world: CopyWorld) -> _Clock:
    """자는 동안 반영 반복이 남은 표시를 모두 반영하는 시계."""

    async def reflect(sleeps: int) -> None:
        await world.drain()

    return _Clock(reflect)


async def _seen(
    world: CopyWorld, document_id: UUID
) -> tuple[OverallStatus, DocumentNotice | None, list[CopyWaiting | None]]:
    report = await get_document_report(world.pipeline.unit_of_work, document_id)
    return (
        report.overall_status,
        report.notice,
        [index.copy_waiting for index in report.indexes],
    )


async def test_처음_넣은_문서는_사본에_반영될_때까지_수집_중이다(copy_world: CopyWorld) -> None:
    document = await copy_world.index("규정.docx")

    before = await _seen(copy_world, document)
    await copy_world.drain()
    after = await _seen(copy_world, document)

    assert before == (OverallStatus.INGESTING, None, [CopyWaiting.QUEUED])
    assert after == (OverallStatus.INDEXED, None, [None])


async def test_닿지_않으면_까닭을_말하고_돌아오면_저절로_마친다(copy_world: CopyWorld) -> None:
    copy_world.faulty.fail(CopyFailureReason.UNREACHABLE)
    document = await copy_world.index("규정.docx")
    await copy_world.drain()

    stopped = await _seen(copy_world, document)
    copy_world.faulty.recover()
    await copy_world.drain()
    back = await _seen(copy_world, document)

    assert stopped == (
        OverallStatus.INGESTING,
        DocumentNotice.WAITING_UNREACHABLE,
        [CopyWaiting.UNREACHABLE],
    )
    assert back == (OverallStatus.INDEXED, None, [None])


async def test_자리가_없으면_자리가_나기를_기다린다고_말한다(copy_world: CopyWorld) -> None:
    copy_world.faulty.fail(CopyFailureReason.NO_SPACE, Operation.UPSERT_CHUNKS)
    document = await copy_world.index("규정.docx")
    await copy_world.drain()

    seen = await _seen(copy_world, document)

    assert seen == (
        OverallStatus.INGESTING,
        DocumentNotice.WAITING_NO_SPACE,
        [CopyWaiting.NO_SPACE],
    )


async def test_한_문서만_값이_거절되면_그_문서만_수집_중이다(copy_world: CopyWorld) -> None:
    await copy_world.index("첫째.docx")
    await copy_world.drain()
    broken = await copy_world.index("둘째.docx", "출장비는 실비로 정산한다.")
    copy_world.faulty.fail_document(broken, CopyFailureReason.INVALID)
    fine = await copy_world.index("셋째.docx", "교육비는 분기마다 신청한다.")
    await copy_world.drain()

    assert await _seen(copy_world, broken) == (
        OverallStatus.INGESTING,
        DocumentNotice.WAITING_REFUSED,
        [CopyWaiting.REJECTED],
    )
    assert await _seen(copy_world, fine) == (OverallStatus.INDEXED, None, [None])


async def test_사본을_다시_채우는_동안_있던_문서는_성공_그대로다(copy_world: CopyWorld) -> None:
    old = await copy_world.index("첫째.docx")
    await copy_world.drain()

    # 사본을 잃어 다시 채우는데 Qdrant가 받지 않는다.
    await copy_world.forget_fill()
    copy_world.faulty.fail(CopyFailureReason.UNREACHABLE, Operation.UPSERT_CHUNKS)
    await copy_world.drain()
    new = await copy_world.index("둘째.docx", "출장비는 실비로 정산한다.")
    await copy_world.drain()

    assert await _seen(copy_world, old) == (OverallStatus.INDEXED, None, [None])
    assert await _seen(copy_world, new) == (
        OverallStatus.INGESTING,
        DocumentNotice.WAITING_UNREACHABLE,
        [CopyWaiting.UNREACHABLE],
    )


async def test_기다림은_사본에_반영되면_끝난다(copy_world: CopyWorld) -> None:
    copy_world.faulty.fail(CopyFailureReason.UNREACHABLE)
    document = await copy_world.index("규정.docx")
    await copy_world.drain()

    async def come_back(sleeps: int) -> None:
        if sleeps == 2:
            copy_world.faulty.recover()
        await copy_world.drain()

    clock = _Clock(come_back)

    status, rejected = await _wait(copy_world, document, clock=clock)

    assert (status, rejected) == (WaitStatus.FINISHED, [])
    assert clock.sleeps == 2, f"{clock.sleeps}번 잤다(사본에 반영될 때까지 두 번)"


async def test_닿지_않는_채_한도가_지나면_시간_초과다(copy_world: CopyWorld) -> None:
    copy_world.faulty.fail(CopyFailureReason.UNREACHABLE)
    document = await copy_world.index("규정.docx")
    await copy_world.drain()

    status, rejected = await _wait(
        copy_world, document, clock=_Clock(), timeout_seconds=3 * POLL_SECONDS
    )

    assert (status, rejected) == (WaitStatus.TIMED_OUT, [])


async def test_값이_거절된_문서는_더_기다리지_않고_실패다(copy_world: CopyWorld) -> None:
    broken = await copy_world.index("첫째.docx")
    copy_world.faulty.fail_document(broken, CopyFailureReason.INVALID)
    await copy_world.drain()
    clock = _Clock()

    status, rejected = await _wait(copy_world, broken, clock=clock)

    assert (status, rejected) == (WaitStatus.FINISHED, [broken])
    assert clock.sleeps == 0


async def test_거절됐던_문서를_고쳐_넣으면_옛_거절로_끝내지_않고_반영을_기다린다(
    copy_world: CopyWorld,
) -> None:
    document = await copy_world.index("첫째.docx")
    copy_world.faulty.fail_document(document, CopyFailureReason.INVALID)
    await copy_world.drain()
    copy_world.faulty.recover()
    # 거절을 적은 지 1분이 지나지 않았어도, 내용이 바뀐 표시는 바로 다시 넣어 본다.
    assert await copy_world.index("첫째.docx", "출장비는 실비로 정산한다.") == document

    status, rejected = await _wait(copy_world, document, clock=_draining_clock(copy_world))

    assert (status, rejected) == (WaitStatus.FINISHED, [])
    assert await _seen(copy_world, document) == (OverallStatus.INDEXED, None, [None])


@pytest.mark.parametrize(
    "reason",
    [CopyFailureReason.INVALID, CopyFailureReason.REJECTED],
    ids=["값이 잘못됨", "그 밖의 거절"],
)
async def test_옛_내용의_거절이_고쳐_넣은_뒤에_적혀도_새_내용을_거절로_끝내지_않는다(
    copy_world: CopyWorld, reason: CopyFailureReason
) -> None:
    document = await copy_world.index("첫째.docx")
    # 한 번 반영해 컬렉션을 만든다. 그 뒤에 고쳐 넣어 다시 보낼 표시를 남긴다.
    await copy_world.drain()
    assert await copy_world.index("첫째.docx", "숙박비는 상한이 있다.") == document
    copy_world.faulty.fail_document(document, reason)
    hold = copy_world.faulty.hold(Operation.UPSERT_CHUNKS)
    async with asyncio.timeout(HOLD_SECONDS):
        reflecting = asyncio.create_task(reflect_marks(copy_world.deps, stopping=lambda: False))
        await hold.entered.wait()
        # 옛 내용을 보내는 요청이 나가 있는 동안 조각이 바뀐다. 그 뒤에 옛 거절이 적힌다. 내용을
        # 고쳐 넣으면 색인 작업이 멈춰 있는 반복의 사본 잠금을 기다려 끝나지 않으므로, 작업 없이
        # 조각만 갈아 끼운다.
        await copy_world.fill_chunks(document, 1)
        hold.release.set()
        await reflecting
    copy_world.faulty.recover()

    status, rejected = await _wait(copy_world, document, clock=_draining_clock(copy_world))

    assert (status, rejected) == (WaitStatus.FINISHED, [])
    assert await _seen(copy_world, document) == (OverallStatus.INDEXED, None, [None])


async def test_만드는_중인_버전의_표시는_기다리지_않는다(copy_world: CopyWorld) -> None:
    document = await copy_world.index("규정.docx")
    await copy_world.drain()
    await set_chunk_tokens(copy_world.pipeline)
    building = (await start(copy_world.pipeline)).index_version_id
    # 재색인 작업을 돌리면 바로 전환되므로 그 작업은 지우고 만드는 중인 버전의 표시를 직접 남긴다.
    async with copy_world.pipeline.engine.begin() as connection:
        await connection.execute(sa.text("DELETE FROM jobs WHERE status = 'queued'"))
        await connection.execute(
            sa.text(
                "INSERT INTO search_copy_marks (document_id, index_version_id,"
                " left_by_filling, left_by_chunk_change, first_marked_at)"
                " VALUES (:document, :version, false, true, now())"
            ),
            {"document": document, "version": building},
        )
    clock = _Clock()

    marked = await _seen(copy_world, document)
    status, rejected = await _wait(copy_world, document, clock=clock)

    assert marked[2] == [None, CopyWaiting.QUEUED]
    assert (status, rejected) == (WaitStatus.FINISHED, [])
    assert clock.sleeps == 0


async def test_작업만_기다리면_표시가_남아도_끝난다(copy_world: CopyWorld) -> None:
    document = await copy_world.index("규정.docx")
    clock = _Clock()

    status, rejected = await _wait(copy_world, document, clock=clock, until=WaitUntil.INDEXED)

    assert (status, rejected) == (WaitStatus.FINISHED, [])
    assert clock.sleeps == 0
