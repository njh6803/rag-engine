"""지우지 않은 원천과 원천마다의 동기화 기록을 읽는다(diag-bundle 명세 "사실 칸").

진단 묶음의 원천 폴더 점검과 사실 칸 `sources`가 함께 쓰는 읽기 하나다. 원천은 `PostgresCatalog`가,
기록은 `PostgresSyncRecordStore`가 읽는 것을 그대로 쓴다. 두 어댑터가 이미 가진 행과 값의 변환을
다시 짓지 않으려는 것이다. 읽기만 하고 아무것도 쓰지 않는다. 읽는 호출을 취소하면 엔진 풀이 빌려
준 연결이 돌아온다(질의가 원천 수만큼 이어져도 한도로 끊긴 읽기가 연결을 쥐지 않는 것은
`tests/adapters/test_source_snapshot_reader.py`가 본다).

엔진은 처음 읽을 때 `engine_factory`로 만든다. 접속 주소를 읽지 못해 엔진을 만들지 못하는 설치에서도
진단 명령이 묶음을 쓸 수 있게, 그 실패가 읽기의 오류로 올라와 점검이 `internal_error`가 되게 하려는
것이다.
"""

from collections.abc import Callable

from sqlalchemy.ext.asyncio import AsyncEngine

from rag_engine.adapters.postgres.catalog import PostgresCatalog
from rag_engine.adapters.postgres.sync_record_store import PostgresSyncRecordStore
from rag_engine.domain.diag_sources import SourceSnapshot


class PostgresSourceSnapshotReader:
    """`SourceSnapshotReader` 포트의 PostgreSQL 구현. `dispose()`는 `engine_factory`가 만든 엔진을
    닫으므로 다른 곳과 함께 쓰는 엔진을 넘겼다면(서버 조립) 부르지 않는다."""

    def __init__(self, engine_factory: Callable[[], AsyncEngine]) -> None:
        self._engine_factory = engine_factory
        self._engine: AsyncEngine | None = None

    async def read_sources(self, records_per_source: int) -> list[SourceSnapshot]:
        """지우지 않은 원천을 이름 차례로, 원천마다 동기화 기록을 최근 것부터
        `records_per_source`건까지 읽는다."""
        if self._engine is None:
            self._engine = self._engine_factory()
        async with self._engine.connect() as connection:
            catalog = PostgresCatalog(connection)
            records = PostgresSyncRecordStore(connection)
            sources = [
                source for source in await catalog.list_sources() if source.deleted_at is None
            ]
            snapshots = [
                SourceSnapshot(
                    source=source,
                    records=tuple(
                        await records.list_for_source(source.id, records_per_source, None)
                    ),
                )
                for source in sorted(sources, key=lambda source: source.name)
            ]
        return snapshots

    async def dispose(self) -> None:
        """이 읽기가 연 엔진을 닫는다. 읽은 적이 없으면 할 일이 없다."""
        if self._engine is not None:
            await self._engine.dispose()
