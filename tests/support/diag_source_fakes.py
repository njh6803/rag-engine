"""진단 묶음의 원천 폴더 점검과 사실 칸 `sources`가 쓰는 포트의 가짜(diag-bundle 티켓 09).

`FakeSources`는 원천과 동기화 기록을 읽는 포트의 가짜이고, `FakeConnections`는 원천마다 연결 확인의
결과를 정해 둔 가짜다. 둘 다 부른 기록과 동시에 돈 수를 남겨 시험이 본다.
"""

import asyncio
from collections.abc import Awaitable, Callable, Mapping, Sequence

from rag_engine.domain.diag_sources import SourceSnapshot
from rag_engine.domain.entities import JsonValue

type ReadBehavior = Callable[[], Awaitable[Sequence[SourceSnapshot]]]
type CheckBehavior = Callable[[], Awaitable[None]]


class FakeSources:
    """원천과 원천마다의 최근 동기화 기록을 읽는 포트의 가짜."""

    def __init__(
        self,
        snapshots: Sequence[SourceSnapshot] = (),
        behavior: ReadBehavior | None = None,
    ) -> None:
        self.reads: list[int] = []
        self.cancelled = 0
        self._snapshots = list(snapshots)
        self._behavior = behavior

    async def read_sources(self, records_per_source: int) -> list[SourceSnapshot]:
        self.reads.append(records_per_source)
        if self._behavior is None:
            return list(self._snapshots)
        try:
            return list(await self._behavior())
        except asyncio.CancelledError:
            self.cancelled += 1
            raise


class FakeConnections:
    """연결 확인의 가짜. 원천의 이름마다 정해 둔 동작을 한다. 정해 두지 않은 원천은 바로
    돌아온다."""

    def __init__(self, behaviors: Mapping[str, CheckBehavior] | None = None) -> None:
        self.calls: list[tuple[str, Mapping[str, JsonValue], str]] = []
        self.running = 0
        self.most_running = 0
        self._behaviors = dict(behaviors or {})

    async def check_connection(
        self, name: str, config: Mapping[str, JsonValue], source: str
    ) -> None:
        self.calls.append((name, config, source))
        self.running += 1
        self.most_running = max(self.most_running, self.running)
        try:
            behavior = self._behaviors.get(source)
            if behavior is not None:
                await behavior()
        finally:
            self.running -= 1
