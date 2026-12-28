"""change-log 명세의 프로브. 앞 프로브(`../large-table/run.py`)에서 드러난 느린 자리를 줄이는 색인을
고르고, 고른 색인 묶음으로 목록의 조건 모두를 다시 재고, 기록 모두를 압축 파일로 적는 시간을 잰다.

    uv run python .scratch/change-log/probes/chosen-indexes/run.py [--rows 11000000] [--port 25446]
    [--drop-caches] [--out <출력 파일>]

앞 프로브에서는 기간을 지난 30일로 좁혀도 대상의 글로 찾는 데 몇 초가 걸렸다. 데이터베이스가 때와
번호 두 칸으로 만든 색인을 비싸게 어림해 표 전체를 읽었기 때문인지를 여기서 본다.

같은 문장을 한 연결에서 되풀이하면 드라이버(psycopg)가 여섯 번째부터 서버에 준비해 두고,
PostgreSQL은 준비한 문장을 다섯 번 더 돌린 뒤 값을 보지 않고 세운 계획으로 바꿀 수 있다. 앞
프로브의 뒤쪽 측정(3b, 3c)과 이 프로브의 첫 판이 그 영향을 받았다. 그래서 측정하는 연결에
`plan_cache_mode = force_custom_plan`을 걸어 언제나 값을 보고 계획을 세우게 하고, 걸지 않으면
어떻게 되는지는 8단계에서 제품의 엔진으로 따로 잰다.

하는 일(출력의 머리글 차례)
0. 환경을 찍는다.
1. 앞 프로브와 같은 씨를 뿌리고, 줄의 번호를 정수에서 때가 앞에 든 UUID(버전 7)로 바꾼다.
2. 지난 30일에서 대상의 글을 찾는 시간과 계획을, 때와 번호 두 칸 색인과 때 한 칸 색인에서 견준다.
3. 고른 색인 묶음으로 조건 열둘을 기간 둘에 걸어 첫 쪽(다음 쪽이 있는지 보려고 51줄)과 건수를
   재고, 가장 느린 조건(3년에서 드문 글 찾기)의 건수를 세는 계획을 찍는다.
4. 마지막 줄의 때와 번호로 깊은 쪽을 연다.
5. 줄 하나를 쓰는 시간을 고른 묶음에서 잰다.
6. 제품의 엔진(`create_engine`)으로 문장의 제한 시간을 걸어, 넘기면 무슨 예외가 나는지와 같은 풀의
   다음 질의가 되는지를 본다.
7. 100만 줄을 gzip으로 압축한 JSON Lines로 적는 시간을 네 길(파이썬이 줄을 만드는 길과
   데이터베이스가 만드는 길, 압축 단계 6과 1)로 재고, 줄 모두를 파이썬이 만드는 길과 압축 단계 1로
   적는다.
8. 되풀이한 문장의 계획. 제품의 엔진으로 드문 글의 건수를 지난 30일로 열두 번 센 뒤 3년으로 두 번
   센다. `plan_cache_mode`를 그대로 둔 때와 `force_custom_plan`을 건 때를 견준다.
9. 대상의 글에 세 글자씩 끊은 색인을 더하면 글 찾기와 줄 쓰기가 어떻게 바뀌는지 잰다. 재고 나면
   그 색인을 지운다.
10. `--drop-caches`를 주면 PostgreSQL을 다시 띄우고 운영체제의 디스크 캐시를 비운 뒤 몇 질의를
    다시 잰다. 리눅스의 루트 권한이 필요하다.

표의 모양은 명세가 정하려는 것을 SQL로 옮긴 것이고 제품의 코드가 아니다(그 코드는 아직 없다). 결과는
미리 적은 기대와 견주지 않고 그대로 찍는다.

필요한 것과 만드는 것은 앞 프로브와 같다(포트는 25446, 컨테이너 이름은
`rag-audit-index-<무작위 8자>`). 빈 디스크 30GB가 필요하다. 다른 측정과 함께 돌리지 않는다. 3년
범위의 건수는 처리 장치 셋이 나눠 세므로 기계가 바쁘면 몇 배로 느려진다.
"""

import argparse
import gzip
import importlib.util
import json
import resource
import secrets
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

import psycopg
import sqlalchemy as sa

from rag_engine.adapters.postgres.engine import create_engine, run_in_selector_loop

HERE: Final = Path(__file__).resolve().parent
_SPEC = importlib.util.spec_from_file_location(
    "large_table_probe", HERE.parent / "large-table" / "run.py"
)
if _SPEC is None or _SPEC.loader is None:
    raise RuntimeError("앞 프로브의 스크립트가 없습니다")
base = importlib.util.module_from_spec(_SPEC)
sys.modules["large_table_probe"] = base
_SPEC.loader.exec_module(base)

PAGE_AND_NEXT: Final = base.PAGE + 1
DUMP_ROWS: Final = 1_000_000

TWO_COLUMNS: Final = "CREATE INDEX ix_occurred ON audit_events (occurred_at, id)"
ONE_COLUMN: Final = "CREATE INDEX ix_occurred ON audit_events (occurred_at)"
REST: Final = (
    ("대상", "CREATE INDEX ix_target ON audit_events (target_kind, target_id, occurred_at)"),
    (
        "인증 토큰이 아닌 줄",
        "CREATE INDEX ix_human ON audit_events (occurred_at) WHERE actor_kind <> 'token'",
    ),
    (
        "거부된 줄",
        "CREATE INDEX ix_denied ON audit_events (occurred_at) WHERE outcome = 'denied'",
    ),
    ("일의 종류", "CREATE INDEX ix_action ON audit_events (action, occurred_at)"),
    (
        "인증 토큰의 번호",
        "CREATE INDEX ix_token ON audit_events (actor_id, occurred_at) WHERE actor_id IS NOT NULL",
    ),
)
TEXT_NAMES: Final = frozenset({"대상 글, 드문 글", "대상 글, 흔한 글", "대상 글, 두 글자"})
COLD: Final = (
    ("조건 없음", "30일", "첫 쪽"),
    ("조건 없음", "3년", "건수"),
    ("대상 글, 드문 글", "30일", "첫 쪽"),
    ("대상 글, 흔한 글", "30일", "건수"),
    ("대상 글, 드문 글", "3년", "건수"),
)


def list_statement(where: str) -> str:
    return (
        "SELECT * FROM audit_events WHERE occurred_at >= now() - %(period)s::interval AND"
        f" occurred_at <= %(as_of)s AND ({where}) ORDER BY occurred_at DESC, id DESC LIMIT"
        f" {PAGE_AND_NEXT}"
    )


def count_statement(where: str) -> str:
    return (
        "SELECT count(*) FROM audit_events WHERE occurred_at >= now() - %(period)s::interval AND"
        f" occurred_at <= %(as_of)s AND ({where})"
    )


def measure(log, cursor, as_of: datetime, names: frozenset[str] | None, periods) -> None:
    for item in base.FILTERS:
        if names is not None and item.name not in names:
            continue
        for label, period in periods:
            parameters = {**item.parameters, "period": period, "as_of": as_of}
            first, _rows = base.repeat(cursor, list_statement(item.where), parameters)
            count, rows = base.repeat(cursor, count_statement(item.where), parameters)
            log.line(f"  {item.name}, {label}({int(str(rows[0][0])):,}건)")
            log.line(f"    첫 쪽: {base.milliseconds(first)}({len(first)}번)")
            log.line(f"    건수: {base.milliseconds(count)}({len(count)}번)")


def index_size(cursor, name: str) -> str:
    return base.size_text(int(str(base.one(cursor, f"SELECT pg_relation_size('{name}')"))))


def dump(url: str, form: str, level: int, rows: int | None) -> dict[str, object]:
    """감사 기록을 오래된 것부터 gzip으로 압축한 JSON Lines 파일 하나로 적고, 다 적으면 지운다."""
    limit = "" if rows is None else f" LIMIT {rows}"
    query = f"SELECT * FROM audit_events ORDER BY occurred_at, id{limit}"
    plain = 0
    written = 0
    with tempfile.TemporaryDirectory(dir=HERE) as folder:
        target = Path(folder) / "all.jsonl.gz"
        started = time.perf_counter()
        with (
            gzip.open(target, "wb", compresslevel=level) as handle,
            psycopg.connect(url) as connection,
        ):
            if form == "copy":
                # 데이터베이스가 줄마다 JSON 글을 만든다. 글에 나오지 않는 바이트를 칸 나눔과
                # 따옴표로 골라 글이 그대로 오게 한다.
                statement = (
                    f"COPY (SELECT row_to_json(a)::text FROM ({query}) AS a) TO STDOUT WITH"
                    " (FORMAT csv, DELIMITER E'\\x02', QUOTE E'\\x01', ESCAPE E'\\x01')"
                )
                with connection.cursor() as cursor, cursor.copy(statement.encode()) as copy:
                    for block in copy:
                        data = bytes(block)
                        handle.write(data)
                        plain += len(data)
                        written += data.count(b"\n")
            else:
                with connection.cursor(name="all") as cursor:
                    cursor.itersize = base.STREAM_ROWS
                    cursor.execute(query.encode())
                    names = [column.name for column in cursor.description or ()]
                    for row in cursor:
                        values = dict(zip(names, row, strict=True))
                        data = (json.dumps(values, ensure_ascii=False, default=str) + "\n").encode()
                        handle.write(data)
                        plain += len(data)
                        written += 1
        spent = time.perf_counter() - started
        packed = target.stat().st_size
    return {
        "written": written,
        "seconds": spent,
        "bytes": plain,
        "packed": packed,
        "peak_memory_mb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
    }


def measure_dump(log, url: str, form: str, level: int, rows: int | None) -> None:
    """메모리를 따로 재려고 자식 프로세스에서 돈다."""
    command = [sys.executable, str(HERE / "run.py"), "--dump", url, form, str(level)]
    if rows is not None:
        command.append(str(rows))
    done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", check=False)
    maker = {"copy": "데이터베이스가 줄을 만듦", "python": "파이썬이 줄을 만듦"}[form]
    if done.returncode != 0:
        log.line(f"  {maker}, 압축 단계 {level}: 실패 {done.stderr[-400:]}")
        return
    result = json.loads(done.stdout)
    log.line(
        f"  {maker}, 압축 단계 {level}: {result['written']:,}줄, 걸린 시간"
        f" {result['seconds']:.1f}초, 압축하기 전 {base.size_text(result['bytes'])}, 압축한 파일"
        f" {base.size_text(result['packed'])}, 프로세스의 가장 큰 메모리"
        f" {result['peak_memory_mb']:.0f}MB"
    )


async def try_time_limit(url: str) -> list[str]:
    """제품의 엔진으로 제한 시간을 건 문장이 어떻게 끝나는지와 그 뒤의 질의가 되는지를 본다."""
    engine = create_engine(url)
    lines: list[str] = []
    slow = sa.text(
        "SELECT count(*) FROM audit_events WHERE target_name ILIKE '%계획서 499999%' OR"
        " document_key ILIKE '%계획서 499999%'"
    )
    try:
        started = time.perf_counter()
        try:
            async with engine.begin() as connection:
                await connection.execute(sa.text("SET LOCAL statement_timeout = '500ms'"))
                await connection.execute(slow)
            lines.append("  제한 시간을 넘기지 않았다")
        except sa.exc.DBAPIError as error:
            spent = time.perf_counter() - started
            cause = error.orig
            state = getattr(cause, "sqlstate", None)
            lines.append(
                f"  500ms를 건 문장: {spent * 1000:.0f}ms 뒤 {type(error).__name__}, 원인"
                f" {type(cause).__name__}, SQLSTATE {state}, 연결을 버렸는가"
                f" {error.connection_invalidated}"
            )
        async with engine.connect() as connection:
            limit = await connection.scalar(sa.text("SHOW statement_timeout"))
            answer = await connection.scalar(sa.text("SELECT 1"))
            lines.append(f"  같은 풀의 다음 질의: {answer}, 그 연결의 statement_timeout {limit}")
    finally:
        await engine.dispose()
    return lines


async def repeat_statement(url: str, mode: str, statement: str, values) -> list[str]:
    """한 연결에서 지난 30일의 건수를 열두 번 센 뒤 같은 문장으로 3년의 건수를 두 번 센다."""
    engine = create_engine(url)
    lines: list[str] = []
    try:
        async with engine.connect() as connection:
            for (label, period), times in zip(base.PERIODS, (12, 2), strict=True):
                samples: list[float] = []
                for _ in range(times):
                    async with connection.begin():
                        await connection.execute(sa.text(f"SET LOCAL plan_cache_mode = {mode}"))
                        started = time.perf_counter()
                        await connection.exec_driver_sql(statement, {**values, "period": period})
                        samples.append(time.perf_counter() - started)
                lines.append(f"  {mode}, {label}: {base.milliseconds(samples)}({times}번)")
    finally:
        await engine.dispose()
    return lines


def deep_pages(log, cursor, as_of: datetime, rows: int) -> None:
    for page in (1, 2_000, 100_000):
        skipped = (page - 1) * base.PAGE
        if skipped >= rows:
            continue
        cursor.execute(
            b"SELECT occurred_at, id FROM audit_events WHERE occurred_at <= %(as_of)s"
            b" ORDER BY occurred_at DESC, id DESC OFFSET %(skipped)s LIMIT 1",
            {"as_of": as_of, "skipped": max(skipped - 1, 0)},
        )
        last = cursor.fetchone()
        where = "TRUE" if skipped == 0 else "(occurred_at, id) < (%(at)s, %(id)s)"
        parameters = {"period": "1096 days", "as_of": as_of, "at": last[0], "id": last[1]}
        samples, _rows = base.repeat(cursor, list_statement(where), parameters)
        log.line(f"  {page:,}쪽: {base.milliseconds(samples)}")


def environment(log, cursor) -> None:
    log.line("== 0. 환경")
    log.line(f"  Docker {base.docker('version', '--format', '{{.Server.Version}}').stdout.strip()}")
    log.line(f"  이미지 {base.IMAGE} {base.docker('images', '-q', base.IMAGE).stdout.strip()}")
    log.line(f"  {base.one(cursor, 'SELECT version()')}")
    for setting in ("shared_buffers", "work_mem", "random_page_cost", "effective_cache_size"):
        log.line(f"  {setting} = {base.one(cursor, f'SHOW {setting}')}")
    commit = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=False
    ).stdout.strip()
    log.line(f"  저장소 커밋 {commit}")
    with open("/proc/meminfo", encoding="utf-8") as memory:
        log.line(f"  {memory.readline().strip()}")


def seed(log, cursor, rows: int) -> None:
    log.line("== 1. 씨 뿌리기")
    started = time.perf_counter()
    cursor.execute(base.CREATE_TABLES)
    cursor.execute(base.SEED_WORDS)
    cursor.execute(
        base.SEED_AUDIT,
        {
            "rows": rows,
            "human_actions": list(base.HUMAN_ACTIONS),
            "human_count": len(base.HUMAN_ACTIONS),
        },
    )
    cursor.execute("ALTER TABLE audit_events ALTER COLUMN id DROP IDENTITY")
    cursor.execute(
        "ALTER TABLE audit_events ALTER COLUMN id TYPE uuid USING uuidv7(occurred_at - now())"
    )
    cursor.execute("SET maintenance_work_mem = '1GB'")
    cursor.execute("ALTER TABLE audit_events ADD CONSTRAINT pk_audit_events PRIMARY KEY (id)")
    cursor.execute("VACUUM (ANALYZE) audit_events")
    heap = int(str(base.one(cursor, "SELECT pg_table_size('audit_events')")))
    log.line(
        f"  감사 기록 {rows:,}줄: {time.perf_counter() - started:.0f}초, 표(색인 제외)"
        f" {base.size_text(heap)}, 기본 키 {index_size(cursor, 'pk_audit_events')}"
    )


def run(log, url: str, name: str, rows: int, *, drop_caches: bool) -> None:
    with psycopg.connect(url, autocommit=True) as connection, connection.cursor() as cursor:
        environment(log, cursor)
        cursor.execute("SET plan_cache_mode = 'force_custom_plan'")
        seed(log, cursor, rows)
        as_of = datetime.now(UTC)
        rare = next(item for item in base.FILTERS if item.name == "대상 글, 드문 글")
        for title, statement in (("때와 번호 두 칸", TWO_COLUMNS), ("때 한 칸", ONE_COLUMN)):
            log.line(f"== 2. 지난 30일에서 대상의 글 찾기: {title} 색인")
            cursor.execute("DROP INDEX IF EXISTS ix_occurred")
            cursor.execute(statement.encode())
            cursor.execute("ANALYZE audit_events")
            log.line(f"  크기 {index_size(cursor, 'ix_occurred')}")
            measure(log, cursor, as_of, TEXT_NAMES, base.PERIODS[:1])
            base.explain(
                log,
                cursor,
                "대상 글, 드문 글, 30일, 첫 쪽",
                list_statement(rare.where),
                {**rare.parameters, "period": "30 days", "as_of": as_of},
            )

        log.line(f"== 3. 고른 묶음(때 한 칸, {', '.join(title for title, _ in REST)})")
        for title, statement in REST:
            started = time.perf_counter()
            cursor.execute(statement.encode())
            spent = time.perf_counter() - started
            found = statement.split(" ")[2]
            log.line(f"  색인 {title}: {spent:.1f}초, {index_size(cursor, found)}")
        cursor.execute("VACUUM (ANALYZE) audit_events")
        measure(log, cursor, as_of, None, base.PERIODS)
        base.explain(
            log,
            cursor,
            "대상 글, 드문 글, 3년, 건수",
            count_statement(rare.where),
            {**rare.parameters, "period": base.PERIODS[1][1], "as_of": as_of},
        )

        log.line("== 4. 깊은 쪽(조건 없음, 마지막 줄의 때와 번호로)")
        deep_pages(log, cursor, as_of, rows)

    with psycopg.connect(url) as writer:
        log.line("== 5. 줄 쓰기")
        writer.execute("ALTER TABLE audit_events ALTER COLUMN id SET DEFAULT uuidv7()")
        base.measure_insert(log, writer, "줄 하나")

    log.line("== 6. 제한 시간을 넘긴 문장(제품의 엔진)")
    for line in run_in_selector_loop(try_time_limit(url)):
        log.line(line)

    log.line("== 7. 기록을 압축 파일로 적기")
    for form, level in (("python", 6), ("python", 1), ("copy", 6), ("copy", 1)):
        measure_dump(log, url, form, level, DUMP_ROWS)
    log.line("  줄 모두")
    measure_dump(log, url, "python", 1, None)

    log.line("== 8. 되풀이한 문장의 계획(제품의 엔진): 대상 글, 드문 글, 건수")
    for mode in ("auto", "force_custom_plan"):
        values = {**rare.parameters, "as_of": as_of}
        for line in run_in_selector_loop(
            repeat_statement(url, mode, count_statement(rare.where), values)
        ):
            log.line(line)

    log.line("== 9. 대상의 글에 세 글자씩 끊은 색인을 더하면")
    with psycopg.connect(url, autocommit=True) as connection, connection.cursor() as cursor:
        cursor.execute("SET plan_cache_mode = 'force_custom_plan'")
        cursor.execute("SET maintenance_work_mem = '1GB'")
        cursor.execute("CREATE EXTENSION pg_trgm")
        started = time.perf_counter()
        cursor.execute(base.TEXT_INDEX[1].encode())
        log.line(f"  만들기 {time.perf_counter() - started:.1f}초, {index_size(cursor, 'ix_text')}")
        cursor.execute("VACUUM (ANALYZE) audit_events")
        measure(log, cursor, as_of, TEXT_NAMES, base.PERIODS)
    with psycopg.connect(url) as writer:
        base.measure_insert(log, writer, "줄 하나 쓰기")
        writer.execute("DROP INDEX ix_text")
        writer.commit()

    if drop_caches:
        log.line("== 10. PostgreSQL을 다시 띄우고 디스크 캐시를 비운 뒤")
        for item_name, label, what in COLD:
            item = next(found for found in base.FILTERS if found.name == item_name)
            make = list_statement if what == "첫 쪽" else count_statement
            base.docker("restart", name)
            base.wait_ready(url)
            subprocess.run(["sync"], check=False)
            Path("/proc/sys/vm/drop_caches").write_text("3", encoding="utf-8")
            with psycopg.connect(url, autocommit=True) as fresh, fresh.cursor() as cold:
                spent, _rows = base.timed_fetch(
                    cold,
                    make(item.where),
                    {
                        **item.parameters,
                        "period": dict(base.PERIODS)[label],
                        "as_of": datetime.now(UTC),
                    },
                )
            log.line(f"  {item_name}, {label}, {what}: {spent * 1000:.0f}ms(한 번)")


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "--dump":
        url, form, level = sys.argv[2:5]
        rows = int(sys.argv[5]) if len(sys.argv) > 5 else None
        print(json.dumps(dump(url, form, int(level), rows)))
        return 0
    parser = argparse.ArgumentParser()
    parser.add_argument("--rows", type=int, default=11_000_000)
    parser.add_argument("--port", type=int, default=25446)
    parser.add_argument("--drop-caches", action="store_true")
    parser.add_argument("--out", type=Path, default=HERE / "run_out.txt")
    options = parser.parse_args()
    name = f"rag-audit-index-{secrets.token_hex(4)}"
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
