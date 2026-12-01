"""동기화 취소와 진행을 관리 API로 보는 시험(admin 티켓 07, 명세 "동기화 취소", "동기화의 진행",
Testing Decisions ①).

서버는 실제 uvicorn이고 데이터베이스는 `pipeline`의 것을 함께 쓴다. 작업자는 같은 데이터베이스에
붙여 시험 프로세스 안에서 돌리고, 시계는 가짜(`pipeline.clock`)이며 원천의 폴더는 항목마다 멈출 수
있는 가짜(`tests/support/gated_connectors.py`)다. 요청은 모두 HTTP로 보내고 결과는 응답과
데이터베이스의 작업 행으로 본다.
"""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from importlib.metadata import EntryPoint
from uuid import UUID

import httpx
import pytest
import sqlalchemy as sa
from tests.harness import RunningServer
from tests.support.docx_files import docx_bytes
from tests.support.gated_connectors import AfterCommitUnitOfWork, GatedFolder, GatedRegistry
from tests.support.hanging_connectors import World
from tests.support.pipeline import LEASE_SECONDS, Pipeline
from tests.support.pull_source_http import SOURCES, request
from tests.support.scripted_connectors import ScriptedFolder, ScriptedRegistry
from tests.support.sync_world import make_pull_source

from rag_engine.adapters.connectors.registry import (
    CONNECTOR_ENTRY_POINT_GROUP,
    EntryPointConnectorRegistry,
)
from rag_engine.adapters.postgres.bootstrap import issue_bootstrap_token
from rag_engine.app.signing_key import ensure_signing_key
from rag_engine.domain.connectors import ConnectorError, ConnectorFailureReason
from rag_engine.domain.entities import Document, Source, SourceKind
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import ConnectorRegistry
from rag_engine.worker.processing import run_once

DEADLINE_SECONDS = 60.0
FIVE_SECONDS = timedelta(seconds=5)
HUNG_ENTRY = EntryPoint(
    name="planned",
    value="tests.support.hanging_connectors:create_planned",
    group=CONNECTOR_ENTRY_POINT_GROUP,
)


@pytest.fixture
async def api(
    pipeline: Pipeline,
    run_server: Callable[..., RunningServer],
    empty_database_url: str,
) -> RunningServer:
    """`pipeline`의 데이터베이스에 붙은 서버. 토큰은 그 데이터베이스에 따로 발급한다. 시계는 요청이
    넣는 작업의 `run_after`(진짜 현재 시각)보다 뒤로 둔다."""
    pipeline.clock[0] = datetime.now(UTC) + timedelta(minutes=1)
    # 서버는 서명 키가 없으면 뜨지 않는다. `pipeline`의 데이터베이스는 스키마만 올린 것이라 키를
    # 넣는다.
    await ensure_signing_key(pipeline.unit_of_work, datetime.now(UTC))
    # `run_server`는 안에서 동기 함수로 토큰을 만든다. 이벤트 루프가 도는 이 픽스처에서는 스레드로
    # 부른다.
    server = await asyncio.to_thread(run_server, database_url=empty_database_url)
    issued = await asyncio.to_thread(issue_bootstrap_token, server.settings, "취소 시험")
    assert issued is not None
    return replace(server, admin_token=issued.raw)


def _docx(title: str) -> bytes:
    return docx_bytes(title, f"{title}의 본문이다.")


def _post_sync(api: RunningServer, name: str = "wiki") -> str:
    response = request(api, "POST", f"{SOURCES}/{name}/sync")
    assert response.status_code == 202
    return str(response.json()["sync_record_id"])


def _cancel(api: RunningServer, record_id: str | UUID, name: str = "wiki") -> httpx.Response:
    return request(api, "POST", f"{SOURCES}/{name}/sync-records/{record_id}/cancel")


def _record(api: RunningServer, record_id: str, name: str = "wiki") -> dict[str, object]:
    response = request(api, "GET", f"{SOURCES}/{name}/sync-records/{record_id}")
    assert response.status_code == 200
    body: dict[str, object] = response.json()
    return body


def _problem(response: httpx.Response) -> tuple[int, object]:
    return response.status_code, response.json()["code"]


def _start_worker(
    pipeline: Pipeline,
    registry: ConnectorRegistry,
    *,
    unit_of_work: AfterCommitUnitOfWork | None = None,
    source_read_timeout_seconds: float = 600.0,
) -> asyncio.Task[int]:
    deps = pipeline.deps(
        connectors=registry,
        unit_of_work=unit_of_work,
        source_read_timeout_seconds=source_read_timeout_seconds,
    )
    return asyncio.create_task(
        run_once(deps, worker_id="worker-cancel", lease_seconds=LEASE_SECONDS)
    )


async def _finish(worker: asyncio.Task[int]) -> None:
    await asyncio.wait_for(worker, DEADLINE_SECONDS)


async def _wait_closed(api: RunningServer, record_id: str) -> None:
    """그 기록이 끝난(성공이나 실패) 때까지 HTTP로 읽으며 기다린다. 가져오는 원천의 문서는 색인
    작업도 커넥터로 원본을 다시 읽으므로, 동기화가 닫힌 뒤에 가짜 커넥터를 활짝 열어 둘 때 쓴다."""

    async def closed() -> bool:
        return _record(api, record_id)["status"] not in ("queued", "running")

    await _wait_until(closed)


async def _sync_to_end(
    api: RunningServer, pipeline: Pipeline, registry: ConnectorRegistry
) -> dict[str, object]:
    """동기화를 요청하고 작업자가 끝까지 돌게 한 뒤 그 기록을 HTTP로 읽는다."""
    record_id = _post_sync(api)
    await _finish(_start_worker(pipeline, registry))
    return _record(api, record_id)


async def _seed(api: RunningServer, pipeline: Pipeline, files: dict[str, bytes]) -> Source:
    """원천 `wiki`를 만들고 파일들을 동기화해 문서로 넣어 둔다."""
    source = await make_pull_source(pipeline, name="wiki")
    folder = GatedFolder()
    for key, data in files.items():
        folder.put(key, data)
    folder.open_all()
    first = await _sync_to_end(api, pipeline, GatedRegistry(folder))
    assert first["status"] == "succeeded"
    return source


async def _document(pipeline: Pipeline, source: Source, key: str) -> Document | None:
    async with pipeline.unit_of_work.begin() as transaction:
        return await transaction.documents.get_by_key(source.id, key)


async def _is_live(pipeline: Pipeline, source: Source, key: str) -> bool:
    document = await _document(pipeline, source, key)
    return document is not None and document.deleted_at is None


async def _last_sync_job(pipeline: Pipeline) -> tuple[str, str | None, int]:
    async with pipeline.engine.connect() as connection:
        row = (
            await connection.execute(
                sa.text(
                    "SELECT status, last_error_code, attempts FROM jobs"
                    " WHERE kind = 'sync_source' ORDER BY id DESC LIMIT 1"
                )
            )
        ).one()
    return row[0], row[1], row[2]


async def _wait_until(check: Callable[[], Awaitable[bool]]) -> None:
    async with asyncio.timeout(DEADLINE_SECONDS):
        while not await check():
            await asyncio.sleep(0.05)


async def _nothing_left_to_run(pipeline: Pipeline, registry: ConnectorRegistry) -> bool:
    """작업 대기열에 꺼낼 작업이 더는 없다(취소로 끝난 작업을 다시 돌리지 않는다)."""
    worker = _start_worker(pipeline, registry)
    await _finish(worker)
    return worker.result() == 0


async def test_대기_중인_동기화를_취소하면_곧바로_취소로_닫히고_작업자가_돌지_않는다(
    api: RunningServer, pipeline: Pipeline
) -> None:
    await make_pull_source(pipeline, name="wiki")
    record_id = _post_sync(api)

    response = _cancel(api, record_id)

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == record_id
    assert (body["status"], body["failure_code"]) == ("failed", "sync_cancelled")
    assert body["finished_at"] is not None
    assert body["cancel_requested_at"] is not None
    assert await _last_sync_job(pipeline) == ("failed", "sync_cancelled", 0)
    folder = ScriptedFolder()
    assert await _nothing_left_to_run(pipeline, ScriptedRegistry(folder))
    assert folder.fetches == []
    assert _record(api, record_id) == body


async def test_도는_동기화를_취소하면_표시만_적히고_5초_뒤_확인에서_끝나며_다시_돌지_않는다(
    api: RunningServer, pipeline: Pipeline
) -> None:
    source = await _seed(
        api, pipeline, {"남김.docx": _docx("남김"), "사라짐.docx": _docx("사라짐")}
    )
    folder = GatedFolder()
    folder.put("남김.docx", _docx("남김"))
    folder.put("새1.docx", _docx("새1"))
    folder.put("새2.docx", _docx("새2"))
    registry = GatedRegistry(folder)
    record_id = _post_sync(api)
    worker = _start_worker(pipeline, registry)
    assert await folder.wait_arrived() == "새1.docx"

    running = _record(api, record_id)
    first = _cancel(api, record_id)
    second = _cancel(api, record_id)

    assert (running["status"], running["cancel_requested_at"]) == ("running", None)
    assert first.status_code == second.status_code == 200
    assert first.json()["status"] == "running"
    assert first.json()["cancel_requested_at"] is not None
    assert second.json()["cancel_requested_at"] == first.json()["cancel_requested_at"]
    pipeline.clock[0] += FIVE_SECONDS
    folder.allow()
    await _wait_closed(api, record_id)
    folder.open_all()
    await _finish(worker)
    done = _record(api, record_id)
    assert (done["status"], done["failure_code"]) == ("failed", "sync_cancelled")
    assert (done["listed"], done["processed"], done["added"], done["deleted"]) == (3, 2, 1, 0)
    # 동기화가 닫힌 뒤 같은 작업자가 `새1.docx`의 색인 작업을 꺼내 한 번 더 읽는다. 읽은 순서와
    # 횟수가 아니라 읽은 파일의 집합을 본다(그 색인 작업이 언제 끼는지는 시계에 달렸다).
    assert set(folder.fetches) == {"새1.docx"}
    assert await _is_live(pipeline, source, "새1.docx")
    assert await _document(pipeline, source, "새2.docx") is None
    assert await _is_live(pipeline, source, "사라짐.docx")
    assert await _last_sync_job(pipeline) == ("failed", "sync_cancelled", 1)
    assert await _nothing_left_to_run(pipeline, registry)


async def test_삭제_반영을_시작하기_직전에도_표시를_보고_하나도_지우지_않는다(
    api: RunningServer, pipeline: Pipeline
) -> None:
    source = await _seed(
        api,
        pipeline,
        {"남김.docx": _docx("남김"), "사라짐1.docx": _docx("사라짐1"), "사라짐2.docx": _docx("2")},
    )
    folder = GatedFolder()
    folder.put("남김.docx", _docx("남김"))
    folder.put("새.docx", _docx("새"))
    record_id = _post_sync(api)
    worker = _start_worker(pipeline, GatedRegistry(folder))
    assert await folder.wait_arrived() == "새.docx"
    assert _cancel(api, record_id).status_code == 200

    folder.allow()
    await _wait_closed(api, record_id)
    folder.open_all()
    await _finish(worker)

    done = _record(api, record_id)
    assert (done["status"], done["failure_code"]) == ("failed", "sync_cancelled")
    assert (done["added"], done["deleted"]) == (1, 0)
    assert await _is_live(pipeline, source, "사라짐1.docx")
    assert await _is_live(pipeline, source, "사라짐2.docx")


async def test_삭제_반영_도중에_취소하면_그때까지_지운_문서만_지워진_채_남는다(
    api: RunningServer, pipeline: Pipeline
) -> None:
    keys = ["남김.docx", "사라짐1.docx", "사라짐2.docx", "사라짐3.docx"]
    source = await _seed(api, pipeline, {key: _docx(key) for key in keys})
    folder = GatedFolder()
    folder.put("남김.docx", _docx("남김.docx"))
    folder.open_all()
    uow = AfterCommitUnitOfWork(pipeline.unit_of_work)
    paused, release = asyncio.Event(), asyncio.Event()

    async def pause_after_first_deletion() -> None:
        if paused.is_set():
            return
        async with pipeline.engine.connect() as connection:
            deleted = await connection.scalar(
                sa.text("SELECT count(*) FROM documents WHERE deleted_at IS NOT NULL")
            )
        if deleted:
            pipeline.clock[0] += FIVE_SECONDS
            paused.set()
            await release.wait()

    uow.hook = pause_after_first_deletion
    record_id = _post_sync(api)
    worker = _start_worker(pipeline, GatedRegistry(folder), unit_of_work=uow)
    await asyncio.wait_for(paused.wait(), DEADLINE_SECONDS)
    assert _cancel(api, record_id).status_code == 200

    release.set()
    await _finish(worker)

    done = _record(api, record_id)
    assert (done["status"], done["failure_code"]) == ("failed", "sync_cancelled")
    assert done["deleted"] == 1
    live = [key for key in keys[1:] if await _is_live(pipeline, source, key)]
    assert len(live) == 2


async def test_취소한_원천을_다시_동기화하면_새_동기화는_취소되지_않고_끝난다(
    api: RunningServer, pipeline: Pipeline
) -> None:
    await make_pull_source(pipeline, name="wiki")
    folder = GatedFolder()
    folder.put("규정.docx", _docx("규정"))
    folder.open_all()
    cancelled = _post_sync(api)
    assert _cancel(api, cancelled).status_code == 200

    later = await _sync_to_end(api, pipeline, GatedRegistry(folder))

    assert later["id"] != cancelled
    assert (later["status"], later["failure_code"], later["cancel_requested_at"]) == (
        "succeeded",
        None,
        None,
    )
    assert (later["listed"], later["processed"], later["added"]) == (1, 1, 1)


async def test_끝난_동기화와_밀어_넣는_원천과_지운_원천의_취소는_코드가_저마다_다른_409다(
    api: RunningServer, pipeline: Pipeline
) -> None:
    await _seed(api, pipeline, {"규정.docx": _docx("규정")})
    succeeded = str(
        request(api, "GET", f"{SOURCES}/wiki/sync-records").json()["sync_records"][0]["id"]
    )
    queued = _post_sync(api)
    assert _cancel(api, queued).status_code == 200
    stranger = str(new_id())

    finished = _cancel(api, succeeded)
    already_closed = _cancel(api, queued)
    push = _cancel(api, stranger, "default")
    missing_source = _cancel(api, stranger, "없는원천")
    missing_record = _cancel(api, stranger)
    deleted = request(api, "DELETE", f"{SOURCES}/wiki")
    after_deleted = _cancel(api, succeeded)

    assert _problem(finished) == (409, "sync_not_running")
    assert _problem(already_closed) == (409, "sync_not_running")
    assert _problem(push) == (409, "wrong_source_kind")
    assert _problem(missing_source) == (404, "source_not_found")
    assert _problem(missing_record) == (404, "sync_record_not_found")
    assert deleted.status_code == 202
    assert _problem(after_deleted) == (409, "source_deleted")


async def test_다른_원천의_기록을_취소하려_하면_404_sync_record_not_found다(
    api: RunningServer, pipeline: Pipeline
) -> None:
    await make_pull_source(pipeline, name="wiki")
    other = Source(
        new_id(),
        "회의록",
        SourceKind.PULL,
        pipeline.clock[0],
        connector="server_path",
        config={"folder": "x"},
        group_id=pipeline.group.id,
    )
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.catalog.create_source(other)
    mine = _post_sync(api)

    response = _cancel(api, mine, "회의록")

    assert _problem(response) == (404, "sync_record_not_found")
    assert _record(api, mine)["status"] == "queued"


async def test_도는_동기화의_기록을_5초_간격으로_읽으면_처리한_수가_늘다_목록의_수와_같아진다(
    api: RunningServer, pipeline: Pipeline
) -> None:
    await make_pull_source(pipeline, name="wiki")
    folder = GatedFolder()
    for key in ("가.docx", "나.docx", "다.docx"):
        folder.put(key, _docx(key))
    record_id = _post_sync(api)
    worker = _start_worker(pipeline, GatedRegistry(folder))
    await folder.wait_arrived()
    started = _record(api, record_id)

    folder.allow()
    await folder.wait_arrived()
    within_five_seconds = _record(api, record_id)
    pipeline.clock[0] += FIVE_SECONDS
    folder.allow()
    await folder.wait_arrived()
    after_five_seconds = _record(api, record_id)
    folder.open_all()
    await _finish(worker)
    done = _record(api, record_id)

    # 진행은 5초마다 적으므로 첫 쓰기 전에는 목록의 건수를 아직 모른다.
    assert (started["status"], started["listed"], started["processed"]) == ("running", None, 0)
    assert (within_five_seconds["listed"], within_five_seconds["processed"]) == (None, 0)
    assert (after_five_seconds["listed"], after_five_seconds["processed"]) == (3, 2)
    assert (done["status"], done["listed"], done["processed"]) == ("succeeded", 3, 3)


async def test_표시를_보기_전에_다른_까닭으로_실패한_동기화도_취소로_닫힌다(
    api: RunningServer, pipeline: Pipeline
) -> None:
    await make_pull_source(pipeline, name="wiki")
    folder = ScriptedFolder(list_error=ConnectorError(ConnectorFailureReason.UNREADABLE))
    uow = AfterCommitUnitOfWork(pipeline.unit_of_work)
    record_id = _post_sync(api)
    requested = False

    async def cancel_once_running() -> None:
        nonlocal requested
        if requested or _record(api, record_id)["status"] != "running":
            return
        requested = True
        assert _cancel(api, record_id).status_code == 200

    uow.hook = cancel_once_running
    await _finish(_start_worker(pipeline, ScriptedRegistry(folder), unit_of_work=uow))

    done = _record(api, record_id)
    assert (done["status"], done["failure_code"], done["listed"]) == (
        "failed",
        "sync_cancelled",
        None,
    )
    assert await _last_sync_job(pipeline) == ("failed", "sync_cancelled", 1)


async def test_작업을_다시_잡아_시작할_때_이미_표시가_있으면_아무것도_읽지_않고_취소로_닫는다(
    api: RunningServer, pipeline: Pipeline
) -> None:
    await make_pull_source(pipeline, name="wiki")
    folder = ScriptedFolder()
    folder.put("규정.docx", _docx("규정"), "m1")
    record_id = _post_sync(api)
    async with pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text("UPDATE sync_records SET cancel_requested_at = :now WHERE id = :id"),
            {"now": pipeline.clock[0], "id": UUID(record_id)},
        )

    await _finish(_start_worker(pipeline, ScriptedRegistry(folder)))

    done = _record(api, record_id)
    assert (done["status"], done["failure_code"]) == ("failed", "sync_cancelled")
    assert (done["started_at"], done["listed"], done["added"]) == (None, None, 0)
    assert folder.fetches == []
    assert await _last_sync_job(pipeline) == ("failed", "sync_cancelled", 1)


async def test_취소를_요청한_동기화의_원천을_지우면_지운_원천이_먼저_사유가_된다(
    api: RunningServer, pipeline: Pipeline
) -> None:
    await make_pull_source(pipeline, name="wiki")
    folder = GatedFolder()
    folder.put("규정.docx", _docx("규정"))
    folder.put("지침.docx", _docx("지침"))
    record_id = _post_sync(api)
    worker = _start_worker(pipeline, GatedRegistry(folder))
    await folder.wait_arrived()
    assert _cancel(api, record_id).status_code == 200
    assert request(api, "DELETE", f"{SOURCES}/wiki").status_code == 202

    folder.open_all()
    await _finish(worker)

    assert _record(api, record_id)["failure_code"] == "source_deleted"


async def test_돌아오지_않는_커넥터_호출에_막힌_동기화는_한도_뒤에_취소로_닫힌다(
    api: RunningServer, pipeline: Pipeline
) -> None:
    world = World()
    try:
        world.plan("막힘", {"규정.docx": _docx("규정")}, hang_list=True)
        await make_pull_source(pipeline, name="wiki", connector="planned", folder="막힘")
        registry = EntryPointConnectorRegistry(lambda: [HUNG_ENTRY])
        record_id = _post_sync(api)
        worker = _start_worker(pipeline, registry, source_read_timeout_seconds=1.0)

        async def is_running() -> bool:
            return _record(api, record_id)["status"] == "running"

        await _wait_until(is_running)
        assert _cancel(api, record_id).status_code == 200
        assert _record(api, record_id)["status"] == "running"
        await _finish(worker)

        done = _record(api, record_id)
        assert (done["status"], done["failure_code"]) == ("failed", "sync_cancelled")
        assert await _last_sync_job(pipeline) == ("failed", "sync_cancelled", 1)
    finally:
        await world.close()
