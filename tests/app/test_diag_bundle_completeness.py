"""진단 묶음이 다 찼는지와 다 찬 묶음에 비밀이 없는지(diag-bundle 티켓 11, 스토리 71).

점검 여덟과 사실 칸 일곱이 정해진 차례로 든 묶음 하나를 짓고, 칸마다 따로 본 시험(티켓 06~10)이
놓친 틈을 한 묶음으로 다시 본다. 그리고 결과 코드의 닫힌 목록과 원인 문장 표가 서로 어긋나지
않는지, 실행 차례가 명세와 같은지 본다.
"""

import asyncio
import json
import os
from datetime import timedelta
from urllib.parse import urlsplit
from uuid import UUID

import pytest
from tests.app.test_create_diag_bundle import (
    CHAIN,
    DATABASE_URL,
    NOW,
    RELEASE,
    FakeAddresses,
    FakeFolder,
    FakeReports,
    FakeSchema,
)
from tests.support.diag_activity import FakeActivity
from tests.support.diag_search_copy import ProbedSearchCopy
from tests.support.diag_source_fakes import FakeConnections, FakeSources

from rag_engine.adapters.diag_settings import diag_settings_report
from rag_engine.adapters.settings import Settings
from rag_engine.app.create_diag_bundle import CreateDiagBundleDeps, create_diag_bundle
from rag_engine.domain.diag_bundles import DiagBundleVia
from rag_engine.domain.diag_checks import (
    CheckName,
    ResultCode,
    cause_sentence,
    status_of,
)
from rag_engine.domain.diag_settings import SettingsReport, SettingValue
from rag_engine.domain.diag_sources import SourceSnapshot
from rag_engine.domain.entities import (
    JsonValue,
    ReindexReason,
    Source,
    SourceKind,
    SyncRecord,
    SyncRecordStatus,
    SyncTrigger,
)
from rag_engine.domain.service_reach import REACH_LIMIT_SECONDS, ReachResult, UnreachableReason

MARKER = "표지-ZXQ-비밀"
CHECK_ORDER = [
    "database",
    "migration",
    "qdrant",
    "index",
    "embedding",
    "reranker",
    "sources",
    "admin_page",
]
FACT_ORDER = [
    "release",
    "knowledge_bases",
    "sources",
    "search_latency",
    "login_events",
    "settings",
    "job_queue",
]
# diag-bundle 명세의 표에 적힌 스물둘과 qdrant-search 명세의 표에 적힌 다섯.
SPEC_CODES = {
    "ok",
    "timed_out",
    "internal_error",
    "database_unreachable",
    "blocked_by_database",
    "blocked_by_migration",
    "migration_not_run",
    "migration_behind",
    "migration_unknown",
    "source_unreadable",
    "source_path_rejected",
    "connector_unavailable",
    "connector_error",
    "source_sync_unreadable",
    "no_current_version",
    "reindex_needed",
    "no_documents",
    "not_configured",
    "unused",
    "embedding_unreachable",
    "reranker_unreachable",
    "admin_page_unreachable",
    "qdrant_unreachable",
    "qdrant_bad_key",
    "qdrant_no_space",
    "qdrant_rejected",
    "search_copy_not_ready",
}


class _Reach:
    """주소마다 정해 둔 결과를 내는 닿아 보는 포트의 가짜. 정해 두지 않은 주소는 200으로 닿는다.
    닿아 본 주소와 그 시각의 차례를 적는다."""

    def __init__(self, outcomes: dict[str, ReachResult] | None = None) -> None:
        self.calls: list[str] = []
        self._outcomes = outcomes or {}

    async def reach_http(self, url: str, *, limit: float = REACH_LIMIT_SECONDS) -> ReachResult:
        self.calls.append(url)
        parts = urlsplit(url)
        return self._outcomes.get(url) or ReachResult(
            None, parts.hostname or "", parts.port or 80, 200
        )

    async def reach_database(
        self, database_url: str, *, limit: float = REACH_LIMIT_SECONDS
    ) -> ReachResult:
        self.calls.append("database")
        return ReachResult(None, "postgres", 5432)


def _source_with_marker() -> SourceSnapshot:
    """설정, 제외 패턴, 동기화 기록의 `options`에 표지를 심은 원천 하나."""
    source = Source(
        UUID(int=1),
        "docs",
        SourceKind.PULL,
        NOW,
        connector="server_path",
        config={"folder": f"/sources/{MARKER}", "token": MARKER},
        schedule="0 3 * * *",
        next_run_at=NOW + timedelta(hours=1),
        paused=False,
        exclude_patterns=(MARKER,),
    )
    record = SyncRecord(
        id=UUID(int=2),
        source_id=source.id,
        job_id=UUID(int=3),
        trigger=SyncTrigger.SCHEDULE,
        options={"reread": MARKER},
        status=SyncRecordStatus.SUCCEEDED,
        failure_code=None,
        created_at=NOW,
        started_at=NOW,
        finished_at=NOW + timedelta(seconds=3),
        listed=1,
        added=1,
        updated=0,
        deleted=0,
        unchanged=0,
        skipped={},
        not_accepted={},
        failed={},
    )
    return SourceSnapshot(source, (record,))


def _settings_report() -> SettingsReport:
    """값은 싣는 설정과 싣지 않은 이름이 든 보고. 싣지 않는 설정의 값은 보고에 들어오지 못한다."""
    return SettingsReport(
        values=(
            SettingValue("RAG_PARSE_TIMEOUT_SECONDS", 30, 300, changed=True),
            SettingValue("RAG_DEFAULT_EMBEDDING_URL", "embedding:8080", None, None),
        ),
        withheld=("RAG_DATABASE_URL", "RAG_PG_TOOLS_PREFIX"),
    )


def _deps(
    reach: _Reach,
    folder: FakeFolder,
    *,
    database_url: str = DATABASE_URL,
    embedding_addresses: list[str] | None = None,
    default_embedding_url: str | None = None,
    admin_page_url: str | None = None,
    sources: tuple[SourceSnapshot, ...] = (),
    settings: SettingsReport | None = None,
) -> CreateDiagBundleDeps:
    return CreateDiagBundleDeps(
        reach=reach,
        folder=folder,
        schema=FakeSchema(),
        activity=FakeActivity(),
        sources=FakeSources(sources),
        connectors=FakeConnections(),
        knowledge_base_reports=FakeReports(),
        search_copy=ProbedSearchCopy(),
        migration_chain=CHAIN,
        addresses=FakeAddresses(embedding=embedding_addresses, reranker=[]),
        database_url=database_url,
        default_embedding_url=default_embedding_url,
        default_reranker_url=None,
        admin_page_url=admin_page_url,
        settings=settings or SettingsReport(values=(), withheld=()),
        release=RELEASE,
        clock=lambda: NOW,
    )


def _document(folder: FakeFolder) -> dict[str, JsonValue]:
    assert len(folder.files) == 1
    loaded: JsonValue = json.loads(next(iter(folder.files.values())).decode("utf-8"))
    assert isinstance(loaded, dict)
    return loaded


# ------------------------------------------------ 점검 여덟과 사실 칸 일곱


async def test_점검_여덟과_사실_칸_일곱이_정해진_차례로_든다() -> None:
    folder = FakeFolder()

    await create_diag_bundle(
        _deps(_Reach(), folder, admin_page_url="http://admin:3000"), DiagBundleVia.COMMAND
    )

    document = _document(folder)
    checks = document["checks"]
    assert isinstance(checks, list)
    names = [check["name"] for check in checks if isinstance(check, dict)]
    assert names == CHECK_ORDER
    facts = [
        key for key in document if key not in {"format", "created_at", "created_via", "checks"}
    ]
    assert facts == FACT_ORDER


async def test_결과_코드의_닫힌_목록은_명세의_표와_같고_코드마다_상태가_정해져_있다() -> None:
    assert {code.value for code in ResultCode} == SPEC_CODES
    assert len(ResultCode) == 27
    for code in ResultCode:
        assert status_of(code) is not None


def _sentences_of(code: ResultCode) -> set[str]:
    """한 코드가 어느 점검의 것으로든 지을 수 있는 원인 문장들. 필요한 사실을 다 넘겨 본다."""
    sentences: set[str] = set()
    for check in CheckName:
        try:
            sentences.add(
                cause_sentence(
                    code,
                    via=DiagBundleVia.COMMAND,
                    host="host",
                    port=1,
                    reason=UnreachableReason.OTHER,
                    applied="aa11",
                    expected="bb22",
                    sources=("docs",),
                    knowledge_bases=("default",),
                    reindex_reasons=(ReindexReason.EMBEDDING_CHANGED,),
                    check=check,
                    addresses=(("host", 1),),
                )
            )
        except ValueError:
            continue
    return sentences


def test_원인_문장_표의_모든_코드가_빈_문장이_아닌_문장을_짓는다() -> None:
    # 코드를 더하고 문장을 빠뜨리면 그 코드는 어느 점검으로도 문장을 짓지 못해 여기서 떨어진다.
    missing = [code.value for code in ResultCode if not _sentences_of(code)]
    assert missing == []
    assert all(sentence.strip() for code in ResultCode for sentence in _sentences_of(code))


# ------------------------------------------------ 실행 차례


async def test_관리자_페이지는_처음부터_돌고_임베딩은_데이터베이스_연결_뒤에_닿는다() -> None:
    order: list[str] = []

    class Reach(_Reach):
        async def reach_http(self, url: str, *, limit: float = REACH_LIMIT_SECONDS) -> ReachResult:
            order.append(f"http:{urlsplit(url).hostname}")
            return await super().reach_http(url, limit=limit)

        async def reach_database(
            self, database_url: str, *, limit: float = REACH_LIMIT_SECONDS
        ) -> ReachResult:
            order.append("database:start")
            await asyncio.sleep(0.05)
            order.append("database:end")
            return await super().reach_database(database_url, limit=limit)

    await create_diag_bundle(
        _deps(Reach(), FakeFolder(), admin_page_url="http://admin:3000"), DiagBundleVia.COMMAND
    )

    # 관리자 페이지는 데이터베이스 연결이 끝나기 전에 이미 닿아 봤고, 임베딩 서버는 그 뒤에 닿는다.
    assert order.index("http:admin") < order.index("database:end")
    assert order.index("database:end") < order.index("http:embedding")


async def test_사실_칸_settings는_분류를_거친_보고를_이름_차례로_싣는다() -> None:
    folder = FakeFolder()

    await create_diag_bundle(
        _deps(_Reach(), folder, settings=_settings_report()), DiagBundleVia.COMMAND
    )

    assert _document(folder)["settings"] == {
        "values": [
            {
                "name": "RAG_DEFAULT_EMBEDDING_URL",
                "value": "embedding:8080",
                "default": None,
                "changed": None,
            },
            {
                "name": "RAG_PARSE_TIMEOUT_SECONDS",
                "value": 30,
                "default": 300,
                "changed": True,
            },
        ],
        "withheld": ["RAG_DATABASE_URL", "RAG_PG_TOOLS_PREFIX"],
    }


# ------------------------------------------------ 비밀 시험(스토리 71)


def _real_settings_report(monkeypatch: pytest.MonkeyPatch) -> SettingsReport:
    """표지를 심은 실제 설정을 분류 어댑터에 통과시킨 보고. 이 PC의 `RAG_` 환경 변수는 지운다."""
    for name in [name for name in os.environ if name.startswith("RAG_")]:
        monkeypatch.delenv(name)
    planted = {
        "RAG_DATABASE_URL": f"postgresql+psycopg://rag:{MARKER}@postgres:5432/ragdb",
        "RAG_DATA_DIR": "/data",
        "RAG_BACKUP_DIR": "/backups",
        "RAG_ALLOWED_HOSTS": "rag.example.org",
        "RAG_QDRANT_URL": "http://qdrant:6333",
        "RAG_QDRANT_API_KEY": "test-qdrant-key",
        "RAG_PG_TOOLS_PREFIX": f'["{MARKER}"]',
        "RAG_DEFAULT_EMBEDDING_URL": f"http://user:{MARKER}@embedding:8080/path?token={MARKER}",
        "RAG_ADMIN_PAGE_URL": f"http://admin:{MARKER}@admin:3000/path?token={MARKER}",
        "RAG_JUDGE_URL": f"https://judge:{MARKER}@llm.example.org/v1?token={MARKER}",
        "RAG_JUDGE_API_KEY": MARKER,
    }
    for name, value in planted.items():
        monkeypatch.setenv(name, value)
    environ = {
        "RAG_SOURCES_DIR": "/mnt/sources",
        "RAG_EVAL_DATABASE_URL": f"postgresql://x:{MARKER}@db/eval",
        "RAG_JUDGE_API_KEY": MARKER,
        "AWS_SECRET_ACCESS_KEY": MARKER,
    }
    return diag_settings_report(Settings(_env_file=None), environ)


async def test_표지를_심은_다_찬_묶음의_글에_표지가_없다(monkeypatch: pytest.MonkeyPatch) -> None:
    folder = FakeFolder()
    secret_database = f"postgresql+psycopg://rag:{MARKER}@postgres:5432/ragdb"
    embedding = f"http://user:{MARKER}@embedding:8080/path?token={MARKER}"
    admin = f"http://admin:{MARKER}@admin:3000/path?token={MARKER}"
    reach = _Reach()

    created = await create_diag_bundle(
        _deps(
            reach,
            folder,
            database_url=secret_database,
            embedding_addresses=[embedding],
            default_embedding_url=embedding,
            admin_page_url=admin,
            sources=(_source_with_marker(),),
            settings=_real_settings_report(monkeypatch),
        ),
        DiagBundleVia.COMMAND,
    )

    document = _document(folder)
    text = json.dumps(document, ensure_ascii=False)
    assert MARKER not in text
    assert MARKER not in repr(created)
    # 표지를 심은 값이 실제로 점검과 사실 칸에 흘러 들어갔다(심지 않아 늘 참인 시험이 아니다).
    assert any("embedding:8080" in call for call in reach.calls)
    assert any("admin:3000" in call for call in reach.calls)
    sources = document["sources"]
    assert isinstance(sources, list)
    assert [source["name"] for source in sources if isinstance(source, dict)] == ["docs"]
    settings = document["settings"]
    assert isinstance(settings, dict)
    values = settings["values"]
    assert isinstance(values, list)
    by_name = {entry["name"]: entry for entry in values if isinstance(entry, dict)}
    assert by_name["RAG_ADMIN_PAGE_URL"]["value"] == "admin:3000"
    assert by_name["RAG_DEFAULT_EMBEDDING_URL"]["value"] == "embedding:8080"
    assert by_name["RAG_JUDGE_URL"]["value"] == "llm.example.org:443"
    assert by_name["RAG_SOURCES_DIR"]["value"] == "/mnt/sources"
    assert settings["withheld"] == [
        "RAG_DATABASE_URL",
        "RAG_JUDGE_API_KEY",
        "RAG_PG_TOOLS_PREFIX",
        "RAG_QDRANT_API_KEY",
    ]
    # 표지를 심었어도 점검 여덟과 사실 칸 일곱은 다 든 묶음이다(자리가 비어서 초록인 시험이 아니다).
    checks = document["checks"]
    assert isinstance(checks, list)
    assert [check["name"] for check in checks if isinstance(check, dict)] == CHECK_ORDER
    assert {*FACT_ORDER} <= set(document)
