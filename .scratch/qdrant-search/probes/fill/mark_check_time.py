"""사본을 채우는 동안 다 채웠는지 보는 문장과 반영 반복 한 차례에 걸리는 시간을 잰다
(qdrant-search 22).

티켓 11의 PR 직전 리뷰가 남긴 두 가지다. 하나는 문서 하나를 마칠 때마다 도는 다 채운 검사
(`try_mark_copy_filled`)가 남은 채우기 표시를 모두 읽을 수 있다는 것이다. 다른 하나는 반영 반복의
한 차례가 문서 1,000건까지라, 그 차례가 끝날 때까지 컬렉션 목록 견주기와 새 버전의 컬렉션 만들기가
미뤄진다는 것이다. 제품 코드로 `fill_time.py`와 같은 채우기를 돌면서 검사 하나하나와 차례 하나하나의
시간을 적는다. 그 시간에는 파이썬이 다른 문서의 요청을 만드느라 늦게 돌아온 몫이 섞인다. 그래서
`plan`은 남은 채우기 표시를 1,000건, 10,000건, 100,000건으로 두고 같은 문장을 데이터베이스에서
`EXPLAIN (ANALYZE, BUFFERS)`로 다섯 번씩 돌려 실행 시간의 중간값과 실행 계획을 적는다. 바꾼 것은
되돌린다.

쓰는 법(`fill_time.py prepare <모양>`을 먼저 돌린다):
  mark_check_time.py fill <per20|single|per2000>
  mark_check_time.py plan single
환경 변수는 `fill_time.py`와 같다. 함께 반영하는 문서는 4건, 요청 하나의 조각은 200개다.
"""

import asyncio
import statistics
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID

import fill_time
import sqlalchemy as sa

from rag_engine.adapters.postgres import vector_index
from rag_engine.adapters.postgres.engine import create_engine
from rag_engine.adapters.postgres.vector_index import PostgresVectorIndex
from rag_engine.app.copy_cycle import Comparison
from rag_engine.app.copy_report import CopyDeps, CopyReport
from rag_engine.domain.errors import CopyFailureReason


async def main(case: str) -> None:
    checks: list[float] = []
    cycles: list[float] = []
    check = PostgresVectorIndex.try_mark_copy_filled
    cycle = fill_time.run_copy_cycle

    async def timed_check(
        self: PostgresVectorIndex, index_version_id: UUID, now: datetime
    ) -> datetime | None:
        began = time.perf_counter()
        since = await check(self, index_version_id, now)
        checks.append(time.perf_counter() - began)
        return since

    async def timed_cycle(
        deps: CopyDeps, *, comparison: Comparison, stopping: Callable[[], bool]
    ) -> CopyReport:
        began = time.perf_counter()
        report = await cycle(deps, comparison=comparison, stopping=stopping)
        cycles.append(time.perf_counter() - began)
        return report

    PostgresVectorIndex.try_mark_copy_filled = timed_check
    fill_time.run_copy_cycle = timed_cycle
    await fill_time.fill(case, 4, 200)

    ordered = sorted(checks)
    print(
        f"{case} 다 채운 검사 {len(checks):,}번: 모두 {sum(checks):.1f}초,"
        f" 평균 {statistics.fmean(checks) * 1000:.2f}ms,"
        f" 중간값 {statistics.median(ordered) * 1000:.2f}ms,"
        f" 99번째 백분위 {ordered[len(ordered) * 99 // 100] * 1000:.2f}ms,"
        f" 최대 {ordered[-1] * 1000:.1f}ms"
    )
    # 남은 표시가 줄어드는 동안 어떻게 바뀌는지 본다. 앞에서부터 열 덩이의 평균이다.
    size = max(1, len(checks) // 10)
    tenths = [checks[start : start + size] for start in range(0, len(checks), size)]
    print(
        f"{case} 검사의 평균(마친 차례로 열 덩이, ms): "
        + ", ".join(f"{statistics.fmean(part) * 1000:.2f}" for part in tenths)
    )
    print(
        f"{case} 반영 반복의 차례 {len(cycles):,}번: 가장 긴 것 {max(cycles):.1f}초,"
        f" 중간값 {statistics.median(cycles):.1f}초"
    )


async def plan(case: str) -> None:
    engine = create_engine(fill_time.database_url(case))
    explained = sa.text("EXPLAIN (ANALYZE, BUFFERS) " + vector_index._MARK_COPY_FILLED.text)
    try:
        for marks in (1_000, 10_000, 100_000):
            async with engine.connect() as connection:
                version_id = await connection.scalar(
                    sa.text("UPDATE search_copies SET filled_at = NULL RETURNING index_version_id")
                )
                await connection.execute(sa.text("DELETE FROM search_copy_marks"))
                await connection.execute(
                    sa.text(
                        "INSERT INTO search_copy_marks (document_id, index_version_id,"
                        " left_by_filling, left_by_chunk_change, first_marked_at)"
                        " SELECT id, :version, true, false, now() FROM documents LIMIT :marks"
                    ),
                    {"version": version_id, "marks": marks},
                )
                await connection.execute(sa.text("ANALYZE search_copy_marks"))
                values = {
                    "index_version_id": version_id,
                    "now": datetime.now(UTC),
                    "invalid": CopyFailureReason.INVALID.value,
                }
                seconds: list[float] = []
                lines: list[str] = []
                for _ in range(5):
                    lines = list((await connection.execute(explained, values)).scalars())
                    seconds.append(float(lines[-1].split()[-2]))
                await connection.rollback()
            print(
                f"{case} 채우기 표시 {marks:,}건: 문장의 실행 시간 중간값"
                f" {statistics.median(seconds):.3f}ms"
            )
            print("\n".join("  " + line for line in lines))
    finally:
        await engine.dispose()


if __name__ == "__main__":
    action, shape = sys.argv[1], sys.argv[2]
    asyncio.run(plan(shape) if action == "plan" else main(shape))
