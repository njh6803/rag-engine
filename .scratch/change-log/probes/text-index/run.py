"""change-log 명세의 프로브. 대상의 글에 세 글자씩 끊은 색인을 둘지 정하려고, 앞 프로브
(`../chosen-indexes/run.py`)의 9단계가 재지 않은 것을 잰다.

    uv run python .scratch/change-log/probes/text-index/run.py [--rows 11000000] [--port 25448]
    [--drop-caches] [--out <출력 파일>]

앞 프로브의 9단계는 자료가 메모리에 올라온 상태에서만 쟀고, 색인을 만들 때 메모리를 넉넉히 주었고,
줄을 1,000개만 썼다. 색인이 없을 때는 디스크 캐시를 비운 뒤 3년에서 드문 글을 찾는 데 31초가
걸렸다(앞 프로브의 10단계). 색인이 있을 때도 그런지, 백업을 복원할 때 색인을 다시 만드는 데 얼마나
걸리는지, 줄을 많이 쓰면 가끔 느려지는 줄이 있는지를 여기서 본다.

하는 일(출력의 머리글 차례)
0. 환경을 찍는다.
1. 앞 프로브와 같은 씨를 뿌리고, 앞 프로브가 고른 색인 묶음을 만든다.
2. 세 글자씩 끊은 색인을 PostgreSQL의 기본 설정으로 만드는 시간과 크기를 잰다. 백업을 복원하는
   명령은 메모리 설정을 바꾸지 않으므로 이 시간이 복원에 더해진다.
3. 글 찾기를 잰다. 앞 프로브의 드문 글에, 어디에도 없는 두 글자를 더했다. 두 글자는 이 색인으로
   찾지 못하므로 색인을 두어도 남는 느린 자리다.
4. 줄 20,000개를 하나씩 쓴다. 이 색인은 새 줄의 글을 모아 두었다가 한꺼번에 옮겨 적는 것이
   기본이라(`fastupdate`), 옮겨 적는 줄 하나가 느려질 수 있다. 기본대로 둔 때와 끈 때를 견준다.
   기본대로 쓴 뒤에는 모아 둔 글이 남은 채로 드문 글을 다시 찾는다.
5. `--drop-caches`를 주면 PostgreSQL을 다시 띄우고 운영체제의 디스크 캐시를 비운 뒤 질의를 하나씩
   잰다. 리눅스의 루트 권한이 필요하다.

표의 모양은 명세가 정하려는 것을 SQL로 옮긴 것이고 제품의 코드가 아니다(그 코드는 아직 없다). 결과는
미리 적은 기대와 견주지 않고 그대로 찍는다.

필요한 것과 만드는 것은 앞 프로브와 같다(포트는 25448, 컨테이너 이름은
`rag-audit-text-<무작위 8자>`). 빈 디스크 30GB가 필요하다. 다른 측정과 함께 돌리지 않는다.
"""

import argparse
import importlib.util
import secrets
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

import psycopg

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

INSERT_ROWS: Final = 20_000
MONTH, YEARS = base.PERIODS
RARE: Final = next(item for item in base.FILTERS if item.name == "대상 글, 드문 글")
COMMON: Final = next(item for item in base.FILTERS if item.name == "대상 글, 흔한 글")
NOWHERE: Final = base.Filter(
    "대상 글, 어디에도 없는 두 글자", RARE.where, {name: "%없음%" for name in RARE.parameters}
)


def measure(log, cursor, as_of: datetime, item) -> None:
    for label, period in base.PERIODS:
        parameters = {**item.parameters, "period": period, "as_of": as_of}
        first, _rows = base.repeat(cursor, chosen.list_statement(item.where), parameters)
        count, rows = base.repeat(cursor, chosen.count_statement(item.where), parameters)
        log.line(f"  {item.name}, {label}({int(str(rows[0][0])):,}건)")
        log.line(f"    첫 쪽: {base.milliseconds(first)}({len(first)}번)")
        log.line(f"    건수: {base.milliseconds(count)}({len(count)}번)")


def cold(log, url: str, name: str) -> None:
    for item, (label, period), what in (
        (RARE, MONTH, "첫 쪽"),
        (RARE, YEARS, "첫 쪽"),
        (RARE, YEARS, "건수"),
        (COMMON, YEARS, "첫 쪽"),
        (COMMON, YEARS, "건수"),
        (NOWHERE, YEARS, "첫 쪽"),
    ):
        make = chosen.list_statement if what == "첫 쪽" else chosen.count_statement
        base.docker("restart", name)
        base.wait_ready(url)
        subprocess.run(["sync"], check=False)
        Path("/proc/sys/vm/drop_caches").write_text("3", encoding="utf-8")
        with psycopg.connect(url, autocommit=True) as fresh, fresh.cursor() as cursor:
            spent, _rows = base.timed_fetch(
                cursor,
                make(item.where),
                {**item.parameters, "period": period, "as_of": datetime.now(UTC)},
            )
        log.line(f"  {item.name}, {label}, {what}: {spent * 1000:.0f}ms(한 번)")


def run(log, url: str, name: str, rows: int, *, drop_caches: bool) -> None:
    with psycopg.connect(url, autocommit=True) as connection, connection.cursor() as cursor:
        chosen.environment(log, cursor)
        cursor.execute("SET plan_cache_mode = 'force_custom_plan'")
        chosen.seed(log, cursor, rows)
        cursor.execute(chosen.ONE_COLUMN.encode())
        for _title, statement in chosen.REST:
            cursor.execute(statement.encode())
        cursor.execute("ALTER TABLE audit_events ALTER COLUMN id SET DEFAULT uuidv7()")

        log.line("== 2. 세 글자씩 끊은 색인을 기본 설정으로 만들기")
        cursor.execute("CREATE EXTENSION pg_trgm")
        cursor.execute("RESET maintenance_work_mem")
        log.line(f"  maintenance_work_mem = {base.one(cursor, 'SHOW maintenance_work_mem')}")
        started = time.perf_counter()
        cursor.execute(base.TEXT_INDEX[1].encode())
        spent = time.perf_counter() - started
        log.line(f"  {spent:.1f}초, {chosen.index_size(cursor, 'ix_text')}")
        cursor.execute("VACUUM (ANALYZE) audit_events")

        log.line("== 3. 글 찾기")
        as_of = datetime.now(UTC)
        for item in (RARE, NOWHERE):
            measure(log, cursor, as_of, item)
        base.explain(
            log,
            cursor,
            f"{RARE.name}, {YEARS[0]}, 첫 쪽",
            chosen.list_statement(RARE.where),
            {**RARE.parameters, "period": YEARS[1], "as_of": as_of},
        )

        log.line("== 4. 줄 쓰기")
        base.INSERT_ROUNDS = INSERT_ROWS
        with psycopg.connect(url) as writer:
            base.measure_insert(log, writer, "모아 두었다가 옮겨 적기(기본)")
        log.line("  모아 둔 글이 남은 채로 찾기")
        measure(log, cursor, datetime.now(UTC), RARE)
        cursor.execute("ALTER INDEX ix_text SET (fastupdate = off)")
        cursor.execute("VACUUM audit_events")
        with psycopg.connect(url) as writer:
            base.measure_insert(log, writer, "줄마다 바로 옮겨 적기(fastupdate = off)")

    if drop_caches:
        log.line("== 5. PostgreSQL을 다시 띄우고 디스크 캐시를 비운 뒤")
        cold(log, url, name)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rows", type=int, default=11_000_000)
    parser.add_argument("--port", type=int, default=25448)
    parser.add_argument("--drop-caches", action="store_true")
    parser.add_argument("--out", type=Path, default=HERE / "run_out.txt")
    options = parser.parse_args()
    name = f"rag-audit-text-{secrets.token_hex(4)}"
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
            run(base.Log(handle), url, name, options.rows, drop_caches=options.drop_caches)
    finally:
        base.docker("rm", "-f", "-v", name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
