"""마이그레이션 0012가 만드는 평가의 표 아홉과 작업의 새 종류 둘(eval-screen 명세 "데이터 모델과
마이그레이션"). 뒤의 티켓은 마이그레이션을 더하지 않으므로, 뒤에 쓰는 칸이 지금 있는지도 본다.
제약은 위반하는 줄을 실제로 넣어 보는 것으로 확인한다.
"""

from typing import Literal
from uuid import UUID

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from psycopg import errors, sql
from psycopg.types.json import Jsonb
from sqlalchemy.exc import IntegrityError
from tests.adapters.test_migrations import NOW

from rag_engine.adapters.postgres.migrate import MIGRATIONS_DIRECTORY, async_database_url
from rag_engine.domain.identifiers import new_id

QUEUED_INDEX = "uq_jobs_evaluation_run_queued"
EVALUATION_KINDS = ("run_evaluation", "judge_evaluation")

EXPECTED_COLUMNS = {
    "eval_sets": {"id", "name", "description", "modified_at", "created_at"},
    "eval_queries": {
        "id",
        "eval_set_id",
        "position",
        "query",
        "style",
        "style_auto",
        "tags",
        "fingerprint",
    },
    "eval_evidence": {
        "id",
        "query_id",
        "position",
        "source_name",
        "document_key",
        "kind",
        "passage",
        "page",
        "check_found",
        "checked_parsed_at",
    },
    "eval_runs": {
        "id",
        "eval_set_id",
        "knowledge_base_id",
        "schedule_id",
        "status",
        "eval_set_name",
        "knowledge_base_name",
        "eval_set_modified_at",
        "eval_set_fingerprint",
        "rerank",
        "judge",
        "started_by_kind",
        "started_by_name",
        "cancelled_by_kind",
        "cancelled_by_name",
        "requested_at",
        "started_at",
        "finished_at",
        "cancelled_at",
        "chunking",
        "embedding_model",
        "reranker_enabled",
        "reranker_model",
        "min_score",
        "candidates",
        "index_version_id",
        "index_version_number",
        "changed_index_version_number",
        "failure_code",
        "measured_count",
        "not_started_reason",
        "is_baseline",
        "baseline_set_at",
        "judge_job_id",
        "judgment_status",
        "judgment_skip_reason",
        "judge_model",
        "judge_prompt_version",
        "judgment_finished_at",
        "judgment_failure_code",
        "judgment_failure_category",
        "metrics",
    },
    "eval_run_queries": {
        "id",
        "run_id",
        "query_id",
        "position",
        "query",
        "style",
        "tags",
        "evidence",
        "fingerprint",
        "outcome",
        "unevaluable_evidence",
        "miss_cause",
        "stage_scores",
    },
    "eval_run_hits": {
        "id",
        "run_query_id",
        "document_id",
        "source_name",
        "document_key",
        "document_name",
        "section_path",
        "content",
        "vector_rank",
        "vector_score",
        "keyword_rank",
        "keyword_score",
        "fused_rank",
        "fused_score",
        "rerank_rank",
        "rerank_score",
        "matched_evidence",
        "relevant",
        "evidence_added_at",
        "evidence_added_by_kind",
        "evidence_added_by_name",
        "judgment_excluded",
    },
    "eval_schedules": {
        "id",
        "eval_set_id",
        "knowledge_base_id",
        "rerank",
        "judge",
        "schedule",
        "enabled",
        "next_run_at",
        "last_enabled_at",
        "drop_threshold",
        "created_at",
        "updated_at",
    },
    "eval_rerank_scores": {
        "id",
        "model",
        "query_sha256",
        "text_sha256",
        "score",
        "last_used_at",
    },
    "eval_judgments": {
        "id",
        "query_sha256",
        "text_sha256",
        "model",
        "prompt_version",
        "relevant",
        "last_used_at",
    },
}


def _connect(url: str) -> psycopg.Connection:
    return psycopg.connect(url, autocommit=True)


def _alembic(url: str, action: Literal["upgrade", "downgrade"], revision: str) -> None:
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIRECTORY))
    config.attributes["url"] = async_database_url(url)
    if action == "upgrade":
        command.upgrade(config, revision)
    else:
        command.downgrade(config, revision)


@pytest.fixture
def migrated_url(empty_database_url: str) -> str:
    _alembic(empty_database_url, "upgrade", "head")
    return empty_database_url


def _insert(connection: psycopg.Connection, table: str, **values: object) -> UUID:
    row = {"id": new_id(), **values}
    query = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
        sql.Identifier(table),
        sql.SQL(", ").join(sql.Identifier(column) for column in row),
        sql.SQL(", ").join(sql.Placeholder() for _ in row),
    )
    connection.execute(query, list(row.values()))
    identifier = row["id"]
    assert isinstance(identifier, UUID)
    return identifier


def _constraint_name(caught: pytest.ExceptionInfo[errors.IntegrityError]) -> str | None:
    return caught.value.diag.constraint_name


def _knowledge_base(connection: psycopg.Connection, name: str) -> UUID:
    return _insert(
        connection,
        "knowledge_bases",
        name=name,
        embedding_endpoint="http://tei:80",
        embedding_model="BAAI/bge-m3",
        embedding_dimensions=1024,
        chunking_strategy="structure_first",
        chunk_tokens=512,
        chunk_overlap_tokens=64,
        is_default=False,
    )


def _eval_set(connection: psycopg.Connection, name: str = "사내 규정 질의") -> UUID:
    return _insert(connection, "eval_sets", name=name, modified_at=NOW, created_at=NOW)


def _eval_query(connection: psycopg.Connection, eval_set_id: UUID, position: int = 0) -> UUID:
    return _insert(
        connection,
        "eval_queries",
        eval_set_id=eval_set_id,
        position=position,
        query="연차는 며칠인가",
        style="sentence",
        style_auto=False,
        fingerprint="지문",
    )


def _evidence(
    connection: psycopg.Connection, query_id: UUID, kind: str, extra: dict[str, object]
) -> UUID:
    values: dict[str, object] = {
        "query_id": query_id,
        "position": 0,
        "source_name": "docs",
        "document_key": "a.md",
        "kind": kind,
        **extra,
    }
    return _insert(connection, "eval_evidence", **values)


def _run(
    connection: psycopg.Connection,
    eval_set_id: UUID,
    knowledge_base_id: UUID,
    extra: dict[str, object] | None = None,
) -> UUID:
    values: dict[str, object] = {
        "eval_set_id": eval_set_id,
        "knowledge_base_id": knowledge_base_id,
        "status": "completed",
        "rerank": False,
        "started_by_kind": "account",
        "started_by_name": "kim",
        "requested_at": NOW,
        **(extra or {}),
    }
    return _insert(connection, "eval_runs", **values)


def _run_query(connection: psycopg.Connection, run_id: UUID) -> UUID:
    return _insert(
        connection,
        "eval_run_queries",
        run_id=run_id,
        query_id=new_id(),
        position=0,
        query="질의",
        style="keyword",
        evidence=Jsonb([]),
        fingerprint="지문",
    )


def _hit(connection: psycopg.Connection, run_query_id: UUID) -> UUID:
    return _insert(
        connection,
        "eval_run_hits",
        run_query_id=run_query_id,
        document_id=new_id(),
        source_name="docs",
        document_key="a.md",
        document_name="a.md",
    )


def _schedule(connection: psycopg.Connection, eval_set_id: UUID, knowledge_base_id: UUID) -> UUID:
    return _insert(
        connection,
        "eval_schedules",
        eval_set_id=eval_set_id,
        knowledge_base_id=knowledge_base_id,
        rerank=False,
        schedule="0 3 * * *",
        enabled=True,
        next_run_at=NOW,
        last_enabled_at=NOW,
        created_at=NOW,
        updated_at=NOW,
    )


def _job(
    connection: psycopg.Connection,
    kind: str,
    run_id: UUID | None,
    status: str = "queued",
    **extra: object,
) -> UUID:
    options = {} if run_id is None else {"run_id": str(run_id)}
    return _insert(
        connection,
        "jobs",
        kind=kind,
        status=status,
        run_after=NOW,
        request_id=new_id(),
        created_at=NOW,
        options=Jsonb(options),
        **extra,
    )


def _count(connection: psycopg.Connection, table: str) -> int:
    row = connection.execute(
        sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(table))
    ).fetchone()
    assert row is not None
    found: int = row[0]
    return found


def _columns(connection: psycopg.Connection, table: str) -> set[str]:
    rows = connection.execute(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema = 'public' AND table_name = %s",
        [table],
    ).fetchall()
    return {row[0] for row in rows}


def test_표_아홉의_칸이_명세대로_선다(migrated_url: str) -> None:
    with _connect(migrated_url) as connection:
        found = {table: _columns(connection, table) for table in EXPECTED_COLUMNS}

    assert found == EXPECTED_COLUMNS


def test_이미_있는_지식베이스의_LLM_내보내기_허용은_모두_거짓이다(
    empty_database_url: str,
) -> None:
    _alembic(empty_database_url, "upgrade", "0011")
    with _connect(empty_database_url) as connection:
        _knowledge_base(connection, "전사 지식")
        _knowledge_base(connection, "영업 지원")

    _alembic(empty_database_url, "upgrade", "head")

    with _connect(empty_database_url) as connection:
        rows = connection.execute("SELECT llm_export_allowed FROM knowledge_bases").fetchall()
    assert rows == [(False,), (False,)]


def test_평가_세트의_이름은_겹치지_않는다(migrated_url: str) -> None:
    with _connect(migrated_url) as connection:
        _eval_set(connection, "규정")

        with pytest.raises(errors.UniqueViolation) as second:
            _eval_set(connection, "규정")

    assert _constraint_name(second) == "uq_eval_sets_name"


@pytest.mark.parametrize(
    ("kind", "extra"),
    [
        ("passage", {"passage": "연차는 15일"}),
        ("page", {"page": 3}),
        ("document", {}),
    ],
)
def test_기대_근거의_방식과_글귀_쪽_칸이_맞으면_받는다(
    migrated_url: str, kind: str, extra: dict[str, object]
) -> None:
    with _connect(migrated_url) as connection:
        _evidence(connection, _eval_query(connection, _eval_set(connection)), kind, extra)

        assert _count(connection, "eval_evidence") == 1


@pytest.mark.parametrize(
    ("kind", "extra"),
    [
        ("passage", {}),
        ("passage", {"passage": "글", "page": 1}),
        ("page", {}),
        ("page", {"passage": "글"}),
        ("document", {"page": 1}),
        ("document", {"passage": "글"}),
    ],
)
def test_기대_근거의_방식과_칸이_어긋나면_제약에_걸린다(
    migrated_url: str, kind: str, extra: dict[str, object]
) -> None:
    with _connect(migrated_url) as connection:
        query_id = _eval_query(connection, _eval_set(connection))

        with pytest.raises(errors.CheckViolation) as caught:
            _evidence(connection, query_id, kind, extra)

    assert _constraint_name(caught) == "ck_eval_evidence_kind_fields"


def test_기준_실행은_짝마다_하나다(migrated_url: str) -> None:
    with _connect(migrated_url) as connection:
        eval_set_id = _eval_set(connection)
        knowledge_base_id = _knowledge_base(connection, "가")
        other_knowledge_base_id = _knowledge_base(connection, "나")
        baseline: dict[str, object] = {"is_baseline": True, "baseline_set_at": NOW}
        _run(connection, eval_set_id, knowledge_base_id, baseline)
        _run(connection, eval_set_id, knowledge_base_id)
        _run(connection, eval_set_id, knowledge_base_id)
        _run(connection, eval_set_id, other_knowledge_base_id, baseline)

        with pytest.raises(errors.UniqueViolation) as second:
            _run(connection, eval_set_id, knowledge_base_id, baseline)

    assert _constraint_name(second) == "uq_eval_runs_baseline"


def test_같은_짝에_일정은_하나다(migrated_url: str) -> None:
    with _connect(migrated_url) as connection:
        eval_set_id = _eval_set(connection)
        knowledge_base_id = _knowledge_base(connection, "가")
        _schedule(connection, eval_set_id, knowledge_base_id)
        _schedule(connection, eval_set_id, _knowledge_base(connection, "나"))

        with pytest.raises(errors.UniqueViolation) as second:
            _schedule(connection, eval_set_id, knowledge_base_id)

    assert _constraint_name(second) == "uq_eval_schedules_eval_set_id_knowledge_base_id"


def test_일정의_알리는_폭과_판정의_기본값이_선다(migrated_url: str) -> None:
    with _connect(migrated_url) as connection:
        _schedule(connection, _eval_set(connection), _knowledge_base(connection, "가"))

        row = connection.execute("SELECT drop_threshold, judge FROM eval_schedules").fetchone()

    assert row is not None
    assert (str(row[0]), row[1]) == ("0.020", False)


@pytest.mark.parametrize("threshold", ["0", "1.001", "-0.5"])
def test_알리는_폭은_0보다_크고_1_이하다(migrated_url: str, threshold: str) -> None:
    with _connect(migrated_url) as connection:
        _schedule(connection, _eval_set(connection), _knowledge_base(connection, "가"))

        with pytest.raises(errors.CheckViolation) as caught:
            connection.execute("UPDATE eval_schedules SET drop_threshold = %s", [threshold])

    assert _constraint_name(caught) == "ck_eval_schedules_drop_threshold"


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("status", "done"),
        ("judgment_status", "waiting"),
        ("started_by_kind", "user"),
        ("cancelled_by_kind", "user"),
    ],
)
def test_실행의_상태_칸은_정한_값만_받는다(migrated_url: str, column: str, value: str) -> None:
    with _connect(migrated_url) as connection:
        run_id = _run(connection, _eval_set(connection), _knowledge_base(connection, "가"))

        with pytest.raises(errors.CheckViolation) as caught:
            connection.execute(
                sql.SQL("UPDATE eval_runs SET {} = %s WHERE id = %s").format(
                    sql.Identifier(column)
                ),
                [value, run_id],
            )

    assert _constraint_name(caught) == f"ck_eval_runs_{column}"


def test_실행_질의의_떨어진_곳은_정한_값만_받는다(migrated_url: str) -> None:
    with _connect(migrated_url) as connection:
        run_id = _run(connection, _eval_set(connection), _knowledge_base(connection, "가"))
        _run_query(connection, run_id)

        with pytest.raises(errors.CheckViolation) as caught:
            connection.execute("UPDATE eval_run_queries SET miss_cause = 'other'")

    assert _constraint_name(caught) == "ck_eval_run_queries_miss_cause"


@pytest.mark.parametrize("table", ["eval_queries", "eval_run_queries"])
def test_문체는_관리_API의_두_값만_받는다(migrated_url: str, table: str) -> None:
    # 명령줄 도구의 평가 세트 파일은 `question`을 쓰지만 제품의 값은 `sentence`다.
    with _connect(migrated_url) as connection:
        eval_set_id = _eval_set(connection)
        _eval_query(connection, eval_set_id)
        run_id = _run(connection, eval_set_id, _knowledge_base(connection, "가"))
        _run_query(connection, run_id)

        with pytest.raises(errors.CheckViolation) as caught:
            connection.execute(
                sql.SQL("UPDATE {} SET style = 'question'").format(sql.Identifier(table))
            )

    assert _constraint_name(caught) == f"ck_{table}_style"


def test_실행의_기본값은_기준_아님이고_판정_없음이다(migrated_url: str) -> None:
    with _connect(migrated_url) as connection:
        _run(connection, _eval_set(connection), _knowledge_base(connection, "가"))

        row = connection.execute(
            "SELECT is_baseline, judgment_status, judge FROM eval_runs"
        ).fetchone()

    assert row == (False, "none", False)


def test_세트를_삭제하면_질의와_실행과_일정이_함께_삭제된다(migrated_url: str) -> None:
    with _connect(migrated_url) as connection:
        eval_set_id = _eval_set(connection)
        knowledge_base_id = _knowledge_base(connection, "가")
        query_id = _eval_query(connection, eval_set_id)
        _evidence(connection, query_id, "document", {})
        schedule_id = _schedule(connection, eval_set_id, knowledge_base_id)
        run_id = _run(connection, eval_set_id, knowledge_base_id, {"schedule_id": schedule_id})
        _hit(connection, _run_query(connection, run_id))

        connection.execute("DELETE FROM eval_sets WHERE id = %s", [eval_set_id])

        left = {table: _count(connection, table) for table in EXPECTED_COLUMNS}

    assert left == dict.fromkeys(EXPECTED_COLUMNS, 0)


def test_지식베이스를_삭제하면_그_짝의_실행과_일정이_함께_삭제된다(migrated_url: str) -> None:
    with _connect(migrated_url) as connection:
        eval_set_id = _eval_set(connection)
        knowledge_base_id = _knowledge_base(connection, "가")
        _run_query(connection, _run(connection, eval_set_id, knowledge_base_id))
        _schedule(connection, eval_set_id, knowledge_base_id)

        connection.execute("DELETE FROM knowledge_bases WHERE id = %s", [knowledge_base_id])

        left = [
            _count(connection, table)
            for table in ("eval_sets", "eval_runs", "eval_run_queries", "eval_schedules")
        ]

    assert left == [1, 0, 0, 0]


def test_일정을_삭제하면_실행은_남고_일정_칸만_빈다(migrated_url: str) -> None:
    with _connect(migrated_url) as connection:
        eval_set_id = _eval_set(connection)
        knowledge_base_id = _knowledge_base(connection, "가")
        schedule_id = _schedule(connection, eval_set_id, knowledge_base_id)
        _run(connection, eval_set_id, knowledge_base_id, {"schedule_id": schedule_id})

        connection.execute("DELETE FROM eval_schedules WHERE id = %s", [schedule_id])

        rows = connection.execute("SELECT schedule_id FROM eval_runs").fetchall()

    assert rows == [(None,)]


def test_리랭크_점수와_판정의_기록은_열쇠마다_한_줄이다(migrated_url: str) -> None:
    score: dict[str, object] = {
        "model": "m",
        "query_sha256": "q",
        "text_sha256": "t",
        "score": 0.5,
        "last_used_at": NOW,
    }
    judgment: dict[str, object] = {
        "model": "m",
        "prompt_version": 1,
        "query_sha256": "q",
        "text_sha256": "t",
        "relevant": True,
        "last_used_at": NOW,
    }
    with _connect(migrated_url) as connection:
        _insert(connection, "eval_rerank_scores", **score)
        _insert(connection, "eval_judgments", **judgment)

        with pytest.raises(errors.UniqueViolation):
            _insert(connection, "eval_rerank_scores", **score)
        with pytest.raises(errors.UniqueViolation):
            _insert(connection, "eval_judgments", **judgment)


@pytest.mark.parametrize("kind", EVALUATION_KINDS)
def test_작업의_종류_제약이_평가의_두_종류를_받고_모르는_종류를_막는다(
    migrated_url: str, kind: str
) -> None:
    with _connect(migrated_url) as connection:
        _job(connection, kind, new_id(), "succeeded")

        with pytest.raises(errors.CheckViolation) as unknown:
            _job(connection, "evaluation", new_id())

    assert _constraint_name(unknown) == "ck_jobs_kind"


@pytest.mark.parametrize("kind", EVALUATION_KINDS)
def test_평가의_작업은_문서도_원천도_가리키지_않아야_한다(migrated_url: str, kind: str) -> None:
    with _connect(migrated_url) as connection:
        source_id = _insert(connection, "sources", name="docs", kind="push")

        with pytest.raises(errors.CheckViolation) as with_source:
            _job(connection, kind, new_id(), source_id=source_id)
        with pytest.raises(errors.CheckViolation) as with_document:
            _job(connection, kind, new_id(), document_id=new_id())

    assert _constraint_name(with_source) == "ck_jobs_references_match_kind"
    assert _constraint_name(with_document) == "ck_jobs_references_match_kind"


def test_같은_실행의_같은_종류는_대기_중에_하나다(migrated_url: str) -> None:
    run_id = new_id()
    with _connect(migrated_url) as connection:
        _job(connection, "judge_evaluation", run_id, "running")
        _job(connection, "judge_evaluation", run_id)
        _job(connection, "run_evaluation", run_id)
        _job(connection, "judge_evaluation", new_id())

        with pytest.raises(errors.UniqueViolation) as second:
            _job(connection, "judge_evaluation", run_id)

    assert _constraint_name(second) == QUEUED_INDEX


def test_대기_중인_평가_작업의_실행_UUID가_비면_둘째는_막힌다(migrated_url: str) -> None:
    with _connect(migrated_url) as connection:
        _job(connection, "run_evaluation", None)

        with pytest.raises(errors.UniqueViolation) as second:
            _job(connection, "run_evaluation", None)

    assert _constraint_name(second) == QUEUED_INDEX


def test_평가의_작업_둘은_원천_단위_제약에_걸리지_않는다(migrated_url: str) -> None:
    with _connect(migrated_url) as connection:
        _job(connection, "run_evaluation", new_id(), "running")
        _job(connection, "run_evaluation", new_id(), "running")
        _job(connection, "run_evaluation", new_id())
        _job(connection, "run_evaluation", new_id())
        _job(connection, "judge_evaluation", new_id(), "running")
        _job(connection, "judge_evaluation", new_id())

        assert _count(connection, "jobs") == 6


def test_평가_작업의_대기_유일_색인은_대기_중만_묶는다(migrated_url: str) -> None:
    with _connect(migrated_url) as connection:
        row = connection.execute(
            "SELECT indexdef FROM pg_indexes WHERE indexname = %s", [QUEUED_INDEX]
        ).fetchone()

    assert row is not None, f"{QUEUED_INDEX} 색인이 없다"
    definition: str = row[0]
    assert "UNIQUE" in definition
    assert "run_id" in definition
    assert "NULLS NOT DISTINCT" in definition
    assert "queued" in definition and "running" not in definition


def test_평가_작업이_남아_있으면_0012를_내리다_멈추고_버전은_그대로다(
    empty_database_url: str,
) -> None:
    _alembic(empty_database_url, "upgrade", "head")
    with _connect(empty_database_url) as connection:
        _job(connection, "run_evaluation", new_id())

    with pytest.raises(IntegrityError, match="ck_jobs_"):
        _alembic(empty_database_url, "downgrade", "0011")

    with _connect(empty_database_url) as connection:
        version = connection.execute("SELECT version_num FROM alembic_version").fetchall()
        sets = _count(connection, "eval_sets")
    assert version == [("0012",)]
    assert sets == 0


def test_0011로_내려갔다가_다시_오른다(empty_database_url: str) -> None:
    _alembic(empty_database_url, "upgrade", "head")

    _alembic(empty_database_url, "downgrade", "0011")
    with _connect(empty_database_url) as connection:
        tables = [_columns(connection, table) for table in EXPECTED_COLUMNS]
        knowledge_base_columns = _columns(connection, "knowledge_bases")
        with pytest.raises(errors.CheckViolation) as old_kind:
            _job(connection, "run_evaluation", new_id())

    _alembic(empty_database_url, "upgrade", "head")
    with _connect(empty_database_url) as connection:
        _job(connection, "run_evaluation", new_id())
        columns = _columns(connection, "eval_sets")

    assert tables == [set() for _ in EXPECTED_COLUMNS]
    assert "llm_export_allowed" not in knowledge_base_columns
    assert _constraint_name(old_kind) == "ck_jobs_kind"
    assert columns == EXPECTED_COLUMNS["eval_sets"]
