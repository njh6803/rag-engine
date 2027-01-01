"""release-0-1 명세의 프로브. 문서가 많은 지식베이스에서 재색인 시작(`start_reindex`)이 관리자
페이지의 30초 한도 안에 끝나는지를 지금 코드로 잰다. Qdrant가 도는 때, 답이 없는 때, 꺼진 때를 모두
본다.

    uv run python .scratch/release-0-1/probes/reindex-start/run.py [--scales 10000,50000]
    [--repeats 3] [--port 55600] [--image <서버 이미지>] [--out <출력 파일>]

하는 일(출력의 머리글 차례)
0. 환경(Docker, 이미지, 저장소 커밋, 스키마의 버전)을 찍는다.
1. 씨 뿌리기. 규모(지식베이스 하나의 문서 수)마다 데이터베이스를 하나 만들어 스키마를 올리고,
   지식베이스 하나와 그 현재 버전, 사본의 줄이 남은 물러난 버전 하나, 문서와 현재 버전의 색인 상태를
   넣는다.
2. 재기. 회차마다 씨 데이터베이스를 본뜬 새 데이터베이스에서 제품의 `start_reindex`를 한 번 부른다.
   부르는 자리는 둘이다. `host`는 이 PC의 Windows에서 127.0.0.1의 포트로 붙고, `container`는 같은
   Docker 네트워크의 리눅스 컨테이너에서 붙는다(단독 설치에서 서버가 데이터베이스에 붙는 길과 같다).
   `container`는 로컬의 서버 이미지에 이 워크트리의 `src`를 얹어 돌리므로 재는 코드는 둘이 같다.

조각은 넣지 않는다. 재색인 시작에서 조각 수에 따라 느는 일은 조각 표를 훑어 벡터 색인을 만드는 것
하나이고, 그 일은 qdrant-search 티켓 19가 0.1.0 전에 없앤다. 그래서 이 값에는 그 몫이 없다.

결과는 미리 적은 기대와 견주지 않고 그대로 찍는다. 시간은 부르는 쪽이 잰 벽시계 시간이다.

필요한 것: Docker Engine과 로컬에 있는 이미지 셋(`compose.test.yml`의 PostgreSQL과 Qdrant,
`--image`의 서버 이미지). 받지 않는다(`--pull never`). 127.0.0.1의 포트 둘(`--port`와 그다음 번호)을
연다.
만드는 것: 이름이 `rag-reindex-probe-<무작위>`로 시작하는 컨테이너와 네트워크. 끝나면 그것만 지운다.
"""

import argparse
import secrets
import subprocess
import sys
import time
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import IO, Final
from uuid import UUID

import psycopg
from psycopg import sql

from rag_engine.adapters.index_elements import compute_index_elements
from rag_engine.adapters.postgres.engine import create_engine, run_in_selector_loop
from rag_engine.adapters.postgres.index_maintenance import PostgresIndexMaintenance
from rag_engine.adapters.postgres.migrate import head_revision, upgrade_to_head
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.adapters.qdrant import QdrantSearchCopy
from rag_engine.app.reindex import start_reindex
from rag_engine.domain.entities import (
    ChunkingConfig,
    Group,
    IndexVersion,
    IndexVersionStatus,
    KnowledgeBase,
)
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import Transaction

HERE: Final = Path(__file__).resolve().parent
POSTGRES: Final = "pgvector/pgvector:0.8.7-pg18-trixie"
QDRANT: Final = (
    "qdrant/qdrant:v1.20.0-unprivileged"
    "@sha256:8c215051dc7bc15221b5f89c100a84a4b04d0dd8497fb73e6fa86fc948d1a41d"
)
CHUNKING: Final = ChunkingConfig(strategy="structure_first", max_tokens=512, overlap_tokens=64)
DIMENSIONS: Final = 1024
STATES: Final = {"running": "돈다", "paused": "답이 없다(docker pause)", "stopped": "꺼졌다"}


class Log:
    def __init__(self, handle: IO[str]) -> None:
        self._handle = handle

    def line(self, text: str = "") -> None:
        print(text, flush=True)
        self._handle.write(text + "\n")
        self._handle.flush()


class TimedUnitOfWork:
    """작업 단위마다 걸린 시간을 적는다. 재색인 시작의 둘째 작업 단위가 지식베이스 행을 잠근다."""

    def __init__(self, inner: PostgresUnitOfWork) -> None:
        self._inner = inner
        self.spans: list[float] = []

    @asynccontextmanager
    async def begin(self) -> AsyncGenerator[Transaction]:
        started = time.perf_counter()
        async with self._inner.begin() as transaction:
            yield transaction
        self.spans.append(time.perf_counter() - started)


def docker(*arguments: str, check: bool = True) -> str:
    done = subprocess.run(
        ["docker", *arguments], capture_output=True, text=True, encoding="utf-8", check=False
    )
    if check and done.returncode != 0:
        raise RuntimeError(f"docker {' '.join(arguments)}: {done.stderr.strip()}")
    return done.stdout.strip()


# ---------- 재는 쪽(host와 container가 같은 코드를 돈다) ----------


async def measure_once(url: str, qdrant_url: str, api_key: str, *, running: bool) -> str:
    engine = create_engine(url)
    search_copy = QdrantSearchCopy(qdrant_url, api_key, "reindex-probe")
    try:
        async with engine.connect() as connection:
            found = await connection.exec_driver_sql(
                "SELECT v.knowledge_base_id, c.copy_id FROM search_copies c"
                " JOIN index_versions v ON v.id = c.index_version_id"
            )
            row = found.mappings().one()
        knowledge_base_id = UUID(str(row["knowledge_base_id"]))
        copy_id = UUID(str(row["copy_id"]))
        if running:
            await search_copy.create_collection(copy_id, DIMENSIONS)
        unit_of_work = TimedUnitOfWork(PostgresUnitOfWork(engine))
        started = time.perf_counter()
        result = await start_reindex(
            unit_of_work,
            PostgresIndexMaintenance(engine),
            search_copy,
            compute_index_elements,
            knowledge_base_id,
            request_id=new_id(),
            now=datetime.now(UTC),
        )
        total = time.perf_counter() - started
        return (
            f"전체 {total:.3f}초, 잠금을 쥔 작업 단위 {unit_of_work.spans[-1]:.3f}초,"
            f" 넣은 작업 {result.jobs_enqueued}건"
        )
    finally:
        await search_copy.aclose()
        await engine.dispose()


# ---------- 씨 뿌리기 ----------


def index_version(base: KnowledgeBase, status: IndexVersionStatus) -> IndexVersion:
    elements = compute_index_elements(base.embedding_model, base.embedding_dimensions, CHUNKING)
    now = datetime.now(UTC)
    return IndexVersion(
        id=new_id(),
        knowledge_base_id=base.id,
        schema_version=elements.schema_version,
        embedding_endpoint=base.embedding_endpoint,
        embedding_model=elements.embedding_model,
        embedding_dimensions=elements.embedding_dimensions,
        chunking=CHUNKING,
        chunking_hash=elements.chunking_hash,
        tokenizer_version=elements.tokenizer_version,
        status=status,
        created_at=now,
        retired_at=now if status is IndexVersionStatus.RETIRED else None,
    )


async def add_records(url: str) -> tuple[UUID, UUID, UUID]:
    group = Group(new_id(), "probe-group", "")
    base = KnowledgeBase(
        id=new_id(),
        name="probe",
        description="",
        embedding_endpoint="http://embedding:80",
        embedding_model="BAAI/bge-m3",
        embedding_dimensions=DIMENSIONS,
        reranker_endpoint=None,
        reranker_model=None,
        chunking=CHUNKING,
        current_index_version_id=None,
        is_default=False,
        min_score=None,
        reranker_enabled=False,
        llm_export_allowed=False,
    )
    retired = index_version(base, IndexVersionStatus.RETIRED)
    current = index_version(base, IndexVersionStatus.CURRENT)
    engine = create_engine(url)
    try:
        async with PostgresUnitOfWork(engine).begin() as transaction:
            await transaction.catalog.add_group(group)
            await transaction.catalog.add_knowledge_base(base)
            await transaction.catalog.add_group_to_knowledge_base(base.id, group.id)
            await transaction.catalog.add_index_version(retired)
            await transaction.catalog.add_index_version(current)
            await transaction.catalog.switch_current_version(base.id, current.id)
    finally:
        await engine.dispose()
    return group.id, retired.id, current.id


def seed(log: Log, base_url: str, documents: int) -> str:
    database = f"seed_{documents}"
    with psycopg.connect(f"{base_url}/postgres", autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    url = f"{base_url}/{database}"
    upgrade_to_head(url)
    group_id, retired_id, current_id = run_in_selector_loop(add_records(url))
    with psycopg.connect(url, autocommit=True) as connection:
        source_id = new_id()
        connection.execute(
            "INSERT INTO sources (id, name, kind) VALUES (%s, 'probe', 'push')", [source_id]
        )
        connection.execute(
            "INSERT INTO documents (id, source_id, key, group_id, title, mime, size_bytes,"
            " content_hash, updated_at, status, generation, created_at, modified_at)"
            " SELECT uuidv7(), %s, 'doc-' || i, %s, '문서 ' || i, 'text/plain', 1000,"
            " md5('doc-' || i), now(), 'parsed', 1, now(), now() FROM generate_series(1, %s) AS i",
            [source_id, group_id, documents],
        )
        connection.execute(
            "INSERT INTO document_index_states (document_id, index_version_id, status,"
            " chunk_count, built_content_hash, updated_at)"
            " SELECT id, %s, 'indexed', 10, content_hash, now() FROM documents",
            [current_id],
        )
        connection.execute(
            "INSERT INTO search_copies (index_version_id, copy_id, format_version,"
            " fill_started_at) VALUES (%s, uuidv7(), 1, now())",
            [retired_id],
        )
        connection.execute("VACUUM (ANALYZE) documents")
        connection.execute("VACUUM (ANALYZE) document_index_states")
        counted = connection.execute("SELECT count(*) FROM document_index_states").fetchone()
    log.line(f"  {database}: 문서와 색인 상태 {counted}행, 사본이 남은 물러난 버전 하나")
    return database


# ---------- 띄우고 돌리기 ----------


def wait_until_ready(name: str, *command: str) -> None:
    for _ in range(120):
        done = subprocess.run(["docker", "exec", name, *command], capture_output=True, check=False)
        if done.returncode == 0:
            return
        time.sleep(0.5)
    raise RuntimeError(f"{name}이 준비되지 않았다")


def start_containers(name: str, port: int, password: str, api_key: str) -> None:
    docker("network", "create", name)
    common = ("--pull", "never", "--network", name)
    docker(
        "run", "-d", "--name", f"{name}-postgres", *common,
        "-p", f"127.0.0.1:{port}:5432", "-e", f"POSTGRES_PASSWORD={password}", POSTGRES,
    )  # fmt: skip
    docker(
        "run", "-d", "--name", f"{name}-qdrant", *common,
        "-p", f"127.0.0.1:{port + 1}:6333", "-e", f"QDRANT__SERVICE__API_KEY={api_key}", QDRANT,
    )  # fmt: skip
    wait_until_ready(f"{name}-postgres", "pg_isready", "-h", "127.0.0.1", "-U", "postgres")
    ready = 'exec 3<>/dev/tcp/127.0.0.1/6333; printf "GET /readyz HTTP/1.0\\r\\n\\r\\n" >&3;'
    wait_until_ready(
        f"{name}-qdrant", "bash", "-c", f'{ready} read -r line <&3; [[ $line == *" 200 "* ]]'
    )


def set_qdrant(name: str, state: str) -> None:
    container = f"{name}-qdrant"
    command = {"running": ["start"], "paused": ["pause"], "stopped": ["stop", "-t", "1"]}[state]
    docker(*command, container)
    if state == "running":
        ready = 'exec 3<>/dev/tcp/127.0.0.1/6333; printf "GET /readyz HTTP/1.0\\r\\n\\r\\n" >&3;'
        wait_until_ready(container, "bash", "-c", f'{ready} read -r l <&3; [[ $l == *" 200 "* ]]')


def call_measure(
    arguments: argparse.Namespace, place: str, name: str, databases: list[str]
) -> list[str]:
    port, state = arguments.port, arguments.state
    if place == "host":
        postgres, qdrant = f"127.0.0.1:{port}", f"127.0.0.1:{port + 1}"
        prefix = [sys.executable, str(HERE / "run.py")]
    else:
        postgres, qdrant = f"{name}-postgres:5432", f"{name}-qdrant:6333"
        source = HERE.parents[3] / "src"
        prefix = [
            "docker", "run", "--rm", "--pull", "never", "--network", name,
            "-v", f"{source}:/probe-src:ro", "-v", f"{HERE}:/probe:ro",
            "-e", "PYTHONPATH=/probe-src", "--entrypoint", "python", arguments.image,
            "/probe/run.py",
        ]  # fmt: skip
    base = f"postgresql://postgres:{arguments.password}@{postgres}"
    urls = ",".join(f"{base}/{database}" for database in databases)
    command = [
        *prefix, "--measure", urls, "--qdrant", f"http://{qdrant}",
        "--api-key", arguments.api_key, "--state", state,
    ]  # fmt: skip
    done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", check=False)
    if done.returncode != 0:
        raise RuntimeError(f"{place} {state}: {done.stderr[-1500:]}")
    return done.stdout.splitlines()


def rounds(log: Log, arguments: argparse.Namespace, name: str, base_url: str) -> None:
    turn = 0
    for documents in arguments.scales:
        database = seed(log, base_url, documents)
        for state in STATES:
            arguments.state = state
            if state != "running":
                set_qdrant(name, state)
            for place in ("host", "container"):
                copies = [f"turn_{turn + n}" for n in range(1, arguments.repeats + 1)]
                turn += arguments.repeats
                with psycopg.connect(f"{base_url}/postgres", autocommit=True) as connection:
                    for copied in copies:
                        connection.execute(
                            sql.SQL("CREATE DATABASE {} TEMPLATE {}").format(
                                sql.Identifier(copied), sql.Identifier(database)
                            )
                        )
                for found in call_measure(arguments, place, name, copies):
                    log.line(f"  문서 {documents}건, Qdrant {STATES[state]}, {place}: {found}")
            if state == "paused":
                docker("unpause", f"{name}-qdrant")
            if state == "stopped":
                set_qdrant(name, "running")


def log_environment(log: Log, image: str) -> None:
    log.line("-- 0. 환경 --")
    log.line("  Docker " + docker("version", "--format", "{{.Client.Version}} {{.Server.Version}}"))
    for name in (POSTGRES, QDRANT, image):
        log.line(f"  이미지 {name} {docker('image', 'inspect', '--format', '{{.Id}}', name)}")
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=HERE, capture_output=True, text=True, check=True
    ).stdout.strip()
    log.line(f"  저장소 커밋 {commit}, 스키마의 버전 {head_revision()}")


def orchestrate(arguments: argparse.Namespace) -> None:
    name = f"rag-reindex-probe-{secrets.token_hex(4)}"
    arguments.password, arguments.api_key = secrets.token_hex(16), secrets.token_hex(16)
    base_url = f"postgresql://postgres:{arguments.password}@127.0.0.1:{arguments.port}"
    with arguments.out.open("w", encoding="utf-8", newline="\n") as handle:
        log = Log(handle)
        log_environment(log, arguments.image)
        log.line("-- 1. 씨 뿌리기와 2. 재기 --")
        try:
            start_containers(name, arguments.port, arguments.password, arguments.api_key)
            rounds(log, arguments, name, base_url)
        finally:
            for container in (f"{name}-postgres", f"{name}-qdrant"):
                docker("rm", "-f", "-v", container, check=False)
            docker("network", "rm", name, check=False)
            left = docker("ps", "-a", "--filter", f"name={name}", "--format", "{{.Names}}")
            log.line(f"-- 치우기: 남은 컨테이너 {left or '없음'} --")


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--scales", type=lambda t: [int(n) for n in t.split(",")], default="10000")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--port", type=int, default=55600)
    parser.add_argument("--image", default="rag-engine-test/rag-engine-server:0.1.0-rc.1")
    parser.add_argument("--out", type=Path, default=HERE / "run_out.txt")
    parser.add_argument("--measure", help="재는 쪽으로 돈다(이 스크립트가 스스로 부른다)")
    parser.add_argument("--qdrant")
    parser.add_argument("--api-key", dest="api_key")
    parser.add_argument("--state", choices=list(STATES))
    arguments = parser.parse_args()
    if arguments.measure:
        running = arguments.state == "running"
        for url in arguments.measure.split(","):
            measured = measure_once(url, arguments.qdrant, arguments.api_key, running=running)
            print(run_in_selector_loop(measured), flush=True)
        return 0
    orchestrate(arguments)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
