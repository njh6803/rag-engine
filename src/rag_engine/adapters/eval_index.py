"""`index <묶음 폴더>`의 조립(티켓 search-eval 03, 명세 "자리와 층"의 `index` 항목).

제품과 같은 길로 묶음의 문서를 평가 전용 데이터베이스에 색인한다. 스키마와 기본 지식베이스는 제품의
`migrate`와 같은 코드(`migrate_database`)로 만들고, 문서는 수집 유스케이스(`ingest_document`)로
넣고, 작업은 호출하는 쪽이 건넨 처리 함수(작업자의 한 번 돌기 입구)로 끝까지 처리한다. 작업자는 이
층의 위에 있어 이 모듈이 직접 부르지 못하므로 `tools/search_eval.py`가 건넨다.

순서는 이렇다. 아래를 하나라도 어기면 아무것도 쓰지 않고 1을 낸다. 스키마를 올리기 전에 모두 본다.

1. 평가 전용 환경(`read_eval_environment`. 접속하지 않고 이름의 규칙까지 본다).
2. 묶음을 읽고(`read_eval_set`) 문서 파일을 판정한다(`check_bundle_files`. 경로, 문서 목록의 모든
   파일이 있고 해시가 맞는지, 목록에 없는 파일이 없는지). 수집에는 해시를 대 본 그 바이트를 넘긴다.
   판정과 수집 사이에 파일이 바뀌어도 넘기는 바이트는 해시가 맞는다.
3. 추론 기록을 읽을 수 있는지(`RecordsRun`. `records/`가 묶음 밖을 가리키지 않고 `records.json`의
   형식이 맞는지).
4. 데이터베이스가 이 묶음의 것인지(`check_database`). `--records write`는 문서가 하나도 없는
   데이터베이스에서만 돈다. 문서가 든 데이터베이스에서는 아무것도 쓰지 않고 1을 낸다. 문서가 이미
   색인되어 있으면 조각의 임베딩이 돌지 않아 기록에 담을 값이 모자라기 때문이다.
5. 평가 전용 Qdrant가 답하는지(`list_reachable_collections`). 문서를 넣은 뒤에야 알면 `--records
   write`를 다시 칠 수 없다.

추론 기록(`--records`)은 조각의 임베딩만 다룬다(주인 파일은 `chunk-embeddings`). 작업자의 조립이
받는 걸이로 임베더를 내는 함수를 기록기로 감싼다. 기록의 값을 읽는 `read`는 기록 파일을 고치지 않고,
기록에 없는 임베딩이 상한을 넘으면 그 작업이 실패해 1로 끝나며 어느 명령을 `--records write`로
다시 돌려 어느 파일을 커밋하는지 알린다. `write`는 종료 코드 0일 때만 기록 파일을 쓴다.

색인에 실패한 문서가 하나라도 있으면 1이다. 실패한 문서가 있어도 나머지는 색인한다.

작업이 끝나면 검색 사본을 버리고 조각 표에서 새로 채운다(`app/eval_copy.py`). 채우는 코드는
작업자의 반영 반복과 같다. 다 채우지 못하면 까닭을 적고 1이다.
"""

import asyncio
import hashlib
import sys
import time
from collections.abc import Awaitable, Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Final
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine

from rag_engine.adapters.blob_store import LocalBlobStore
from rag_engine.adapters.bundle_paths import BundlePathError, BundlePaths
from rag_engine.adapters.eval_bundle_files import DOCUMENTS_FOLDER, check_bundle_files
from rag_engine.adapters.eval_database import check_database, has_documents
from rag_engine.adapters.eval_environment import (
    EvalEnvironment,
    EvalEnvironmentError,
    eval_search_copy,
    eval_settings,
    read_eval_environment,
)
from rag_engine.adapters.eval_set_reader import EvalSetFormatError, read_eval_set
from rag_engine.adapters.inference_record_files import (
    RecordKind,
    RecordsFormatError,
    failure_reason,
)
from rag_engine.adapters.inference_records import RecordMode, RecordsOptions, RecordsRun
from rag_engine.adapters.log_format import request_id_var
from rag_engine.adapters.postgres.bootstrap import migrate_database
from rag_engine.adapters.postgres.copy_locks import PostgresCopyLocks
from rag_engine.adapters.postgres.engine import create_engine, run_in_selector_loop
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.adapters.settings import Settings
from rag_engine.app.await_documents import WaitUntil, wait_for_documents
from rag_engine.app.copy_report import CopyDeps
from rag_engine.app.eval_copy import (
    check_copy_ready,
    list_reachable_collections,
    refill_copies,
)
from rag_engine.app.eval_run import EvalRunError
from rag_engine.app.ingest import IngestRequest, ingest_document
from rag_engine.domain.entities import JsonValue
from rag_engine.domain.errors import ConfigurationError, RequestError
from rag_engine.domain.eval_set import EvalDocument, EvalProblem, EvalSet
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import EmbedderWrapper

EXIT_OK: Final = 0
EXIT_FAILED: Final = 1
POLL_SECONDS: Final = 1.0
_BYTES_PER_MB: Final = 1024 * 1024
_NO_METADATA: Final[dict[str, JsonValue]] = {}

# 작업자의 한 번 돌기 입구: 설정에 적힌 데이터베이스에서 꺼낼 수 있는 작업을 모두 처리하고 처리한
# 수를 낸다(`rag_engine.worker.assembly.run_once_with_settings`). 둘째 인자는 임베더를 내는 함수를
# 감싸는 걸이이고 `None`이면 감싸지 않는다.
type ProcessJobs = Callable[[Settings, EmbedderWrapper | None], Awaitable[int]]


def index_bundle(
    folder: Path,
    environ: Mapping[str, str],
    process_jobs: ProcessJobs,
    *,
    records: RecordsOptions,
    config_file: Path | None = None,
) -> int:
    """종료 코드를 낸다. `config_file`(`--config`)을 주면 묶음의 `config.json` 대신 그 구성으로
    색인한다. 이벤트 루프를 스스로 열므로 실행 중인 루프 안에서는 부를 수 없다."""
    if not folder.is_dir():
        print(f"묶음 폴더가 없다: {folder}", file=sys.stderr)
        return EXIT_FAILED
    try:
        environment = read_eval_environment(environ)
        paths = BundlePaths(folder)
        eval_set = read_eval_set(paths, config_file=config_file)
    except EvalEnvironmentError as error:
        print(error, file=sys.stderr)
        return EXIT_FAILED
    except EvalSetFormatError as error:
        return _report(error.problems)
    problems = check_bundle_files(paths, eval_set)
    if problems:
        return _report(problems)
    documents, problems = _read_verified(paths, eval_set.documents)
    if problems:
        return _report(problems)
    try:
        records_run = RecordsRun(
            paths, eval_set.config, records, owned=(RecordKind.CHUNK_EMBEDDINGS,)
        )
    except (BundlePathError, RecordsFormatError, OSError) as error:
        print(
            f"추론 기록을 읽지 못했다: {failure_reason(error)}. 아무것도 쓰지 않았다",
            file=sys.stderr,
        )
        return EXIT_FAILED
    try:
        code = _index_into_database(environment, eval_set, documents, process_jobs, records_run)
    except EvalRunError as error:
        print(f"검색 사본을 채우지 못했다: {error}", file=sys.stderr)
        code = EXIT_FAILED
    except (EvalEnvironmentError, ConfigurationError) as error:
        print(f"설정 오류: {error}", file=sys.stderr)
        return EXIT_FAILED
    except (OSError, SQLAlchemyError) as error:
        # 접속 실패의 메시지와 스택은 호스트와 사용자 이름을 싣는다(원칙 V). 오류의 종류만 알린다.
        print(f"데이터베이스를 쓰지 못했다({type(error).__name__})", file=sys.stderr)
        return EXIT_FAILED
    return _finish(records_run, code)


def _index_into_database(
    environment: EvalEnvironment,
    eval_set: EvalSet,
    documents: list[tuple[EvalDocument, bytes]],
    process_jobs: ProcessJobs,
    records_run: RecordsRun,
) -> int:
    """스키마를 올리기 전의 판정(데이터베이스가 이 묶음의 것인지, `--records write`가 빈
    데이터베이스인지)을 지나면 스키마를 올리고 문서를 색인한다. 종료 코드를 낸다."""
    settings = eval_settings(environment, eval_set.config)
    problems = run_in_selector_loop(check_database(environment.database_url, eval_set))
    if problems:
        return _report(problems)
    if records_run.mode is RecordMode.WRITE and run_in_selector_loop(
        has_documents(environment.database_url)
    ):
        print(
            "--records write는 문서가 없는 데이터베이스에서만 돈다. 문서가 이미 색인되어 있으면"
            " 조각의 임베딩이 돌지 않아 기록에 담을 값이 모자라다. 데이터베이스를 새로 만든 뒤"
            " 다시 친다(docker compose -f compose.eval.yml down -v). 아무것도 쓰지 않았다",
            file=sys.stderr,
        )
        return EXIT_FAILED
    run_in_selector_loop(_reach_search_copy(environment))
    migrate_database(settings)
    return run_in_selector_loop(
        _ingest_and_process(environment, settings, documents, process_jobs, records_run)
    )


async def _reach_search_copy(environment: EvalEnvironment) -> None:
    search_copy = eval_search_copy(environment)
    try:
        await list_reachable_collections(search_copy)
    finally:
        await search_copy.aclose()


def _finish(records_run: RecordsRun, code: int) -> int:
    """계산을 멈춘 기록의 안내를 내고, 종료 코드 0일 때만 기록 파일을 쓴다."""
    for notice in records_run.notices():
        print(notice, file=sys.stderr)
    if code != EXIT_OK:
        return code
    try:
        records_run.commit()
    except (BundlePathError, OSError) as error:
        print(f"추론 기록을 쓰지 못했다: {failure_reason(error)}", file=sys.stderr)
        return EXIT_FAILED
    return EXIT_OK


def _report(problems: tuple[EvalProblem, ...]) -> int:
    for problem in problems:
        print(problem, file=sys.stderr)
    print(f"묶음의 오류 {len(problems)}건. 아무것도 쓰지 않았다", file=sys.stderr)
    return EXIT_FAILED


def _read_verified(
    paths: BundlePaths, listed: tuple[EvalDocument, ...]
) -> tuple[list[tuple[EvalDocument, bytes]], tuple[EvalProblem, ...]]:
    """문서 파일의 바이트를 읽어 해시를 대 본다. 수집에는 이 바이트를 넘긴다."""
    verified: list[tuple[EvalDocument, bytes]] = []
    problems: list[EvalProblem] = []
    for document in listed:
        try:
            data = paths.resolve(document.key, under=DOCUMENTS_FOLDER).read_bytes()
        except (BundlePathError, OSError):
            problems.append(EvalProblem(document.key, "문서 파일을 읽지 못했다"))
            continue
        if hashlib.sha256(data).hexdigest() != document.sha256:
            problems.append(
                EvalProblem(document.key, "읽는 사이에 문서 파일이 바뀌었다(해시가 다르다)")
            )
            continue
        verified.append((document, data))
    return verified, tuple(problems)


async def _ingest_and_process(
    environment: EvalEnvironment,
    settings: Settings,
    documents: list[tuple[EvalDocument, bytes]],
    process_jobs: ProcessJobs,
    records_run: RecordsRun,
) -> int:
    recorder = records_run.embedding(RecordKind.CHUNK_EMBEDDINGS)
    wrap = None if recorder is None else recorder.wrap_factory
    request_id = new_id()
    reset = request_id_var.set(request_id)
    engine = create_engine(settings.database_url)
    try:
        unit_of_work = PostgresUnitOfWork(engine)
        blob_store = LocalBlobStore(settings.data_dir)
        labels: dict[UUID, str] = {}
        rejected = 0
        for document, data in documents:
            try:
                result = await ingest_document(
                    unit_of_work,
                    blob_store,
                    IngestRequest(
                        filename=PurePosixPath(document.key).name,
                        data=data,
                        key=document.key,
                        group=None,
                        metadata=_NO_METADATA,
                        updated_at=document.updated_at,
                    ),
                    request_id=request_id,
                    now=datetime.now(UTC),
                    max_upload_bytes=settings.max_upload_mb * _BYTES_PER_MB,
                )
            except RequestError as error:
                print(f"거부\t{document.key}\t{error.code.value}", file=sys.stderr)
                rejected += 1
                continue
            print(f"{result.action.value}\t{document.key}")
            labels[result.document_id] = document.key

        async def work_then_sleep(seconds: float) -> None:
            await process_jobs(settings, wrap)
            await asyncio.sleep(seconds)

        await process_jobs(settings, wrap)
        waited = await wait_for_documents(
            unit_of_work,
            list(labels),
            poll_seconds=POLL_SECONDS,
            timeout_seconds=0.0,
            sleep=work_then_sleep,
            monotonic=time.monotonic,
            # 평가의 `index`는 색인 작업만 기다린다(qdrant-search 티켓 17).
            until=WaitUntil.INDEXED,
        )
        for failed in waited.failed:
            print(f"실패\t{labels[failed.document_id]}\t{failed.error_code.value}", file=sys.stderr)
        await _refill_search_copy(environment, engine)
    finally:
        await engine.dispose()
        request_id_var.reset(reset)
    return EXIT_FAILED if rejected or waited.failed else EXIT_OK


async def _refill_search_copy(environment: EvalEnvironment, engine: AsyncEngine) -> None:
    """색인한 조각으로 검색 사본을 새로 채운다. 다 채우지 못하면 `EvalRunError`다. 색인에 실패한
    문서가 있어도 채운다."""
    unit_of_work = PostgresUnitOfWork(engine)
    search_copy = eval_search_copy(environment)
    deps = CopyDeps(unit_of_work, search_copy, PostgresCopyLocks(engine), lambda: datetime.now(UTC))
    try:
        report = await refill_copies(deps)
        await check_copy_ready(unit_of_work, search_copy)
    finally:
        await search_copy.aclose()
    documents = sum(started.documents for started in report.started)
    print(f"검색 사본을 새로 채웠다(문서 {documents}건)")
