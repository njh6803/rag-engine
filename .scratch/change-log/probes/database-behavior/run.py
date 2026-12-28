"""change-log 명세의 프로브. 명세가 기대는 데이터베이스의 동작 넷을 작은 표에서 본다. 앞의 프로브와
달리 걸린 시간이 아니라 되는지를 본다.

    uv run python .scratch/change-log/probes/database-behavior/run.py [--port 25449]
    [--out <출력 파일>]

하는 일(출력의 머리글 차례)
0. 환경을 찍는다.
1. 앞 프로브와 같은 씨를 300,000줄 뿌리고, 제목에 숫자가 없는 문서 다섯 줄을 더한다. 색인은 앞
   프로브가 고른 묶음에 세 글자씩 끊은 색인(`fastupdate = off`)을 더한 것이다.
2. 한글만으로 찾기. 세 글자씩 끊는 확장(`pg_trgm`)은 무엇이 글자인지를 데이터베이스의 언어 설정으로
   가린다. 앞 프로브의 드문 글에는 숫자가 섞여 있어서, 한글만 적어도 그 색인으로 찾는지는 드러나지
   않았다. 이미지의 기본 설정으로 만든 데이터베이스와 언어 설정이 `C`인 데이터베이스에서 한글
   낱말을 몇 조각으로 끊는지 찍고, 기본 설정에서 한글 세 글자를 찾는 계획을 찍는다.
3. 쉬는 시간의 한도. 제품의 엔진(`create_engine`)으로 읽기 전용 트랜잭션을 열고
   `idle_in_transaction_session_timeout`을 2초로 건 뒤 3초를 쉰다. 데이터베이스가 그 연결을
   끊는지, 다음 문장이 무슨 예외를 내는지, 같은 풀의 다음 질의가 되는지를 본다.
4. 값을 보지 않고 세운 계획이 시험에서 보이는지. 줄이 1,000개인 표에서 같은 목록 질의를 한 연결로
   스무 번 돌리고, 데이터베이스가 센 값(`pg_prepared_statements`)을 찍는다. `plan_cache_mode`를
   그대로 둔 때와 `force_custom_plan`을 건 때를 견준다.
5. 글 찾기가 그 색인을 쓸 수 있는 꼴인지 시험에서 보이는지. 줄이 1,000개인 표에서 표 전체 읽기를
   끄고 두 꼴의 질의(`ILIKE`, `lower(...) LIKE`)의 계획을 찍는다.

표의 모양은 명세가 정하려는 것을 SQL로 옮긴 것이고 제품의 코드가 아니다(그 코드는 아직 없다). 결과는
미리 적은 기대와 견주지 않고 그대로 찍는다.

필요한 것: Docker Engine, 이미지 `pgvector/pgvector:0.8.7-pg18-trixie`, 이 저장소의 `uv` 환경.
호스트 포트 하나(기본 25449)를 127.0.0.1에만 연다. 바깥 네트워크를 쓰지 않는다.

만드는 것: 컨테이너 `rag-audit-behavior-<무작위 8자>`와 그 익명 볼륨. 끝나면 `docker rm -f -v`로 그
컨테이너와 볼륨만 지운다.
"""

import argparse
import asyncio
import importlib.util
import secrets
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

import psycopg
import sqlalchemy as sa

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

ROWS: Final = 300_000
SMALL_ROWS: Final = 1_000
REPEATS: Final = 20
YEARS: Final = base.PERIODS[1][1]
TEXT: Final = base.FILTERS[7].where
LOWERED: Final = "(lower(target_name) LIKE %(text)s OR lower(document_key) LIKE %(text)s)"

KOREAN_ONLY: Final = """
INSERT INTO audit_events (occurred_at, action, outcome, actor_kind, actor_name, actor_id,
    target_kind, target_id, target_name, document_key, source_id, source_name, request_id)
SELECT now() - n * interval '100 days', 'document_added', 'succeeded', 'token', 'groupware-push',
    '00000000-0000-7000-8000-000000000001', 'document', md5('korean' || n)::uuid::text,
    '직장어린이집 보육 기준', 'policies/복지/직장어린이집 보육 기준.hwp',
    '00000000-0000-7000-9000-000000000012', 'gw-notice-12', uuidv7()
FROM generate_series(1, 5) AS n
"""


class Quiet:
    """둘째 데이터베이스에 씨를 뿌릴 때 출력을 되풀이하지 않는다."""

    def line(self, text: str = "") -> None:
        del text


def fill(log, cursor, rows: int) -> None:
    chosen.seed(log, cursor, rows)
    cursor.execute("ALTER TABLE audit_events ALTER COLUMN id SET DEFAULT uuidv7()")
    cursor.execute(KOREAN_ONLY.encode())
    cursor.execute(chosen.ONE_COLUMN.encode())
    for _title, statement in chosen.REST:
        cursor.execute(statement.encode())
    cursor.execute("CREATE EXTENSION pg_trgm")
    cursor.execute((base.TEXT_INDEX[1] + " WITH (fastupdate = off)").encode())
    cursor.execute("VACUUM (ANALYZE) audit_events")


def show_language(log, cursor, title: str) -> None:
    cursor.execute(
        "SELECT pg_encoding_to_char(encoding), datcollate, datctype, datlocprovider::text"
        " FROM pg_database WHERE datname = current_database()"
    )
    encoding, collate, ctype, provider = cursor.fetchone()
    log.line(f"  {title}: {encoding}, 정렬 {collate}, 글자 {ctype}, 제공자 {provider}")
    for word in ("어린이", "취업규칙", "휴가", "HR-2026"):
        cursor.execute("SELECT show_trgm(%s)", (word,))
        pieces = cursor.fetchone()[0]
        log.line(f"    '{word}'를 끊은 조각 {len(pieces)}개")


async def idle_limit(url: str) -> list[str]:
    engine = create_engine(url)
    lines: list[str] = []
    alive = sa.text("SELECT count(*) FROM pg_stat_activity WHERE pid = :pid")
    try:
        async with engine.connect() as reader:
            await reader.execution_options(
                isolation_level="REPEATABLE READ", postgresql_readonly=True
            )
            await reader.execute(sa.text("SET LOCAL idle_in_transaction_session_timeout = '2s'"))
            pid = await reader.scalar(sa.text("SELECT pg_backend_pid()"))
            async with engine.connect() as other:
                lines.append(
                    f"  쉬기 전에 그 연결이 살아 있는가: {await other.scalar(alive, {'pid': pid})}"
                )
            await asyncio.sleep(3)
            async with engine.connect() as other:
                lines.append(f"  3초를 쉰 뒤: {await other.scalar(alive, {'pid': pid})}")
            try:
                await reader.scalar(sa.text("SELECT count(*) FROM audit_events"))
                lines.append("  다음 문장이 그대로 돌았다")
            except sa.exc.DBAPIError as error:
                cause = error.orig
                lines.append(
                    f"  다음 문장: {type(error).__name__}, 원인 {type(cause).__name__}, SQLSTATE"
                    f" {getattr(cause, 'sqlstate', None)}, 연결을 버렸는가"
                    f" {error.connection_invalidated}"
                )
        async with engine.connect() as connection:
            answer = await connection.scalar(sa.text("SELECT 1"))
            limit = await connection.scalar(sa.text("SHOW idle_in_transaction_session_timeout"))
            level = await connection.scalar(sa.text("SHOW transaction_isolation"))
            lines.append(
                f"  같은 풀의 다음 질의: {answer}, 그 연결의 쉬는 시간의 한도 {limit}, 격리 수준"
                f" {level}"
            )
    finally:
        await engine.dispose()
    return lines


async def count_plans(url: str, mode: str) -> str:
    engine = create_engine(url)
    try:
        async with engine.connect() as connection:
            values = {"text": "%보육%", "period": YEARS, "as_of": datetime.now(UTC)}
            for _ in range(REPEATS):
                async with connection.begin():
                    await connection.execute(sa.text(f"SET LOCAL plan_cache_mode = {mode}"))
                    await connection.exec_driver_sql(chosen.list_statement(TEXT), values)
            found = await connection.execute(
                sa.text(
                    "SELECT generic_plans, custom_plans FROM pg_prepared_statements"
                    " WHERE statement LIKE '%FROM audit_events%'"
                )
            )
            generic, custom = found.one()
    finally:
        await engine.dispose()
    return f"  {mode}: 값을 보지 않고 세운 계획 {generic}번, 값을 보고 세운 계획 {custom}번"


def run(log, server: str) -> None:
    with (
        psycopg.connect(f"{server}/probe", autocommit=True) as connection,
        connection.cursor() as cursor,
    ):
        chosen.environment(log, cursor)
        fill(log, cursor, ROWS)
        log.line("== 2. 한글만으로 찾기")
        cursor.execute(
            "SELECT version, superuser, trusted FROM pg_available_extension_versions"
            " WHERE name = 'pg_trgm' AND installed"
        )
        version, superuser, trusted = cursor.fetchone()
        log.line(f"  pg_trgm {version}: superuser = {superuser}, trusted = {trusted}")
        show_language(log, cursor, "이미지의 기본 설정")
        cursor.execute(
            "CREATE DATABASE probe_c TEMPLATE template0 ENCODING 'UTF8' LC_COLLATE 'C' LC_CTYPE 'C'"
        )
        with (
            psycopg.connect(f"{server}/probe_c", autocommit=True) as plain,
            plain.cursor() as other,
        ):
            other.execute("CREATE EXTENSION pg_trgm")
            show_language(log, other, "언어 설정이 C")
        for text in ("%어린이%", "%보육%"):
            base.explain(
                log,
                cursor,
                f"{text}, 3년, 첫 쪽",
                chosen.list_statement(TEXT),
                {"text": text, "period": YEARS, "as_of": datetime.now(UTC)},
            )

        log.line("== 3. 쉬는 시간의 한도")
        for line in run_in_selector_loop(idle_limit(f"{server}/probe")):
            log.line(line)

        cursor.execute("CREATE DATABASE probe_small TEMPLATE template0")
    with (
        psycopg.connect(f"{server}/probe_small", autocommit=True) as connection,
        connection.cursor() as cursor,
    ):
        fill(Quiet(), cursor, SMALL_ROWS)
        log.line(f"== 4. 같은 목록 질의를 {REPEATS}번 되풀이한 뒤의 계획({SMALL_ROWS:,}줄)")
        for mode in ("auto", "force_custom_plan"):
            log.line(run_in_selector_loop(count_plans(f"{server}/probe_small", mode)))

        log.line(f"== 5. 글의 색인을 쓸 수 있는 꼴인지({SMALL_ROWS:,}줄, 표 전체 읽기를 끔)")
        cursor.execute("SET enable_seqscan = off")
        for title, where in (("ILIKE", TEXT), ("lower(...) LIKE", LOWERED)):
            cursor.execute(
                ("EXPLAIN " + chosen.count_statement(where)).encode(),
                {"text": "%어린이%", "period": YEARS, "as_of": datetime.now(UTC)},
            )
            used = sorted(
                {
                    word
                    for (row,) in cursor.fetchall()
                    for word in str(row).split()
                    if word.startswith("ix_")
                }
            )
            log.line(f"  {title}: 계획에 나온 색인 {', '.join(used) or '없음'}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=25449)
    parser.add_argument("--out", type=Path, default=HERE / "run_out.txt")
    options = parser.parse_args()
    name = f"rag-audit-behavior-{secrets.token_hex(4)}"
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
        "-p",
        f"127.0.0.1:{options.port}:5432",
        base.IMAGE,
    )
    if started.returncode != 0:
        print(started.stderr, file=sys.stderr)
        return 1
    server = f"postgresql://probe:probe@127.0.0.1:{options.port}"
    try:
        # 이미지는 처음 초기화하는 동안 임시 서버를 유닉스 소켓에만 띄우므로 TCP로 기다린다.
        base.wait_ready(f"{server}/probe")
        with options.out.open("w", encoding="utf-8", newline="\n") as handle:
            run(base.Log(handle), server)
    finally:
        base.docker("rm", "-f", "-v", name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
