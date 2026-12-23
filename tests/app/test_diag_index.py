"""진단 묶음의 색인 점검과 사실 칸 `knowledge_bases`의 판정(diag-bundle 티켓 07, 명세 "점검과 결과
코드", "사실 칸", "단위 시험").

판정에 쓰는 값은 대시보드와 지식베이스 화면이 쓰는 지식베이스 보고(`KnowledgeBaseReport`)의 값이다.
화면과 묶음이 다른 답을 내지 않게, 보고의 참/거짓 값(`reindex_needed`)이 아니라 재색인 까닭의 목록과
문서 수로 가른다.
"""

from collections.abc import Sequence
from dataclasses import replace
from uuid import UUID

import pytest
from tests.records import make_index_version, make_knowledge_base

from rag_engine.app.admin_knowledge_bases import BuildProgress, KnowledgeBaseReport
from rag_engine.app.diag_index import (
    ReadBlocked,
    ReadTimedOut,
    ReportsRead,
    index_check,
    knowledge_base_code,
    knowledge_bases_fact,
    knowledge_bases_fact_of,
)
from rag_engine.domain.diag_checks import CheckName, CheckStatus, ResultCode
from rag_engine.domain.entities import (
    IndexVersionStatus,
    JsonValue,
    ReindexReason,
)


def _report(
    name: str = "default",
    *,
    documents: int = 3,
    reasons: Sequence[ReindexReason] = (),
    has_current: bool = True,
    chunks: int = 12,
    building: tuple[int, int, int] | None = None,
) -> KnowledgeBaseReport:
    """보고 하나. `reasons`가 비어 있고 현재 버전이 있으면 그대로 쓰는 정상 지식베이스다."""
    knowledge_base = make_knowledge_base(name)
    current = (
        make_index_version(knowledge_base, IndexVersionStatus.CURRENT) if has_current else None
    )
    building_version = (
        None
        if building is None
        else make_index_version(knowledge_base, IndexVersionStatus.BUILDING)
    )
    numbers: dict[UUID, int] = {}
    if current is not None:
        numbers[current.id] = 1
    progress = None
    if building_version is not None and building is not None:
        numbers[building_version.id] = 2 if current is not None else 1
        progress = BuildProgress(
            version=building_version,
            number=numbers[building_version.id],
            pending=building[0],
            indexed=building[1],
            failed=building[2],
        )
    return KnowledgeBaseReport(
        knowledge_base=knowledge_base,
        document_count=documents,
        current=current,
        building=progress,
        # 보고의 참/거짓 값은 일부러 낡은 값을 둔다. 판정이 까닭의 목록만 보는지 가리려는 것이다.
        reindex_needed=current is None,
        reindex_reasons=tuple(reasons),
        chunk_count=chunks if current is not None else 0,
        numbers=numbers,
    )


# ---------------------------------------------------------------- 지식베이스 하나의 코드


def test_까닭이_없고_문서가_있으면_문제가_없다() -> None:
    assert knowledge_base_code(_report()) is None


def test_까닭에_현재_버전_없음이_있으면_현재_버전_없음이다() -> None:
    report = _report(
        reasons=[ReindexReason.NO_CURRENT_VERSION], has_current=False, documents=2, chunks=0
    )

    assert knowledge_base_code(report) is ResultCode.NO_CURRENT_VERSION


def test_그_밖의_까닭이_하나라도_있으면_재색인이_필요하다() -> None:
    report = _report(reasons=[ReindexReason.EMBEDDING_CHANGED])

    assert knowledge_base_code(report) is ResultCode.REINDEX_NEEDED


def test_문서가_하나도_없어도_지식베이스_하나의_코드는_문제가_없다() -> None:
    # 문서 없음은 지식베이스마다의 코드가 아니라 설치 전체의 코드다(`index_check`).
    assert knowledge_base_code(_report(documents=0)) is None


def test_여럿이_맞으면_현재_버전_없음이_재색인_필요보다_앞선다() -> None:
    report = _report(
        reasons=[ReindexReason.NO_CURRENT_VERSION, ReindexReason.EMBEDDING_CHANGED],
        documents=0,
    )

    assert knowledge_base_code(report) is ResultCode.NO_CURRENT_VERSION


def test_재색인_필요는_문서가_없어도_재색인_필요다() -> None:
    report = _report(reasons=[ReindexReason.SCHEMA_CHANGED], documents=0)

    assert knowledge_base_code(report) is ResultCode.REINDEX_NEEDED


def test_현재_버전도_문서도_없는_지식베이스는_재색인_필요가_아니다() -> None:
    # 보고의 참/거짓 값은 현재 버전이 없으면 문서가 없어도 참이다. 까닭의 목록은 비어 있다.
    report = _report(documents=0, reasons=[], has_current=False, chunks=0)

    assert report.reindex_needed is True
    assert knowledge_base_code(report) is None


# ---------------------------------------------------------------- 점검의 코드와 문장


def test_모든_지식베이스가_정상이면_점검이_정상이고_이름과_코드를_싣는다() -> None:
    check = index_check([_report("b"), _report("a")])

    assert check.name is CheckName.INDEX
    assert (check.status, check.code, check.message) == (
        CheckStatus.OK,
        ResultCode.OK,
        "정상입니다.",
    )
    assert check.details == {
        "knowledge_bases": [{"name": "a", "code": "ok"}, {"name": "b", "code": "ok"}]
    }


def test_문서를_하나도_넣지_않은_설치는_문서_없음이고_문장이_이름_없이_안내한다() -> None:
    check = index_check([_report("default", documents=0)])

    assert (check.status, check.code) == (CheckStatus.PROBLEM, ResultCode.NO_DOCUMENTS)
    assert check.message == "설치에 문서가 하나도 없습니다. 문서를 올리거나 원천을 동기화하세요."
    assert check.details == {"knowledge_bases": [{"name": "default", "code": "no_documents"}]}


def test_모든_지식베이스에_문서가_없으면_지식베이스마다_문서_없음이다() -> None:
    check = index_check([_report("b", documents=0), _report("a", documents=0)])

    assert check.code is ResultCode.NO_DOCUMENTS
    assert check.details == {
        "knowledge_bases": [
            {"name": "a", "code": "no_documents"},
            {"name": "b", "code": "no_documents"},
        ]
    }


def test_문서가_든_지식베이스가_하나라도_있으면_빈_지식베이스는_문제가_아니다() -> None:
    check = index_check([_report("empty", documents=0), _report("full", documents=4)])

    assert (check.status, check.code, check.message) == (
        CheckStatus.OK,
        ResultCode.OK,
        "정상입니다.",
    )
    assert check.details == {
        "knowledge_bases": [{"name": "empty", "code": "ok"}, {"name": "full", "code": "ok"}]
    }


def test_다시_색인해야_하는_설치는_까닭의_말을_문장에_싣는다() -> None:
    check = index_check([_report(reasons=[ReindexReason.EMBEDDING_CHANGED])])

    assert check.code is ResultCode.REINDEX_NEEDED
    assert check.message == (
        "default 지식베이스를 다시 색인해야 합니다(embedding_changed)."
        " 대시보드에서 '재색인 시작'을 누르세요."
    )


def test_현재_버전이_없는_지식베이스가_있으면_점검의_코드가_현재_버전_없음이다() -> None:
    check = index_check(
        [
            _report("docs", documents=0),
            _report("faq", reasons=[ReindexReason.EMBEDDING_CHANGED]),
            _report(
                "wiki",
                reasons=[ReindexReason.NO_CURRENT_VERSION],
                has_current=False,
                documents=4,
            ),
        ]
    )

    assert check.code is ResultCode.NO_CURRENT_VERSION
    expected = (
        "wiki 지식베이스에 검색이 찾아볼 색인 버전이 없습니다."
        " 대시보드에서 재색인을 시작하세요. 다른 문제가 있는 것이 1개 더 있습니다."
    )
    assert check.message == expected, (
        f"문장의 대상이 점검의 코드가 아닌 지식베이스까지 들었다({check.message})"
    )
    assert check.details == {
        "knowledge_bases": [
            {"name": "docs", "code": "ok"},
            {"name": "faq", "code": "reindex_needed"},
            {"name": "wiki", "code": "no_current_version"},
        ]
    }


def test_점검의_코드는_지식베이스들의_코드_가운데_가장_앞선_것이다() -> None:
    check = index_check(
        [
            _report("a", reasons=[ReindexReason.NO_CURRENT_VERSION], has_current=False),
            _report("b", reasons=[ReindexReason.CHUNKER_CHANGED]),
        ]
    )

    assert check.code is ResultCode.NO_CURRENT_VERSION
    assert check.message.startswith("a 지식베이스에 검색이 찾아볼 색인 버전이 없습니다")
    assert check.message.endswith("다른 문제가 있는 것이 1개 더 있습니다.")


def test_점검의_코드에_해당하는_지식베이스가_여럿이면_이름_차례로_셋까지_든다() -> None:
    reasons = [ReindexReason.SCHEMA_CHANGED]
    reports = [_report(name, reasons=reasons) for name in ["e", "c", "a", "d", "b"]]

    check = index_check(reports)

    assert check.message.startswith("a, b, c 외 2개 지식베이스를 다시 색인해야 합니다")


def test_정상인_지식베이스는_문제가_있는_것의_수에_세지_않는다() -> None:
    check = index_check([_report("ok"), _report("stale", reasons=[ReindexReason.SCHEMA_CHANGED])])

    assert check.message.startswith("stale 지식베이스를 다시 색인해야 합니다")
    assert not check.message.endswith("더 있습니다.")


def test_재색인_필요가_여럿이면_그_지식베이스들의_까닭을_모아_선언_차례로_잇는다() -> None:
    check = index_check(
        [
            _report("a", reasons=[ReindexReason.SCHEMA_CHANGED]),
            _report("b", reasons=[ReindexReason.EMBEDDING_CHANGED, ReindexReason.SCHEMA_CHANGED]),
        ]
    )

    assert check.message.startswith(
        "a, b 지식베이스를 다시 색인해야 합니다(embedding_changed, schema_changed)."
    )


def test_지식베이스가_하나도_없으면_문제로_적지_않는다() -> None:
    check = index_check([])

    assert (check.code, check.details) == (ResultCode.OK, {"knowledge_bases": []})


def test_받은_차례와_상관없이_같은_점검을_낸다() -> None:
    reports = [_report("x", documents=0), _report("y", documents=0), _report("z")]

    assert index_check(reports) == index_check(list(reversed(reports)))


# ---------------------------------------------------------------- 사실 칸 knowledge_bases


def _as_list(value: JsonValue) -> list[JsonValue]:
    assert isinstance(value, list)
    return value


def test_사실_칸은_지식베이스마다_수와_버전과_모델을_이름_차례로_적는다() -> None:
    fact = _as_list(knowledge_bases_fact([_report("b", documents=5, chunks=40), _report("a")]))

    assert [entry for entry in fact if isinstance(entry, dict)][0] == {
        "name": "a",
        "document_count": 3,
        "chunk_count": 12,
        "current_version": 1,
        "building": None,
        "reindex_needed": False,
        "reindex_reasons": [],
        "embedding_model": "BAAI/bge-m3",
        "embedding_dimensions": 1024,
        "reranker_model": None,
    }
    second = fact[1]
    assert isinstance(second, dict)
    assert (second["name"], second["document_count"], second["chunk_count"]) == ("b", 5, 40)


def test_사실_칸은_만드는_중인_버전의_번호와_진행을_싣는다() -> None:
    fact = _as_list(knowledge_bases_fact([_report(building=(4, 7, 1))]))

    entry = fact[0]
    assert isinstance(entry, dict)
    assert entry["building"] == {"number": 2, "pending": 4, "indexed": 7, "failed": 1}
    assert entry["current_version"] == 1


def test_사실_칸은_현재_버전이_없으면_번호를_null로_적고_보고의_판정과_까닭을_그대로_싣는다() -> (
    None
):
    report = _report(
        reasons=[ReindexReason.NO_CURRENT_VERSION], has_current=False, documents=2, chunks=0
    )

    entry = _as_list(knowledge_bases_fact([report]))[0]

    assert isinstance(entry, dict)
    assert entry["current_version"] is None
    assert entry["chunk_count"] == 0
    assert entry["reindex_needed"] is True
    assert entry["reindex_reasons"] == ["no_current_version"]


def test_사실_칸의_재색인_필요는_보고의_값을_그대로_싣는다() -> None:
    # 현재 버전도 문서도 없으면 보고는 재색인이 필요하다고 하면서 까닭의 목록은 비어 있다.
    report = _report(has_current=False, documents=0, chunks=0)

    entry = _as_list(knowledge_bases_fact([report]))[0]

    assert isinstance(entry, dict)
    assert entry["reindex_needed"] is True
    assert entry["reindex_reasons"] == []


@pytest.mark.parametrize(
    ("code", "reason"),
    [
        (ResultCode.BLOCKED_BY_DATABASE, "blocked_by_database"),
        (ResultCode.BLOCKED_BY_MIGRATION, "blocked_by_migration"),
    ],
)
def test_읽기가_막혔으면_사실_칸에_막은_까닭을_적는다(code: ResultCode, reason: str) -> None:
    assert knowledge_bases_fact_of(ReadBlocked(code)) == {"unavailable": reason}


def test_읽기가_한도를_넘겼으면_사실_칸에_시간이_찼다고_적는다() -> None:
    assert knowledge_bases_fact_of(ReadTimedOut()) == {"unavailable": "timed_out"}


def test_읽었으면_사실_칸에_지식베이스의_목록을_적는다() -> None:
    fact = knowledge_bases_fact_of(ReportsRead((_report("a"),)))

    assert [entry["name"] for entry in _as_list(fact) if isinstance(entry, dict)] == ["a"]


def test_사실_칸에_임베딩과_리랭커의_주소를_싣지_않는다() -> None:
    entry = _as_list(knowledge_bases_fact([_report()]))[0]

    assert isinstance(entry, dict)
    assert not any("endpoint" in key or "url" in key for key in entry)


def test_리랭커_모델이_있으면_그_이름을_싣는다() -> None:
    report = _report()
    report = replace(
        report,
        knowledge_base=replace(
            report.knowledge_base, reranker_endpoint="http://rr:80", reranker_model="rr-model"
        ),
    )

    entry = _as_list(knowledge_bases_fact([report]))[0]

    assert isinstance(entry, dict)
    assert entry["reranker_model"] == "rr-model"


@pytest.mark.parametrize("count", [0, 1])
def test_사실_칸은_지식베이스_수만큼_항목을_적고_없으면_빈_목록이다(count: int) -> None:
    reports = [_report()] * count

    assert len(_as_list(knowledge_bases_fact(reports))) == count
