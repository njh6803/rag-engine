"""요청자가 볼 수 있는 문서를 그룹마다 세는 시간을, 문서 100,000건이 든 제품의 스키마에서 잰다.

지식베이스 목록은 문서 수를 내고, ADR 0033은 그 수를 요청자가 볼 수 있는 것만 세게 정했다. 문서마다
붙은 대상까지 봐야 하므로 세는 일이 얼마나 느려지는지 본다. 지금 제품이 세는 문장(대상을 보지 않는
것)과 대상을 보는 문장 넷을 견준다.

- 배열 겹침: `문서의 대상 && 요청자의 접근 그룹`. PostgreSQL이 두 목록을 하나씩 모두 견준다.
- 이름마다 찾기: 문서의 이름을 하나씩 꺼내 요청자의 목록에 있는지 본다(`= ANY(목록)`). 값을 알고
  짠 계획과 모르고 짠 일반 계획(같은 문장을 여러 번 돌린 연결이 고를 수 있다)을 따로 잰다.
- 키로 찾기: 요청자의 목록을 키가 이름인 JSON으로 넘기고 이름이 키에 있는지 본다(`?`).
- 묶음에서 찾기: 요청자의 목록을 표로 풀어 그 안에 있는지 본다(`IN (SELECT …)`).

문서에 대상이 없을 때, 절반에 3개씩 붙었을 때, 모두에 3개씩, 모두에 100개씩 붙었을 때를 차례로
만든다. 요청자는 접근 그룹이 5개일 때와 1,000개일 때다. 요청자의 접근 그룹은 문서의 것과 하나도
겹치지 않게 해서 끝까지 견줘야 하는 가장 비싼 때를 잰다. 대상의 칸은 제품의 마이그레이션이 아직 없어
이 스크립트가 SQL로 더한다.

`linked`를 주면 다른 것을 잰다. 문서를 그룹마다 하나씩 연결된 가져오는 원천 20개에 나눠 넣고, 원천에
지금 연결된 그룹까지 볼 수 있어야 세는 문장이 얼마나 더 걸리는지 본다. 원천의 문서를 다른 그룹으로
옮기는 동안에는 두 그룹이 다르기 때문이다. 재는 때는 문서의 그룹과 원천의 그룹이 같은 때다. 문서마다
제 원천을 찾아보는 모양과, 볼 수 없는 원천의 목록을 먼저 한 번 구해 두는 모양을 견준다.

쓰는 법: visible_counts.py [linked]
환경 변수: PROBE_DATABASE_URL(빈 데이터베이스. `postgresql://` 주소). 둘을 다 돌리려면 저마다 빈
데이터베이스를 준다.
"""

import json
import os
import statistics
import sys
import time
import uuid
from itertools import product

import psycopg

from rag_engine.adapters.postgres.migrate import upgrade_to_head

DATABASE = os.environ["PROBE_DATABASE_URL"]
DOCUMENTS, GROUPS, TIMES, LIMIT_SECONDS = 100_000, 20, 5, 10

LIVE = """
d.deleted_at IS NULL
AND NOT EXISTS (SELECT 1 FROM sources s WHERE s.id = d.source_id AND s.deleted_at IS NOT NULL)
AND d.group_id = ANY(%(groups)s::uuid[])
"""
# 원천에 지금 연결된 그룹도 볼 수 있어야 한다. 밀어 넣는 원천은 그 칸이 비어 있어 걸리지 않는다.
LINKED = """
NOT EXISTS (SELECT 1 FROM sources s
  WHERE s.id = d.source_id AND s.group_id <> ALL(%(groups)s::uuid[]))
"""
# 같은 뜻을, 볼 수 없는 그룹에 연결된 원천의 목록을 질의마다 한 번만 구해서 본다.
HIDDEN = """
d.source_id <> ALL(ARRAY(
  SELECT s.id FROM sources s WHERE s.group_id <> ALL(%(groups)s::uuid[])))
"""
NO_TARGETS = "(d.target_groups = '{}' AND d.target_people = '{}')"


def by_name(found: str) -> str:
    """문서의 접근 그룹 이름을 하나씩 꺼내 `found`로 보는 조건."""
    return f"""
      ({NO_TARGETS}
       OR EXISTS (SELECT 1 FROM unnest(d.target_groups) AS t(name) WHERE {found})
       OR %(id)s::text = ANY(d.target_people))
    """


OVERLAP = f"""
  ({NO_TARGETS} OR d.target_groups && %(names)s::text[] OR d.target_people && %(ids)s::text[])
"""
ANY = by_name("t.name = ANY(%(names)s::text[])")
# (이름, 조건, 계획). 계획의 `generic`은 값을 모르고 짠 일반 계획이다.
SHAPES = (
    ("대상을 보지 않기(지금 제품)", "true", "custom"),
    ("배열 겹침", OVERLAP, "custom"),
    ("이름마다 찾기", ANY, "custom"),
    ("이름마다 찾기, 일반 계획", ANY, "generic"),
    ("키로 찾기, 일반 계획", by_name("%(keys)s::jsonb ? t.name"), "generic"),
    (
        "묶음에서 찾기, 일반 계획",
        by_name("t.name IN (SELECT unnest(%(names)s::text[]))"),
        "generic",
    ),
)
KEYS = by_name("%(keys)s::jsonb ? t.name")
LINKED_SHAPES = (
    ("대상을 보지 않기(지금 제품)", "true", "generic"),
    ("키로 찾기", KEYS, "generic"),
    ("키로 찾기, 원천의 그룹도(문서마다 찾기)", f"{KEYS} AND {LINKED}", "generic"),
    ("키로 찾기, 원천의 그룹도(목록을 먼저 구하기)", f"{KEYS} AND {HIDDEN}", "generic"),
)


def seed(connection: psycopg.Connection, *, linked: bool) -> list[uuid.UUID]:
    groups = [uuid.uuid4() for _ in range(GROUPS)]
    with connection.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO groups (id, name, is_default) VALUES (%s, %s, false)",
            [(group, f"그룹 {at}") for at, group in enumerate(groups)],
        )
    sources = [uuid.uuid4() for _ in groups] if linked else [uuid.uuid4()]
    if linked:
        with connection.cursor() as cursor:
            cursor.executemany(
                "INSERT INTO sources (id, name, kind, connector, config, group_id)"
                " VALUES (%s, %s, 'pull', 'folder', '{}', %s)",
                [
                    (source, f"원천 {at}", group)
                    for at, (source, group) in enumerate(zip(sources, groups, strict=True))
                ],
            )
    else:
        connection.execute(
            "INSERT INTO sources (id, name, kind) VALUES (%s, 'probe', 'push')", sources
        )
    connection.execute(
        """
        INSERT INTO documents (id, source_id, key, group_id, title, mime, size_bytes, content_hash,
          updated_at, status, generation, created_at, modified_at)
        SELECT uuidv7(), (%(sources)s::uuid[])[1 + (i %% %(split)s)], 'doc-' || i,
          (%(groups)s::uuid[])[1 + (i %% %(n)s)],
          '문서 ' || i, 'text/plain', 1000, md5('doc-' || i),
          now() - random() * interval '43800 hours', 'parsed', 1, now(), now()
        FROM generate_series(1, %(count)s) AS i
        """,
        {
            "sources": sources,
            "split": len(sources),
            "groups": groups,
            "n": GROUPS,
            "count": DOCUMENTS,
        },
    )
    for column in ("target_groups", "target_people"):
        connection.execute(
            f"ALTER TABLE documents ADD COLUMN {column} text[] NOT NULL DEFAULT '{{}}'"
        )
    return groups


def put_targets(connection: psycopg.Connection, amount: int, every: int) -> None:
    """`every`건마다 한 건에 접근 그룹 `amount - 1`개와 개인 하나를 붙이고 나머지는 비운다."""
    connection.execute(
        """
        UPDATE documents d SET
          target_groups = CASE WHEN n.i %% %(every)s = 0
            THEN ARRAY(SELECT '부서 ' || (n.i * 7 + k) %% 3000 FROM generate_series(1, %(more)s) k)
            ELSE '{}' END,
          target_people = CASE WHEN n.i %% %(every)s = 0
            THEN ARRAY['2023' || lpad(n.i::text, 6, '0')] ELSE '{}' END
        FROM (SELECT id, substr(key, 5)::int AS i FROM documents) n WHERE n.id = d.id
        """,
        {"every": every, "more": amount - 1},
    )
    connection.execute("VACUUM FULL ANALYZE documents")


def count(
    connection: psycopg.Connection, asked: str, given: dict[str, object], plan: str
) -> tuple[list[float], int]:
    """세는 데 걸린 밀리초들과 센 문서의 수. 한 번이 `LIMIT_SECONDS`를 넘으면 빈 목록이다."""
    connection.execute(f"SET plan_cache_mode = force_{plan}_plan")
    connection.execute(f"SET statement_timeout = '{LIMIT_SECONDS}s'")
    times, counted = list[float](), 0
    for _ in range(TIMES):
        began = time.perf_counter()
        try:
            rows = connection.execute(asked, given, prepare=True).fetchall()
        except psycopg.errors.QueryCanceled:
            return [], 0
        times.append((time.perf_counter() - began) * 1000)
        counted = sum(row[1] for row in rows)
    return times, counted


def main() -> None:
    linked = sys.argv[1:] == ["linked"]
    upgrade_to_head(DATABASE)
    with psycopg.connect(DATABASE, autocommit=True) as connection:
        print(connection.execute("SELECT version()").fetchall()[0][0].split(" on ")[0])
        groups = seed(connection, linked=linked)
        cases = (("대상이 하나도 없음", 0, 1), ("절반에 3개", 3, 2), ("모두에 3개", 3, 1))
        shapes = LINKED_SHAPES if linked else SHAPES
        if linked:
            print(f"가져오는 원천 {GROUPS}개, 원천마다 그룹 하나. 계획은 모두 일반 계획이다.")
        for label, amount, every in (*cases, ("모두에 100개", 100, 1)):
            if amount:
                put_targets(connection, amount, every)
            else:
                connection.execute("VACUUM FULL ANALYZE documents")
            size = connection.execute(
                "SELECT pg_size_pretty(pg_total_relation_size('documents'))"
            ).fetchall()[0][0]
            print(f"문서 {DOCUMENTS:,}건, 대상: {label}. 표와 색인의 크기 {size}")
            seen_by = (GROUPS, GROUPS // 2) if linked else (GROUPS,)
            for held, seen in product((5, 1_000), seen_by):
                who = f"요청자의 접근 그룹 {held:,}개"
                who += f", 볼 수 있는 그룹 {seen}개" if linked else ""
                given = {
                    "groups": groups[:seen],
                    "names": [f"없는 부서 {at}" for at in range(held)],
                    "ids": ["없는 사람"],
                    "id": "없는 사람",
                    "keys": json.dumps({f"없는 부서 {at}": 1 for at in range(held)}),
                }
                for shape, condition, plan in shapes:
                    if shape.startswith("대상을 보지") and held != 5:
                        continue
                    asked = f"""
                    SELECT d.group_id, count(*) FROM documents d WHERE {LIVE} AND {condition}
                    GROUP BY d.group_id
                    """
                    times, counted = count(connection, asked, given, plan)
                    if not times:
                        print(
                            f"  {who}, {shape}: {LIMIT_SECONDS}초가 넘어 멈춤",
                            flush=True,
                        )
                        continue
                    print(
                        f"  {who}, {shape}:"
                        f" 가운데값 {statistics.median(times):,.0f}ms,"
                        f" 가장 느린 것 {max(times):,.0f}ms,"
                        f" 센 문서 {counted:,}건 (n={len(times)})",
                        flush=True,
                    )


if __name__ == "__main__":
    main()
