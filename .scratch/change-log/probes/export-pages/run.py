"""change-log 명세의 프로브. 내보내기가 데이터베이스에서 줄을 읽는 두 길을 견준다. 하나는 서버 쪽
커서로 문장 하나의 답을 나눠 받는 길이고, 다른 하나는 목록과 같은 꼴의 질의로 1,000줄씩 이어 읽는
길이다(앞 묶음의 마지막 줄의 때와 번호보다 작은 줄).

    uv run python .scratch/change-log/probes/export-pages/run.py [--rows 11000000] [--port 25447]
    [--out <출력 파일>]

하는 일(출력의 머리글 차례)
0. 환경을 찍는다.
1. 둘째 프로브(`../chosen-indexes/run.py`)와 같은 씨를 뿌리고 같은 색인 묶음을 만든다.
2. 조건 넷을 두 길로 읽는다. 제품의 엔진(`create_engine`)으로 한 시점(REPEATABLE READ, 읽기 전용)을
   잡고, 건수를 센 뒤 줄을 읽어 JSON Lines의 글로 바꾸고 버린다. 줄을 읽는 문장에는 제한 시간 20초를
   건다(건수를 세는 문장에는 걸지 않고 걸린 시간만 적는다). 첫 묶음이 올 때까지의 시간, 묶음과 묶음
   사이의 가장 긴 시간, 모두 걸린 시간, 프로세스의 가장 큰 메모리를 적는다. 제한 시간에 걸리면
   그때까지 읽은 줄 수를 적는다. 메모리를 따로 재려고 회차마다 자식 프로세스에서 돈다.
3. 이어 읽는 길에서, 읽는 동안 다른 연결이 그 기간의 가장 오래된 줄 5,000개를 지워도 센 수와 적은
   수가 같은지 본다.

표의 모양은 명세가 정하려는 것을 SQL로 옮긴 것이고 제품의 코드가 아니다(그 코드는 아직 없다). 결과는
미리 적은 기대와 견주지 않고 그대로 찍는다.

필요한 것과 만드는 것은 앞의 두 프로브와 같다(포트는 25447, 컨테이너 이름은
`rag-audit-export-<무작위 8자>`). 빈 디스크 20GB가 필요하다.
"""

import argparse
import importlib.util
import json
import re
import resource
import secrets
import subprocess
import sys
import time
from collections.abc import AsyncIterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

import psycopg
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncConnection

from rag_engine.adapters.postgres.engine import create_engine, run_in_selector_loop

HERE: Final = Path(__file__).resolve().parent
_SPEC = importlib.util.spec_from_file_location(
    "chosen_indexes_probe", HERE.parent / "chosen-indexes" / "run.py"
)
if _SPEC is None or _SPEC.loader is None:
    raise RuntimeError("앞 프로브의 스크립트가 없습니다")
chosen = importlib.util.module_from_spec(_SPEC)
sys.modules["chosen_indexes_probe"] = chosen
_SPEC.loader.exec_module(chosen)
base = chosen.base

BATCH: Final = 1000
LIMIT: Final = "20s"
CASES: Final = (
    ("조건 없음", "90일", "90 days"),
    ("사람이 한 일만", "3년", "1096 days"),
    ("대상 글, 흔한 글", "3년", "1096 days"),
    ("대상 글, 드문 글", "3년", "1096 days"),
)
WAYS: Final = {"cursor": "커서", "pages": "이어 읽기"}
Rows = Sequence[Mapping[str, object]]


@dataclass
class Progress:
    """줄을 JSON Lines의 글로 바꿔 버리면서 수와 크기와 시간을 센다."""

    started: float = field(default_factory=time.perf_counter)
    before: float = field(default_factory=time.perf_counter)
    first: float | None = None
    longest: float = 0.0
    written: int = 0
    batches: int = 0
    size: int = 0

    def add(self, rows: Rows) -> None:
        for row in rows:
            line = json.dumps(dict(row), ensure_ascii=False, default=str) + "\n"
            self.size += len(line.encode())
            self.written += 1
        self.batches += 1
        self.lap()
        if self.first is None:
            self.first = self.before - self.started

    def lap(self) -> None:
        now = time.perf_counter()
        self.longest = max(self.longest, now - self.before)
        self.before = now


def condition(where: str) -> str:
    """앞 프로브의 조건 글(psycopg의 `%(이름)s`)을 SQLAlchemy의 `:이름`으로 바꾼다."""
    named = re.sub(r"%\((\w+)\)s", r":\1", where)
    return f"occurred_at >= now() - CAST(:period AS interval) AND ({named})"


async def by_cursor(
    connection: AsyncConnection, where: str, parameters: dict[str, object]
) -> AsyncIterator[Rows]:
    result = await connection.stream(
        sa.text(
            f"SELECT * FROM audit_events WHERE {where} ORDER BY occurred_at DESC, id DESC"
        ).execution_options(yield_per=BATCH),
        parameters,
    )
    async for rows in result.mappings().partitions(BATCH):
        yield rows


async def by_pages(
    connection: AsyncConnection, where: str, parameters: dict[str, object]
) -> AsyncIterator[Rows]:
    last: dict[str, object] = {}
    while True:
        beyond = " AND (occurred_at, id) < (:last_at, :last_id)" if last else ""
        statement = sa.text(
            f"SELECT * FROM audit_events WHERE {where}{beyond}"
            f" ORDER BY occurred_at DESC, id DESC LIMIT {BATCH}"
        )
        rows = (await connection.execute(statement, {**parameters, **last})).mappings().all()
        if rows:
            yield rows
        if len(rows) < BATCH:
            return
        last = {"last_at": rows[-1]["occurred_at"], "last_id": rows[-1]["id"]}


async def read(url: str, way: str, name: str, period: str, *, delete: bool) -> dict[str, object]:
    item = next(found for found in base.FILTERS if found.name == name)
    where = condition(item.where)
    parameters = {**item.parameters, "period": period}
    engine = create_engine(url)
    stopped = ""
    try:
        async with engine.connect() as connection:
            await connection.execution_options(
                isolation_level="REPEATABLE READ", postgresql_readonly=True
            )
            started = time.perf_counter()
            counted = await connection.scalar(
                sa.text(f"SELECT count(*) FROM audit_events WHERE {where}"), parameters
            )
            count_seconds = time.perf_counter() - started
            if delete:
                async with engine.begin() as other:
                    await other.execute(
                        sa.text(
                            "DELETE FROM audit_events WHERE id IN (SELECT id FROM audit_events"
                            f" WHERE {where} ORDER BY occurred_at, id LIMIT 5000)"
                        ),
                        parameters,
                    )
            await connection.execute(sa.text(f"SET LOCAL statement_timeout = '{LIMIT}'"))
            make = by_cursor if way == "cursor" else by_pages
            progress = Progress()
            try:
                async for rows in make(connection, where, parameters):
                    progress.add(rows)
            except sa.exc.DBAPIError as error:
                stopped = str(getattr(error.orig, "sqlstate", None))
            progress.lap()
    finally:
        await engine.dispose()
    return {
        "counted": counted,
        "count_seconds": count_seconds,
        "written": progress.written,
        "batches": progress.batches,
        "bytes": progress.size,
        "first": progress.first,
        "longest": progress.longest,
        "seconds": progress.before - progress.started,
        "stopped": stopped,
        "peak_memory_mb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
    }


def measure(log, url: str, way: str, case: tuple[str, str, str], *, delete: bool = False) -> None:
    name, label, period = case
    command = [sys.executable, str(HERE / "run.py"), "--child", url, way, name, period]
    if delete:
        command.append("delete")
    done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", check=False)
    if done.returncode != 0:
        log.line(f"  {name}, {label}, {WAYS[way]}: 실패 {done.stderr[-400:]}")
        return
    result = json.loads(done.stdout)
    first = "없음" if result["first"] is None else f"{result['first']:.1f}초"
    ended = (
        f"제한 시간 {LIMIT}에 걸림(SQLSTATE {result['stopped']})"
        if result["stopped"]
        else "끝까지 읽음"
    )
    log.line(
        f"  {name}, {label}, {WAYS[way]}{', 읽는 동안 5,000줄 삭제' if delete else ''}: {ended}"
    )
    log.line(
        f"    센 수 {result['counted']:,}(세는 데 {result['count_seconds']:.1f}초), 적은 수"
        f" {result['written']:,}, 묶음 {result['batches']:,}개, {base.size_text(result['bytes'])}"
    )
    log.line(
        f"    첫 묶음까지 {first}, 묶음 사이의 가장 긴 시간 {result['longest']:.1f}초, 모두"
        f" {result['seconds']:.1f}초, 프로세스의 가장 큰 메모리 {result['peak_memory_mb']:.0f}MB"
    )


def run(log, url: str, rows: int) -> None:
    with psycopg.connect(url, autocommit=True) as connection, connection.cursor() as cursor:
        chosen.environment(log, cursor)
        chosen.seed(log, cursor, rows)
        for _title, statement in (("때 한 칸", chosen.ONE_COLUMN), *chosen.REST):
            cursor.execute(statement.encode())
        cursor.execute("VACUUM (ANALYZE) audit_events")
        log.line("  색인: 둘째 프로브의 3단계와 같은 묶음")
    log.line(f"== 2. 두 길로 읽기(한 묶음 {BATCH:,}줄, 읽는 문장의 제한 시간 {LIMIT})")
    for case in CASES:
        for way in WAYS:
            measure(log, url, way, case)
    log.line("== 3. 읽는 동안 줄이 지워질 때")
    measure(log, url, "pages", CASES[0], delete=True)


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "--child":
        url, way, name, period = sys.argv[2:6]
        result = run_in_selector_loop(
            read(url, way, name, period, delete=len(sys.argv) > 6 and sys.argv[6] == "delete")
        )
        print(json.dumps(result))
        return 0
    parser = argparse.ArgumentParser()
    parser.add_argument("--rows", type=int, default=11_000_000)
    parser.add_argument("--port", type=int, default=25447)
    parser.add_argument("--out", type=Path, default=HERE / "run_out.txt")
    options = parser.parse_args()
    name = f"rag-audit-export-{secrets.token_hex(4)}"
    started = base.docker(
        "run",
        "-d",
        "--name",
        name,
        "-e",
        "POSTGRES_USER=probe",
        "-e",
        "POSTGRES_PASSWORD=probe",
        "-e",
        "POSTGRES_DB=probe",
        "--shm-size",
        "1g",
        "-p",
        f"127.0.0.1:{options.port}:5432",
        base.IMAGE,
    )
    if started.returncode != 0:
        print(started.stderr, file=sys.stderr)
        return 1
    url = f"postgresql://probe:probe@127.0.0.1:{options.port}/probe"
    try:
        # 이미지는 처음 초기화하는 동안 임시 서버를 유닉스 소켓에만 띄우므로 TCP로 기다린다.
        base.wait_ready(url)
        with options.out.open("w", encoding="utf-8", newline="\n") as handle:
            run(base.Log(handle), url, options.rows)
    finally:
        base.docker("rm", "-f", "-v", name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
