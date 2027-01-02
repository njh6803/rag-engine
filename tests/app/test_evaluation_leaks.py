"""평가가 질의, 기대 근거의 글귀, 조각의 글을 작업자 로그와 진단 묶음에 남기지 않는다(eval-screen
티켓 11, 원칙 V).

세 글에 서로 다른 표식을 넣고 평가를 끝까지 한 번, 리랭커가 받은 글을 실은 오류를 올리는 평가를 한
번 돌린 뒤, 작업자가 남긴 로그 전부와 그 데이터베이스로 만든 진단 묶음에서 표식을 찾는다. 관리 API를
부를 때의 서버 로그는 `tests/server/test_admin_evaluation_runs.py`가 본다.
"""

import asyncio
import logging
from collections.abc import Sequence
from pathlib import Path
from uuid import UUID

import pytest
from tests.records import NOW
from tests.support.evaluation_run_world import (
    STARTER,
    Query,
    Rerank,
    Reranking,
    index_file,
    make_set,
    passage,
    process,
    read_run,
    run_queued,
    start,
    worker_deps,
)
from tests.support.judgment_world import (
    ScriptedJudge,
    allow_export,
    judge_queued,
    request_judgment,
)
from tests.support.pipeline import Pipeline

from rag_engine.adapters.log_format import JsonLinesFormatter
from rag_engine.app.evaluation_candidates import (
    add_candidate_evidence,
    list_evaluation_candidates,
)
from rag_engine.domain.errors import InvalidInput
from rag_engine.domain.evaluation_queries import EvidenceKind
from rag_engine.domain.evaluation_runs import RunQueryFilter, RunStatus
from rag_engine.main import main

# 평가는 검색 사본(Qdrant)에서 후보를 받는다(qdrant-search 18).
pytestmark = pytest.mark.usefixtures("copy_world")

QUERY_MARK = "표식질의가"
PASSAGE_MARK = "표식글귀나"
CHUNK_MARK = "표식조각다"
MARKS = (QUERY_MARK, PASSAGE_MARK, CHUNK_MARK)
KEY = "안내.docx"


class _EchoingReranker:
    """받은 질의와 조각의 글을 그대로 실은 오류를 올린다. 밖의 라이브러리의 오류가 보낸 글을
    메시지에 되돌려 싣는 경우를 흉내 낸다."""

    def __init__(self) -> None:
        self.echoed = ""

    async def rerank(self, query: str, texts: Sequence[str]) -> list[float]:
        self.echoed = f"{query} {' '.join(texts)}"
        raise RuntimeError(self.echoed)


def _logged(caplog: pytest.LogCaptureFixture) -> str:
    formatter = JsonLinesFormatter()
    return "\n".join(formatter.format(record) for record in caplog.records)


async def test_평가의_질의와_글귀와_조각의_글은_로그와_진단_묶음에_없다(
    pipeline: Pipeline,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    caplog.set_level(logging.INFO)
    await index_file(pipeline, KEY, f"{PASSAGE_MARK} 내용과 {CHUNK_MARK} 내용이다.", "안내")
    set_id = await make_set(pipeline, Query(f"{QUERY_MARK} 내용", (passage(PASSAGE_MARK, KEY),)))
    finished = await start(pipeline, set_id, rerank=Rerank.ON)
    await run_queued(pipeline)
    assert (await read_run(pipeline, finished)).status is RunStatus.COMPLETED

    # 첫 실행의 점수 기록이 있는 쌍은 리랭커에 가지 않으므로, 질의 글이 다른 세트로 실패시킨다.
    other = await make_set(
        pipeline, Query(f"{QUERY_MARK} 다른 물음", (passage(PASSAGE_MARK, KEY),))
    )
    await start(pipeline, other, rerank=Rerank.ON)
    echoing = _EchoingReranker()
    await process(worker_deps(pipeline, Reranking(echoing)), await pipeline.claim())
    assert all(mark in echoing.echoed for mark in MARKS)

    bundles = tmp_path / "diag"
    bundles.mkdir()
    _diag_environment(pipeline, monkeypatch, tmp_path, bundles)
    await asyncio.to_thread(main, ["diag", "create"])

    logged = _logged(caplog)
    [bundle] = bundles.glob("rag-engine-diag-*.json")
    # 로그와 묶음이 비어 있으면 표식이 없다는 것이 아무것도 가리지 못한다.
    assert "builtins.RuntimeError" in logged
    assert "run_evaluation" in bundle.read_text("utf-8")
    for mark in MARKS:
        assert mark not in logged
        assert mark not in bundle.read_text("utf-8")


async def test_판정을_끝낸_뒤와_실패한_뒤에도_로그와_진단_묶음에_글이_없다(
    pipeline: Pipeline,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    caplog.set_level(logging.INFO)
    await index_file(pipeline, KEY, f"{PASSAGE_MARK} 내용과 {CHUNK_MARK} 내용이다.", "안내")
    await allow_export(pipeline)
    set_id = await make_set(pipeline, Query(f"{QUERY_MARK} 내용", (passage(PASSAGE_MARK, KEY),)))
    run_id = await start(pipeline, set_id)
    await run_queued(pipeline)
    await request_judgment(pipeline, run_id)
    finished = ScriptedJudge()
    await judge_queued(pipeline, finished)
    assert finished.calls

    def echoing(number: int, query: str, text: str) -> Exception:
        del number
        return RuntimeError(f"{query} {text}")

    other = await make_set(
        pipeline, Query(f"{QUERY_MARK} 다른 물음", (passage(PASSAGE_MARK, KEY),))
    )
    second = await start(pipeline, other)
    await run_queued(pipeline)
    await request_judgment(pipeline, second)
    failing = ScriptedJudge(fail=echoing)
    await judge_queued(pipeline, failing)
    assert all(mark in " ".join(failing.calls[0]) for mark in MARKS)
    await _refused_addition(pipeline, set_id)

    bundles = tmp_path / "diag"
    bundles.mkdir()
    _diag_environment(pipeline, monkeypatch, tmp_path, bundles)
    await asyncio.to_thread(main, ["diag", "create"])

    logged = _logged(caplog)
    [bundle] = bundles.glob("rag-engine-diag-*.json")
    assert "builtins.RuntimeError" in logged
    assert "judge_evaluation" in bundle.read_text("utf-8")
    for mark in MARKS:
        assert mark not in logged
        assert mark not in bundle.read_text("utf-8")


async def _refused_addition(pipeline: Pipeline, set_id: UUID) -> None:
    """기대 근거에 없는 문서를 더 색인하고 평가와 판정을 돌린 뒤, 그 후보를 조각에 없는 글귀로
    추가하려다 거절당한다."""
    await index_file(pipeline, "다른.docx", f"{CHUNK_MARK} 다른 안내다.", "다른")
    run_id = await start(pipeline, set_id)
    await run_queued(pipeline)
    await request_judgment(pipeline, run_id)
    await judge_queued(pipeline, ScriptedJudge(relevant=(CHUNK_MARK,)))
    [candidate] = await list_evaluation_candidates(
        pipeline.unit_of_work, run_id, RunQueryFilter(), 10, None
    )
    with pytest.raises(InvalidInput):
        await add_candidate_evidence(
            pipeline.unit_of_work,
            run_id,
            candidate.candidate.hit_id,
            kind=EvidenceKind.PASSAGE,
            passage=f"{PASSAGE_MARK} 없는 글",
            added_by=STARTER,
            now=NOW,
        )


def _diag_environment(
    pipeline: Pipeline, monkeypatch: pytest.MonkeyPatch, work: Path, bundles: Path
) -> None:
    """진단 묶음을 만드는 관리 명령의 환경. 데이터베이스만 이 시험의 것이고 다른 서버는 닿지 않는
    주소다."""
    url = pipeline.engine.url.set(drivername="postgresql").render_as_string(hide_password=False)
    monkeypatch.chdir(work)
    for name, value in {
        "RAG_DATABASE_URL": url,
        "RAG_DATA_DIR": str(work),
        "RAG_BACKUP_DIR": str(work),
        "RAG_ALLOWED_HOSTS": "localhost",
        "RAG_QDRANT_URL": "http://127.0.0.1:1",
        "RAG_QDRANT_API_KEY": "test-qdrant-key",
        "RAG_DEFAULT_EMBEDDING_URL": "http://127.0.0.1:1",
        "RAG_DIAG_DIR": str(bundles),
    }.items():
        monkeypatch.setenv(name, value)
