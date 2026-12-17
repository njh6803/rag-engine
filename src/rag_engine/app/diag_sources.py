"""진단 묶음의 원천 폴더 점검(diag-bundle 명세 "점검과 결과 코드", "점검의 한도").

가져오는 원천마다 관리 API의 연결 확인과 같은 일을 지금 해서 사유 코드로 적는다. 연결 확인을 지난
원천은 가장 최근에 끝난 동기화가 폴더를 읽지 못해 실패했는지도 본다. 원천은 한 번에 여덟까지
함께 보고, 원천마다 10초까지만 기다린다. 두 값은 인자로 받고 상수를 기본값으로 둔다. 커넥터 호출을
돌리는 자리에 이미 있는 막음(한도를 넘긴 호출이 남아 있으면 새 호출을 받지 않는 것)은 연결 확인이
그대로 따르고, 그렇게 막힌 원천은 `source_unreadable`이다.

생성 전체의 한도가 차서 점검이 끊겨도 그때까지 본 원천의 결과는 남는다. `SourcesCheck`가 끝낸
원천의 결과를 쥐고 있다가 끊기면 그것으로 점검의 결과를 짓는다. 문제를 찾았으면 그 코드이고
문제가 없는데 보지 못한 원천이 있으면 `timed_out`이다. 연결 확인의 예외 글은 읽지 않고 문장에는
원천의 이름만 든다. 폴더 경로와 원천의 설정은 싣지 않는다(원칙 V).
"""

import asyncio
from collections.abc import Awaitable, Mapping, Sequence
from dataclasses import dataclass

from rag_engine.app.diag_database_read import discard_outcome, read_within_limit
from rag_engine.app.pull_sources import connection_check_code
from rag_engine.domain.diag_bundles import DiagBundleVia
from rag_engine.domain.diag_checks import (
    CheckName,
    CheckResult,
    CheckStatus,
    ResultCode,
    append_other_problems,
    cause_sentence,
    status_of,
    table_read_block,
)
from rag_engine.domain.diag_sources import (
    SYNC_RECORDS_PER_SOURCE,
    SourceSnapshot,
    connection_result_code,
    pull_targets,
    sync_failure_code,
    worst_code,
)
from rag_engine.domain.entities import JsonValue
from rag_engine.domain.ports import ConnectionChecker, SourceSnapshotReader

_TIMED_OUT_CODE = ResultCode.TIMED_OUT.value
_OK_CODE = ResultCode.OK.value


@dataclass(frozen=True, slots=True)
class SourcesRead:
    """원천을 읽은 결과. `block`이 있으면 제품의 표를 읽어도 되는지 본 판정이 막은 것이고
    `snapshots`는 비어 있다."""

    block: ResultCode | None
    snapshots: tuple[SourceSnapshot, ...]


async def read_sources(
    reader: SourceSnapshotReader,
    *,
    connection: Awaitable[CheckResult],
    migration: Awaitable[CheckResult],
    limit: float,
) -> SourcesRead:
    """데이터베이스 연결과 마이그레이션이 정상일 때만 원천과 동기화 기록을 읽는다. 읽는 일은
    `limit`초 안에 끝나야 하고, 넘기면 `DatabaseReadTimedOutError`가 올라온다."""
    block = table_read_block(await connection, await migration)
    if block is not None:
        return SourcesRead(block, ())
    snapshots = await read_within_limit(lambda: reader.read_sources(SYNC_RECORDS_PER_SOURCE), limit)
    return SourcesRead(None, tuple(snapshots))


class SourcesCheck:
    """원천 폴더 점검 한 번. 끝낸 원천의 결과를 쥐고 있어, 생성 전체의 한도에 끊겨도 그때까지의
    결과로 점검의 결과를 낼 수 있다(`partial_result`)."""

    def __init__(
        self,
        connectors: ConnectionChecker,
        *,
        via: DiagBundleVia,
        concurrency: int,
        limit: float,
    ) -> None:
        self._connectors = connectors
        self._via = via
        self._concurrency = concurrency
        self._limit = limit
        self._targets: list[SourceSnapshot] | None = None
        self._outcomes: dict[str, ResultCode | None] = {}

    async def run(self, snapshots: Sequence[SourceSnapshot]) -> CheckResult:
        """원천을 모두 보고 점검의 결과를 낸다. 연결 확인이 예상하지 못한 오류를 내면 그 오류를
        올린다(다른 원천은 끝까지 본 뒤다)."""
        targets = pull_targets(snapshots)
        self._targets = targets
        gate = asyncio.Semaphore(self._concurrency)

        async def look(snapshot: SourceSnapshot) -> None:
            async with gate:
                code = await self._look(snapshot)
            self._outcomes[snapshot.source.name] = code

        results = await asyncio.gather(
            *(look(target) for target in targets), return_exceptions=True
        )
        for result in results:
            if isinstance(result, BaseException):
                raise result
        return self._result()

    def partial_result(self) -> CheckResult | None:
        """끊긴 점검이 그때까지 본 원천으로 짓는 결과. 점검할 원천을 아직 받지 못했으면
        `None`이다."""
        return None if self._targets is None else self._result()

    async def _look(self, snapshot: SourceSnapshot) -> ResultCode | None:
        source = snapshot.source
        if source.connector is None or source.config is None:
            raise RuntimeError("가져오는 원천에 커넥터나 설정이 없다")
        code = await self._connection_code(source.name, source.connector, source.config)
        if code is not None:
            return code
        return sync_failure_code(snapshot.records)

    async def _connection_code(
        self, name: str, connector: str, config: Mapping[str, JsonValue]
    ) -> ResultCode | None:
        """연결 확인을 돌려 읽을 수 없는 까닭을 낸다. 한도를 넘기면 호출을 취소하고 기다리지 않으며
        폴더를 읽을 수 없는 것으로 적는다."""
        task = asyncio.ensure_future(
            connection_check_code(self._connectors, connector, config, name)
        )
        task.add_done_callback(discard_outcome)
        try:
            done, _ = await asyncio.wait({task}, timeout=self._limit)
            if task in done:
                return connection_result_code(task.result())
        finally:
            if not task.done():
                task.cancel()
        return ResultCode.SOURCE_UNREADABLE

    def _result(self) -> CheckResult:
        targets = self._targets if self._targets is not None else []
        problems = {name: code for name, code in self._outcomes.items() if code is not None}
        unchecked = [t.source.name for t in targets if t.source.name not in self._outcomes]
        details: dict[str, JsonValue] = {
            "checked": len(self._outcomes),
            "problems": len(problems),
            "unchecked": len(unchecked),
            "sources": [self._listed(target) for target in targets],
        }
        code = worst_code(problems.values())
        if code is not None:
            names = [name for name, found in problems.items() if found is code]
            message = append_other_problems(
                cause_sentence(code, sources=names), len(problems) - len(names)
            )
            return CheckResult(CheckName.SOURCES, status_of(code), code, message, details)
        if unchecked:
            code = ResultCode.TIMED_OUT
            message = cause_sentence(code, via=self._via)
            return CheckResult(CheckName.SOURCES, status_of(code), code, message, details)
        return CheckResult(
            CheckName.SOURCES,
            CheckStatus.OK,
            ResultCode.OK,
            cause_sentence(ResultCode.OK),
            details,
        )

    def _listed(self, snapshot: SourceSnapshot) -> dict[str, JsonValue]:
        name = snapshot.source.name
        if name not in self._outcomes:
            code = _TIMED_OUT_CODE
        else:
            found = self._outcomes[name]
            code = _OK_CODE if found is None else found.value
        return {"name": name, "connector": snapshot.source.connector, "code": code}
