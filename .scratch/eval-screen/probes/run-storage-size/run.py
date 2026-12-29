"""평가 실행 하나가 데이터베이스에서 차지하는 크기(eval-screen 티켓 11, 명세 "재지 않은 것과 어림").

실행(저장소 루트에서, 테스트 PostgreSQL을 띄우고 `RAG_TEST_DATABASE_URL`을 준 뒤):
    uv run python -X utf8 .scratch/eval-screen/probes/run-storage-size/run.py
출력은 `out.txt`다.

표본 세트(`evals/public-docs`)의 문서를 모두 색인하고, 그 질의(문장형과 키워드형)와 글귀 기대
근거로 평가 세트를 만든 뒤, 작업자 길로 평가를 리랭크 뒤까지 두 번 돌린다. 실행마다 앞뒤의 표
크기(`pg_total_relation_size`, 색인과 TOAST를 더한 값)의 차이를 낸다. 첫 실행은 새로 만든
데이터베이스에서 잰다. 둘째 실행은 리랭크 점수 기록의 쓰인 때를 고쳐, 그 표가 늘어난 크기에 옛
줄의 자리가 든 것으로 보인다(어림).

임베딩 서버는 글자를 해시로 바꾸는 스텁이고 리랭커는 낱말이 겹치는 수로 점수를 주는 가짜다. 스텁의
토크나이저는 낱말 하나를 토큰 하나로 세어 조각이 실제보다 적고 길어지므로, 낱말을 두 글자씩 끊어
세게 바꾼다. 그래도 조각 수(출력에 적는다)는 실제 모델로 색인한 기준 보고서
(`evals/public-docs/baseline-fast.json`, 2,193개)보다 적어 조각의 글이 실제보다 길다. 어느 조각이
위쪽에 오는지는 실제 모델과 다르다. 그래서 질의마다 남는 조각 줄의 수(출력에 적는다)가 실제와 다를
수 있다.
"""

import asyncio
import json
import os
import re
import sys
import tempfile
import time
from importlib.metadata import version
from pathlib import Path
from uuid import UUID, uuid4

import psycopg
from psycopg import sql

_REPO_ROOT = Path(__file__).resolve().parents[4]
for _path in (_REPO_ROOT, _REPO_ROOT / "tests"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from tests.harness import replace_database  # noqa: E402
from tests.records import NOW  # noqa: E402
from tests.support import tei_stub  # noqa: E402
from tests.support.evaluation_run_world import (  # noqa: E402
    FakeReranker,
    Rerank,
    Reranking,
    classified_as,
    read_run,
    start,
    worker_deps,
)
from tests.support.pipeline import Pipeline, build_pipeline  # noqa: E402

from rag_engine.adapters.postgres.engine import create_engine  # noqa: E402
from rag_engine.adapters.postgres.migrate import upgrade_to_head  # noqa: E402
from rag_engine.app.evaluation_queries import QueryDraft, create_evaluation_query  # noqa: E402
from rag_engine.app.evaluation_sets import create_evaluation_set  # noqa: E402
from rag_engine.app.index_document import index_document  # noqa: E402
from rag_engine.domain.entities import EVALUATION_JOB_KINDS  # noqa: E402
from rag_engine.domain.errors import RequestError  # noqa: E402
from rag_engine.domain.evaluation_queries import (  # noqa: E402
    EvidenceKind,
    ExpectedEvidence,
    QueryStyle,
)
from rag_engine.worker.processing import process_job  # noqa: E402

SAMPLE = _REPO_ROOT / "evals" / "public-docs"
TABLES = ("eval_runs", "eval_run_queries", "eval_run_hits", "eval_rerank_scores")


def _lines(name: str) -> list[dict[str, object]]:
    text = (SAMPLE / name).read_text("utf-8")
    return [json.loads(line) for line in text.splitlines() if line.strip()]


async def _index_documents(pipeline: Pipeline) -> int:
    listed = json.loads((SAMPLE / "documents.json").read_text("utf-8"))
    for item in listed:
        key = item["key"]
        await pipeline.ingest((SAMPLE / "documents" / key).read_bytes(), key)
        job = await pipeline.claim(excluding=EVALUATION_JOB_KINDS)
        await index_document(pipeline.deps(), job)
    return len(listed)


async def _make_set(pipeline: Pipeline) -> tuple[UUID, int, int]:
    """저장한 질의의 수와, 기대 근거가 문서와 맞지 않아 저장하지 못한 질의의 수를 함께 낸다."""
    evidence = {item["id"]: item["evidence"] for item in _lines("evidence.jsonl")}
    created = await create_evaluation_set(pipeline.unit_of_work, "표본", "", NOW)
    saved = refused = 0
    for name, style in (
        ("queries-human.jsonl", QueryStyle.SENTENCE),
        ("queries-keyword.jsonl", QueryStyle.KEYWORD),
    ):
        for line in _lines(name):
            expected = [
                ExpectedEvidence(
                    "default", item["document"], EvidenceKind.PASSAGE, passage=item["passage"]
                )
                for item in evidence[line["evidence_id"]]
            ]
            draft = QueryDraft(line["query"], style, (), expected)
            try:
                await create_evaluation_query(
                    pipeline.unit_of_work,
                    classified_as(style),
                    created.id,
                    draft,
                    max_queries=1000,
                    now=NOW,
                )
                saved += 1
            except RequestError:
                refused += 1
    return created.id, saved, refused


async def _sizes(pipeline: Pipeline) -> dict[str, int]:
    async with pipeline.engine.connect() as connection:
        sizes = {}
        for table in TABLES:
            result = await connection.exec_driver_sql(f"SELECT pg_total_relation_size('{table}')")
            sizes[table] = result.scalar_one()
        return sizes


async def _scalar(pipeline: Pipeline, query: str) -> object:
    async with pipeline.engine.connect() as connection:
        return (await connection.exec_driver_sql(query)).scalar_one()


async def _run(pipeline: Pipeline, set_id: UUID, label: str) -> None:
    before = await _sizes(pipeline)
    run_id = await start(pipeline, set_id, rerank=Rerank.ON)
    started = time.perf_counter()
    reranking = Reranking(FakeReranker())
    await process_job(worker_deps(pipeline, reranking), await pipeline.claim(), lease_seconds=600.0)
    elapsed = time.perf_counter() - started
    run = await read_run(pipeline, run_id)
    after = await _sizes(pipeline)
    grown = {table: after[table] - before[table] for table in TABLES}
    total = sum(grown.values())
    print(f"\n{label}: {run.status.value}, 질의 {run.measured_count}건, {elapsed:.0f}초")
    for table in TABLES:
        print(f"  {table}: {grown[table]:,}바이트")
    print(f"  합계: {total:,}바이트({total / 1024 / 1024:.1f}MiB)")
    print(f"  질의 1,000건으로 늘려 셈: {total / run.measured_count * 1000 / 1024 / 1024:.1f}MiB")


async def _measure(url: str, data_dir: Path) -> None:
    engine = create_engine(url)
    try:
        pipeline = await build_pipeline(engine, data_dir)
        try:
            documents = await _index_documents(pipeline)
            chunks = await _scalar(pipeline, "SELECT count(*) FROM chunks")
            chunk_bytes = await _scalar(pipeline, "SELECT avg(octet_length(text)) FROM chunks")
            print(f"문서 {documents}건, 조각 {chunks}개, 글 평균 {float(chunk_bytes):,.0f}바이트")
            set_id, saved, refused = await _make_set(pipeline)
            print(f"저장한 질의 {saved}건, 글귀가 문서에 없어 뺀 질의 {refused}건")
            await _run(pipeline, set_id, "첫 실행(리랭크 점수의 기록이 없다)")
            rows = await _scalar(pipeline, "SELECT count(*) FROM eval_run_hits")
            per_query = await _scalar(
                pipeline,
                "SELECT avg(n) FROM (SELECT count(*) AS n FROM eval_run_hits"
                " GROUP BY run_query_id) AS counted",
            )
            length = await _scalar(pipeline, "SELECT avg(octet_length(content)) FROM eval_run_hits")
            print(
                f"  조각 줄 {rows}개, 질의마다 평균 {float(per_query):.1f}개,"
                f" 글 평균 {float(length):,.0f}바이트"
            )
            await _run(pipeline, set_id, "둘째 실행(리랭크 점수의 기록이 있다)")
        finally:
            await pipeline.pool.aclose()
    finally:
        await engine.dispose()


def main() -> None:
    tei_stub._WORD = re.compile(r"\w{1,2}|[^\w\s]")
    admin_url = os.environ["RAG_TEST_DATABASE_URL"]

    with psycopg.connect(admin_url) as connection:
        server = connection.info.server_version
    print(
        f"파이썬 {sys.version.split()[0]}, SQLAlchemy {version('sqlalchemy')},"
        f" psycopg {version('psycopg')}, PostgreSQL {server}"
    )
    name = f"rag_probe_{uuid4().hex}"
    with psycopg.connect(admin_url, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    try:
        url = replace_database(admin_url, name)
        upgrade_to_head(url)
        with tempfile.TemporaryDirectory() as folder:
            asyncio.run(_measure(url, Path(folder)), loop_factory=asyncio.SelectorEventLoop)
    finally:
        with psycopg.connect(admin_url, autocommit=True) as admin:
            admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))


if __name__ == "__main__":
    main()
