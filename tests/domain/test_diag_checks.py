"""진단 묶음 점검의 결과 코드와 원인 문장의 표(diag-bundle 티켓 05, 명세 "점검과 결과 코드",
"원인 문장", "단위 시험").

표는 한 자리(`domain/diag_checks.py`)에 있고 점검을 짓는 티켓이 자기 줄을 채운다. 모든 코드와 갈래와
한도의 조합에 문장이 비지 않는지 보는 시험이 뒤의 티켓이 코드를 더하고 문장을 빠뜨리면 떨어지게
한다.
"""

import itertools

import pytest

from rag_engine.domain.diag_bundles import DiagBundleVia
from rag_engine.domain.diag_checks import (
    CHECK_SCREEN_NAMES,
    DATABASE_READ_LIMIT_SECONDS,
    STATUS_WORDS,
    CheckName,
    CheckResult,
    CheckStatus,
    ResultCode,
    address_list,
    append_other_problems,
    cause_sentence,
    database_read_timed_out_sentence,
    judge_migration,
    name_list,
    reportable_host,
    status_of,
    table_read_block,
)
from rag_engine.domain.entities import ReindexReason, reindex_reasons_text
from rag_engine.domain.errors import ErrorCode
from rag_engine.domain.service_reach import UnreachableReason

SOURCE_PROBLEM_CODES = (
    ResultCode.SOURCE_UNREADABLE,
    ResultCode.SOURCE_PATH_REJECTED,
    ResultCode.CONNECTOR_UNAVAILABLE,
    ResultCode.CONNECTOR_ERROR,
    ResultCode.SOURCE_SYNC_UNREADABLE,
)

_INDEX_CODES = (
    ResultCode.NO_CURRENT_VERSION,
    ResultCode.SEARCH_COPY_NOT_READY,
    ResultCode.REINDEX_NEEDED,
    ResultCode.NO_DOCUMENTS,
)


def test_점검의_상태는_닫힌_넷이고_화면의_말이_있다() -> None:
    assert {status.value for status in CheckStatus} == {"ok", "problem", "unchecked", "unused"}
    assert STATUS_WORDS == {
        CheckStatus.OK: "정상",
        CheckStatus.PROBLEM: "문제",
        CheckStatus.UNCHECKED: "확인 못 함",
        CheckStatus.UNUSED: "쓰지 않음",
    }


def test_점검마다_화면_이름이_있다() -> None:
    assert set(CHECK_SCREEN_NAMES) == set(CheckName)
    assert CHECK_SCREEN_NAMES[CheckName.DATABASE] == "데이터베이스 연결"
    assert CheckName.DATABASE.value == "database"


def test_같은_뜻의_코드는_이미_있는_코드와_글자가_같다() -> None:
    assert ResultCode.DATABASE_UNREACHABLE.value == ErrorCode.DATABASE_UNREACHABLE.value
    assert ResultCode.INTERNAL_ERROR.value == ErrorCode.INTERNAL_ERROR.value
    assert ResultCode.OK.value == "ok"
    assert ResultCode.TIMED_OUT.value == "timed_out"


def test_정상이면_정상입니다라고_쓴다() -> None:
    assert cause_sentence(ResultCode.OK) == "정상입니다."


def test_예상하지_못한_오류의_문장은_서버_로그를_가리킨다() -> None:
    assert cause_sentence(ResultCode.INTERNAL_ERROR) == (
        "점검하다 예상하지 못한 오류가 나 확인하지 못했습니다."
        " `docker compose logs --tail 200 server`를 보세요."
    )


def test_화면에서_생성_전체의_한도가_차면_20초와_명령_안내를_든다() -> None:
    assert cause_sentence(ResultCode.TIMED_OUT, via=DiagBundleVia.SCREEN) == (
        "정해 둔 시간(20초) 안에 끝나지 않아 확인하지 못했습니다."
        " 서버에서 명령으로 생성하면 더 오래 기다립니다."
    )


def test_명령에서_생성_전체의_한도가_차면_300초를_든다() -> None:
    assert cause_sentence(ResultCode.TIMED_OUT, via=DiagBundleVia.COMMAND) == (
        "정해 둔 시간(300초) 안에 끝나지 않아 확인하지 못했습니다."
    )


@pytest.mark.parametrize(
    ("reason", "word"),
    [
        (UnreachableReason.NAME_NOT_FOUND, "이름을 찾지 못함"),
        (UnreachableReason.REFUSED, "연결 거부"),
        (UnreachableReason.TIMEOUT, "시간 초과"),
        (UnreachableReason.OTHER, "그 밖의 오류"),
    ],
)
def test_데이터베이스에_닿지_못한_문장은_호스트와_포트와_갈래의_말을_든다(
    reason: UnreachableReason, word: str
) -> None:
    sentence = cause_sentence(
        ResultCode.DATABASE_UNREACHABLE, host="postgres", port=5432, reason=reason
    )

    assert sentence == (
        f"데이터베이스(postgres:5432)에 연결하지 못했습니다({word})."
        " `docker compose ps`로 postgres 컨테이너가 떠 있는지 보세요."
    )


def test_접속을_거절당한_문장은_다른_글이다() -> None:
    sentence = cause_sentence(
        ResultCode.DATABASE_UNREACHABLE,
        host="postgres",
        port=5432,
        reason=UnreachableReason.REJECTED,
    )

    assert sentence == (
        "데이터베이스(postgres:5432)가 접속을 받지 않았습니다(접속 거절)."
        " 비밀번호가 다르거나 데이터베이스가 아직 뜨는 중일 수 있습니다."
        " `docker compose logs --tail 200 postgres`를 보세요."
    )


def test_호스트를_읽지_못했으면_괄호_없이_적는다() -> None:
    sentence = cause_sentence(
        ResultCode.DATABASE_UNREACHABLE, host="", port=0, reason=UnreachableReason.OTHER
    )

    assert sentence.startswith("데이터베이스에 연결하지 못했습니다(그 밖의 오류).")


def test_필요한_사실이_없으면_문장을_짓지_않는다() -> None:
    with pytest.raises(ValueError, match="만든 길"):
        cause_sentence(ResultCode.TIMED_OUT)
    with pytest.raises(ValueError, match="갈래"):
        cause_sentence(ResultCode.DATABASE_UNREACHABLE, host="postgres", port=5432)


def test_모든_코드와_갈래와_만든_길의_조합이_빈_문장이나_채우지_않은_자리를_내지_않는다() -> None:
    # 뒤의 티켓이 닫힌 목록에 코드를 더하고 문장을 빠뜨리면 이 시험이 떨어진다.
    for code, via, reason, applied, names, check, http_status in itertools.product(
        ResultCode,
        DiagBundleVia,
        [None, *UnreachableReason],
        [None, "a1b2"],
        [(), ("default",)],
        [None, *CheckName],
        [None, 503],
    ):
        label = (code, via, reason, applied, names, check, http_status)
        try:
            sentence = cause_sentence(
                code,
                via=via,
                host="postgres",
                port=5432,
                reason=reason,
                applied=applied,
                expected="c3d4",
                knowledge_bases=names,
                reindex_reasons=[ReindexReason.EMBEDDING_CHANGED],
                check=check,
                addresses=[("embedding", 80)],
                http_status=http_status,
                sources=names,
            )
        except ValueError:
            # 사실이 꼭 필요한 코드를 사실 없이 불렀다. 사실이 있는 조합이 같은 코드를 덮는다.
            if code in (ResultCode.DATABASE_UNREACHABLE, ResultCode.QDRANT_UNREACHABLE):
                assert reason is None, label
            elif code in (*SOURCE_PROBLEM_CODES, *_INDEX_CODES):
                assert not names, label
            elif code in (
                ResultCode.EMBEDDING_UNREACHABLE,
                ResultCode.RERANKER_UNREACHABLE,
                ResultCode.ADMIN_PAGE_UNREACHABLE,
            ):
                assert reason is None or (
                    reason is UnreachableReason.BAD_STATUS and http_status is None
                ), label
            elif code is ResultCode.NOT_CONFIGURED:
                assert check not in (CheckName.EMBEDDING, CheckName.ADMIN_PAGE), label
            else:
                assert code in (ResultCode.MIGRATION_BEHIND, ResultCode.MIGRATION_UNKNOWN), label
                assert applied is None, label
            continue
        assert sentence.strip(), label
        assert "<" not in sentence, label
        assert "{" not in sentence, label
        assert "None" not in sentence, label


@pytest.mark.parametrize(
    "host",
    ["postgres", "db.example.com", "10.0.0.5", "::1", "fe80::1%eth0", "db_1", "데이터베이스"],
)
def test_호스트_이름과_주소로_읽히는_글은_그대로_싣는다(host: str) -> None:
    assert reportable_host(host, url=f"postgresql://rag:pw@{host}/rag") == host


@pytest.mark.parametrize(
    "host", ["ss@db", "user:pw@db", "db/rag", "db?x=1", "db#frag", "a b", "db\n", " "]
)
def test_사용자_이름이나_비밀번호가_섞였을_수_있는_호스트는_빈_글자로_닫는다(host: str) -> None:
    assert reportable_host(host, url="postgresql://rag:pw@db/rag") == ""


@pytest.mark.parametrize(
    "url",
    [
        "postgresql://rag:pa@ss/x@db/rag",
        "postgresql://rag:pa@ss@db/rag",
        "postgresql://rag:p@a@s@db/rag",
        "postgresql://rag:p@ss?x@db/rag",
        "postgresql://rag:p@ss#x@db/rag",
        "postgresql+psycopg://rag:pa?ss@SECRET/x@db/rag",
        "postgresql://rag:pw@db/rag?options=-c%20x@y",
    ],
)
def test_주소_어디든_인코딩하지_않은_골뱅이가_둘_이상이면_멀쩡해_보여도_비운다(url: str) -> None:
    assert reportable_host("ss", url=url) == ""


@pytest.mark.parametrize(
    "url",
    [
        "postgresql://rag:pa%40ss@db/rag",
        "postgresql://rag:pw@db/rag?options=-c%20x",
        "postgresql://db/rag",
    ],
)
def test_골뱅이가_하나이거나_인코딩했으면_호스트를_싣는다(url: str) -> None:
    assert reportable_host("db", url=url) == "db"


@pytest.mark.parametrize(
    ("url", "host"),
    [
        ("http://rag:123/abc@db:80", "rag"),
        ("http://secret:99/x@db", "secret"),
        ("http://rag:12345/pa@ss", "rag"),
        ("http://rag:pw?x@db:80", "rag"),
        ("http://rag:pw#x@db:80", "rag"),
    ],
)
def test_골뱅이_하나가_권한부_뒤의_경로나_질의에_있으면_앞쪽을_호스트로_읽어도_비운다(
    url: str, host: str
) -> None:
    """`/`나 `?`에서 권한부를 끊어 읽는 쪽은 비밀번호의 앞부분을 호스트로 읽는다."""
    assert reportable_host(host, url=url) == "", f"실린 호스트: {host}"


def test_호스트가_비면_문장에서_주소_괄호를_뺀다() -> None:
    sentence = cause_sentence(
        ResultCode.DATABASE_UNREACHABLE,
        host=reportable_host("ss@db", url="postgresql://rag:pa@ss@db/rag"),
        port=5432,
        reason=UnreachableReason.NAME_NOT_FOUND,
    )

    assert "ss" not in sentence
    assert "@" not in sentence
    assert sentence.startswith("데이터베이스에 연결하지 못했습니다(이름을 찾지 못함).")


# ---------------------------------------------------------------- 마이그레이션 점검(티켓 06)

CHAIN = ["aa11", "bb22", "cc33"]


def test_마이그레이션_점검의_이름과_화면_이름과_결과_코드의_글자() -> None:
    assert CheckName.MIGRATION.value == "migration"
    assert CHECK_SCREEN_NAMES[CheckName.MIGRATION] == "마이그레이션"
    assert {
        ResultCode.BLOCKED_BY_DATABASE.value,
        ResultCode.BLOCKED_BY_MIGRATION.value,
        ResultCode.MIGRATION_NOT_RUN.value,
        ResultCode.MIGRATION_BEHIND.value,
        ResultCode.MIGRATION_UNKNOWN.value,
    } == {
        "blocked_by_database",
        "blocked_by_migration",
        "migration_not_run",
        "migration_behind",
        "migration_unknown",
    }


def test_데이터베이스를_읽는_일의_한도는_5초다() -> None:
    assert DATABASE_READ_LIMIT_SECONDS == 5.0


def test_모양_번호가_사슬의_끝과_같으면_정상이다() -> None:
    assert judge_migration("cc33", CHAIN) is ResultCode.OK


def test_번호가_없으면_마이그레이션이_돌지_않은_것이다() -> None:
    assert judge_migration(None, CHAIN) is ResultCode.MIGRATION_NOT_RUN


@pytest.mark.parametrize("applied", ["aa11", "bb22"])
def test_사슬_안의_옛_번호는_뒤처진_것이다(applied: str) -> None:
    assert judge_migration(applied, CHAIN) is ResultCode.MIGRATION_BEHIND


@pytest.mark.parametrize("applied", ["zz99", "", "CC33", "cc33 "])
def test_사슬에_없는_번호는_모르는_번호다(applied: str) -> None:
    assert judge_migration(applied, CHAIN) is ResultCode.MIGRATION_UNKNOWN


def test_사슬이_하나뿐이어도_끝과_같으면_정상이다() -> None:
    assert judge_migration("aa11", ["aa11"]) is ResultCode.OK


def test_마이그레이션이_돌지_않은_문장은_준비_명령을_다시_돌리라고_알린다() -> None:
    assert cause_sentence(ResultCode.MIGRATION_NOT_RUN) == (
        "데이터베이스에 마이그레이션이 적용되지 않았습니다."
        " `docker compose up -d --wait`로 다시 띄워 준비 명령(migrate)이 돌게 하고,"
        " 실패하면 `docker compose logs migrate`를 보세요."
    )


def test_뒤처진_문장은_적용된_번호와_기대하는_번호를_든다() -> None:
    assert cause_sentence(ResultCode.MIGRATION_BEHIND, applied="aa11", expected="cc33") == (
        "데이터베이스가 이 릴리스가 기대하는 것보다 옛 모양입니다"
        "(적용된 번호 aa11, 기대하는 번호 cc33)."
        " `docker compose logs migrate`로 준비 명령(migrate)이 끝났는지 보세요."
    )


def test_모르는_번호의_문장은_적용된_번호와_되돌리기_안내를_든다() -> None:
    assert cause_sentence(ResultCode.MIGRATION_UNKNOWN, applied="zz99", expected="cc33") == (
        "데이터베이스에 이 릴리스가 모르는 마이그레이션(zz99)이 적용돼 있습니다."
        " 더 새 릴리스가 쓰던 데이터베이스에 옛 릴리스를 띄웠을 수 있습니다."
        " 설치 안내의 '되돌리기'를 보세요."
    )


def test_데이터베이스와_마이그레이션이_막은_문장() -> None:
    assert cause_sentence(ResultCode.BLOCKED_BY_DATABASE) == (
        "데이터베이스에 연결하지 못해 확인하지 못했습니다."
    )
    assert cause_sentence(ResultCode.BLOCKED_BY_MIGRATION) == (
        "마이그레이션이 정상으로 확인되지 않아 확인하지 못했습니다."
    )


def test_데이터베이스를_읽는_일의_한도가_차면_5초와_로그_안내를_든다() -> None:
    assert database_read_timed_out_sentence() == (
        "데이터베이스가 5초 안에 답하지 않아 확인하지 못했습니다."
        " `docker compose logs --tail 200 postgres`를 보세요."
    )


def test_읽는_일의_한도_문장은_생성_전체의_한도_문장과_다르다() -> None:
    for via in DiagBundleVia:
        assert database_read_timed_out_sentence() != cause_sentence(ResultCode.TIMED_OUT, via=via)


def test_모양_번호가_필요한_문장은_번호가_없으면_짓지_않는다() -> None:
    with pytest.raises(ValueError, match="적용된 번호"):
        cause_sentence(ResultCode.MIGRATION_BEHIND, expected="cc33")
    with pytest.raises(ValueError, match="적용된 번호"):
        cause_sentence(ResultCode.MIGRATION_UNKNOWN)


def test_모든_결과_코드는_점검의_상태가_있다() -> None:
    assert {code: status_of(code) for code in ResultCode} == {
        ResultCode.OK: CheckStatus.OK,
        ResultCode.TIMED_OUT: CheckStatus.UNCHECKED,
        ResultCode.INTERNAL_ERROR: CheckStatus.UNCHECKED,
        ResultCode.BLOCKED_BY_DATABASE: CheckStatus.UNCHECKED,
        ResultCode.BLOCKED_BY_MIGRATION: CheckStatus.UNCHECKED,
        ResultCode.DATABASE_UNREACHABLE: CheckStatus.PROBLEM,
        ResultCode.MIGRATION_NOT_RUN: CheckStatus.PROBLEM,
        ResultCode.MIGRATION_BEHIND: CheckStatus.PROBLEM,
        ResultCode.MIGRATION_UNKNOWN: CheckStatus.PROBLEM,
        ResultCode.SOURCE_UNREADABLE: CheckStatus.PROBLEM,
        ResultCode.SOURCE_PATH_REJECTED: CheckStatus.PROBLEM,
        ResultCode.CONNECTOR_UNAVAILABLE: CheckStatus.PROBLEM,
        ResultCode.CONNECTOR_ERROR: CheckStatus.PROBLEM,
        ResultCode.SOURCE_SYNC_UNREADABLE: CheckStatus.PROBLEM,
        ResultCode.NO_CURRENT_VERSION: CheckStatus.PROBLEM,
        ResultCode.REINDEX_NEEDED: CheckStatus.PROBLEM,
        ResultCode.NO_DOCUMENTS: CheckStatus.PROBLEM,
        ResultCode.NOT_CONFIGURED: CheckStatus.UNCHECKED,
        ResultCode.UNUSED: CheckStatus.UNUSED,
        ResultCode.EMBEDDING_UNREACHABLE: CheckStatus.PROBLEM,
        ResultCode.RERANKER_UNREACHABLE: CheckStatus.PROBLEM,
        ResultCode.ADMIN_PAGE_UNREACHABLE: CheckStatus.PROBLEM,
        ResultCode.QDRANT_UNREACHABLE: CheckStatus.PROBLEM,
        ResultCode.QDRANT_BAD_KEY: CheckStatus.PROBLEM,
        ResultCode.QDRANT_NO_SPACE: CheckStatus.PROBLEM,
        ResultCode.QDRANT_REJECTED: CheckStatus.PROBLEM,
        ResultCode.SEARCH_COPY_NOT_READY: CheckStatus.PROBLEM,
    }


# ------------------------------------------------ 제품의 표를 읽어도 되는지(티켓 06)


def _result(name: CheckName, code: ResultCode) -> CheckResult:
    return CheckResult(
        name=name, status=status_of(code), code=code, message=cause_sentence(code), details={}
    )


def test_데이터베이스와_마이그레이션이_모두_정상이면_표를_읽어도_된다() -> None:
    database = _result(CheckName.DATABASE, ResultCode.OK)
    migration = _result(CheckName.MIGRATION, ResultCode.OK)

    assert table_read_block(database, migration) is None


@pytest.mark.parametrize("code", [ResultCode.DATABASE_UNREACHABLE, ResultCode.TIMED_OUT])
def test_데이터베이스_연결이_정상이_아니면_데이터베이스가_막는다(code: ResultCode) -> None:
    database = CheckResult(
        name=CheckName.DATABASE,
        status=status_of(code),
        code=code,
        message="문제",
        details={},
    )
    migration = _result(CheckName.MIGRATION, ResultCode.BLOCKED_BY_DATABASE)

    assert table_read_block(database, migration) is ResultCode.BLOCKED_BY_DATABASE


@pytest.mark.parametrize(
    "code",
    [
        ResultCode.MIGRATION_NOT_RUN,
        ResultCode.MIGRATION_BEHIND,
        ResultCode.MIGRATION_UNKNOWN,
        ResultCode.TIMED_OUT,
        ResultCode.INTERNAL_ERROR,
    ],
)
def test_마이그레이션이_문제이거나_확인하지_못했으면_마이그레이션이_막는다(
    code: ResultCode,
) -> None:
    database = _result(CheckName.DATABASE, ResultCode.OK)
    migration = CheckResult(
        name=CheckName.MIGRATION, status=status_of(code), code=code, message="문제", details={}
    )

    assert table_read_block(database, migration) is ResultCode.BLOCKED_BY_MIGRATION


# ------------------------------------------------ 대상이 여럿일 때의 문장 규칙(티켓 06)


@pytest.mark.parametrize(
    ("names", "expected"),
    [
        (["a"], "a"),
        (["b", "a"], "a, b"),
        (["c", "a", "b"], "a, b, c"),
        (["e", "c", "a", "d", "b"], "a, b, c 외 2개"),
        (["d", "c", "b", "a"], "a, b, c 외 1개"),
        (["나", "가", "다", "라"], "가, 나, 다 외 1개"),
    ],
)
def test_이름은_이름_차례로_셋까지_잇고_더_있으면_외_N개를_붙인다(
    names: list[str], expected: str
) -> None:
    assert name_list(names) == expected


def test_받은_이름의_차례를_바꾸지_않고_같은_문장을_낸다() -> None:
    names = ["z", "y", "x", "w"]

    assert name_list(names) == name_list(list(reversed(names)))
    assert names == ["z", "y", "x", "w"]


@pytest.mark.parametrize(
    ("addresses", "expected"),
    [
        ([("emb", 80)], "emb:80"),
        ([("emb", 80), ("emb2", 81)], "emb:80 외 1곳"),
        ([("emb", 80), ("a", 1), ("b", 2), ("c", 3)], "emb:80 외 3곳"),
    ],
)
def test_주소는_첫_주소_하나만_들고_더_있으면_외_N곳을_붙인다(
    addresses: list[tuple[str, int]], expected: str
) -> None:
    assert address_list(addresses) == expected


@pytest.mark.parametrize(
    ("count", "expected"),
    [
        (0, "원천 a의 폴더를 읽을 수 없습니다."),
        (1, "원천 a의 폴더를 읽을 수 없습니다. 다른 문제가 있는 것이 1개 더 있습니다."),
        (4, "원천 a의 폴더를 읽을 수 없습니다. 다른 문제가 있는 것이 4개 더 있습니다."),
    ],
)
def test_다른_코드의_대상이_있으면_문장_끝에_개수를_붙인다(count: int, expected: str) -> None:
    assert append_other_problems("원천 a의 폴더를 읽을 수 없습니다.", count) == expected


def test_다른_코드의_대상_수가_음수이면_문장을_짓지_않는다() -> None:
    with pytest.raises(ValueError, match="음수"):
        append_other_problems("문장.", -1)


def test_빈_이름_목록이나_주소_목록은_문장을_짓지_않는다() -> None:
    with pytest.raises(ValueError, match="대상"):
        name_list([])
    with pytest.raises(ValueError, match="대상"):
        address_list([])


# ------------------------------------------------ 색인 점검의 이름과 코드와 문장(티켓 07)


def test_색인_점검의_이름과_화면_이름과_결과_코드의_글자() -> None:
    assert CheckName.INDEX.value == "index"
    assert CHECK_SCREEN_NAMES[CheckName.INDEX] == "색인"
    assert {code.value for code in _INDEX_CODES} == {
        "no_current_version",
        "search_copy_not_ready",
        "reindex_needed",
        "no_documents",
    }


def test_점검의_차례는_연결_마이그레이션_Qdrant_색인_임베딩_리랭커_원천_폴더_관리자_페이지다() -> (
    None
):
    assert [name.value for name in CheckName] == [
        "database",
        "migration",
        "qdrant",
        "index",
        "embedding",
        "reranker",
        "sources",
        "admin_page",
    ]


def test_현재_버전이_없는_문장은_이름과_재색인_안내를_든다() -> None:
    sentence = cause_sentence(ResultCode.NO_CURRENT_VERSION, knowledge_bases=["default"])

    assert sentence == (
        "default 지식베이스에 검색이 찾아볼 색인 버전이 없습니다. 대시보드에서 재색인을 시작하세요."
    )


def test_다시_색인해야_하는_문장은_까닭의_말을_쉼표로_잇고_시작_버튼을_알린다() -> None:
    sentence = cause_sentence(
        ResultCode.REINDEX_NEEDED,
        knowledge_bases=["default"],
        reindex_reasons=[ReindexReason.EMBEDDING_CHANGED, ReindexReason.SCHEMA_CHANGED],
    )

    assert sentence == (
        "default 지식베이스를 다시 색인해야 합니다(embedding_changed, schema_changed)."
        " 대시보드에서 '재색인 시작'을 누르세요."
    )


def test_문서가_없는_문장은_이름_없이_올리거나_동기화하라고_알린다() -> None:
    expected = "설치에 문서가 하나도 없습니다. 문서를 올리거나 원천을 동기화하세요."

    assert cause_sentence(ResultCode.NO_DOCUMENTS) == expected
    assert cause_sentence(ResultCode.NO_DOCUMENTS, knowledge_bases=["default", "a"]) == expected
    # 다른 코드가 하나라도 있으면 `no_documents`가 점검의 코드가 되지 않아 "더 있다"는 말을 붙이지
    # 않는다.
    assert cause_sentence(ResultCode.NO_DOCUMENTS, other_knowledge_bases=2) == expected


def test_지식베이스가_여럿이면_이름_차례로_셋까지_들고_더_있으면_외_N개를_붙인다() -> None:
    sentence = cause_sentence(
        ResultCode.NO_CURRENT_VERSION, knowledge_bases=["d", "b", "e", "a", "c"]
    )

    assert sentence.startswith("a, b, c 외 2개 지식베이스에 검색이 찾아볼 색인 버전이 없습니다.")


def test_다른_코드의_지식베이스가_더_있으면_문장_끝에_그_수를_붙인다() -> None:
    sentence = cause_sentence(
        ResultCode.NO_CURRENT_VERSION, knowledge_bases=["a"], other_knowledge_bases=2
    )

    assert sentence == (
        "a 지식베이스에 검색이 찾아볼 색인 버전이 없습니다."
        " 대시보드에서 재색인을 시작하세요. 다른 문제가 있는 것이 2개 더 있습니다."
    )


def test_색인_문장은_대상_지식베이스가_없으면_짓지_않는다() -> None:
    # `no_documents`는 설치 전체의 코드라 이름이 없어도 짓는다.
    for code in (ResultCode.NO_CURRENT_VERSION, ResultCode.REINDEX_NEEDED):
        with pytest.raises(ValueError, match="대상"):
            cause_sentence(code, knowledge_bases=[])


def test_재색인_까닭은_준비_명령과_같은_글로_쉼표와_빈칸으로_잇는다() -> None:
    assert reindex_reasons_text([]) == ""
    assert reindex_reasons_text([ReindexReason.NO_CURRENT_VERSION]) == "no_current_version"
    assert (
        reindex_reasons_text([ReindexReason.EMBEDDING_CHANGED, ReindexReason.CHUNKER_CHANGED])
        == "embedding_changed, chunker_changed"
    )


# ------------------------------------------------ 임베딩 서버와 리랭커 점검(티켓 08)

EMBEDDING_FOLDER_HINT = (
    "모델 폴더 models/embedding/이 비어 임베딩 서버가 다시 뜨기를 되풀이하는지 먼저 보세요."
)


def test_임베딩_서버와_리랭커_점검의_이름과_화면_이름과_결과_코드의_글자() -> None:
    assert CheckName.EMBEDDING.value == "embedding"
    assert CheckName.RERANKER.value == "reranker"
    assert CHECK_SCREEN_NAMES[CheckName.EMBEDDING] == "임베딩 서버"
    assert CHECK_SCREEN_NAMES[CheckName.RERANKER] == "리랭커"
    assert {
        ResultCode.EMBEDDING_UNREACHABLE.value,
        ResultCode.RERANKER_UNREACHABLE.value,
        ResultCode.NOT_CONFIGURED.value,
        ResultCode.UNUSED.value,
    } == {"embedding_unreachable", "reranker_unreachable", "not_configured", "unused"}


@pytest.mark.parametrize(
    ("reason", "word"),
    [
        (UnreachableReason.NAME_NOT_FOUND, "이름을 찾지 못함"),
        (UnreachableReason.REFUSED, "연결 거부"),
    ],
)
def test_임베딩_서버에_이름을_찾지_못하거나_연결을_거부당하면_모델_폴더를_첫_후보로_든다(
    reason: UnreachableReason, word: str
) -> None:
    sentence = cause_sentence(
        ResultCode.EMBEDDING_UNREACHABLE, reason=reason, addresses=[("embedding", 80)]
    )

    assert sentence == (
        f"임베딩 서버(embedding:80)에 닿지 못했습니다({word}). {EMBEDDING_FOLDER_HINT}"
    )


def test_임베딩_서버가_5초_안에_답하지_않으면_시간_초과의_문장이다() -> None:
    sentence = cause_sentence(
        ResultCode.EMBEDDING_UNREACHABLE,
        reason=UnreachableReason.TIMEOUT,
        addresses=[("embedding", 80)],
    )

    assert sentence == (
        "임베딩 서버(embedding:80)가 5초 안에 답하지 않았습니다(시간 초과)."
        " 임베딩 서버가 멈췄거나 일이 밀려 있을 수 있습니다."
        " `docker compose logs --tail 200 embedding`을 보세요."
    )


def test_임베딩_서버가_200이_아닌_상태로_답하면_그_상태_코드를_든다() -> None:
    sentence = cause_sentence(
        ResultCode.EMBEDDING_UNREACHABLE,
        reason=UnreachableReason.BAD_STATUS,
        addresses=[("embedding", 80)],
        http_status=503,
    )

    assert sentence == (
        "임베딩 서버(embedding:80)가 건강 확인에 503로 답했습니다."
        " 모델을 아직 올리는 중일 수 있습니다. 잠시 뒤 다시 생성해 보세요."
    )


@pytest.mark.parametrize("reason", [UnreachableReason.OTHER, UnreachableReason.REJECTED])
def test_임베딩_서버에_그_밖의_이유로_닿지_못하면_로그를_보라고_알린다(
    reason: UnreachableReason,
) -> None:
    sentence = cause_sentence(
        ResultCode.EMBEDDING_UNREACHABLE, reason=reason, addresses=[("embedding", 80)]
    )

    assert sentence == (
        "임베딩 서버(embedding:80)에 닿지 못했습니다(그 밖의 오류)."
        " `docker compose logs --tail 200 embedding`을 보세요."
    )


@pytest.mark.parametrize("reason", list(UnreachableReason))
def test_리랭커의_문장은_임베딩_서버의_문장에서_이름과_폴더만_바꾼_것이다(
    reason: UnreachableReason,
) -> None:
    addresses = [("host", 80), ("other", 81)]

    embedding = cause_sentence(
        ResultCode.EMBEDDING_UNREACHABLE, reason=reason, addresses=addresses, http_status=503
    )
    reranker = cause_sentence(
        ResultCode.RERANKER_UNREACHABLE, reason=reason, addresses=addresses, http_status=503
    )

    assert reranker == embedding.replace("임베딩 서버", "리랭커").replace("embedding", "reranker")
    assert "임베딩" not in reranker
    assert "embedding" not in reranker


def test_리랭커가_이름을_찾지_못하면_리랭커_모델_폴더를_든다() -> None:
    sentence = cause_sentence(
        ResultCode.RERANKER_UNREACHABLE,
        reason=UnreachableReason.NAME_NOT_FOUND,
        addresses=[("reranker", 80)],
    )

    assert sentence == (
        "리랭커(reranker:80)에 닿지 못했습니다(이름을 찾지 못함)."
        " 모델 폴더 models/reranker/이 비어 리랭커가 다시 뜨기를 되풀이하는지 먼저 보세요."
    )


def test_문제가_있는_주소가_여럿이면_첫_주소_하나를_들고_외_N곳을_붙인다() -> None:
    sentence = cause_sentence(
        ResultCode.EMBEDDING_UNREACHABLE,
        reason=UnreachableReason.REFUSED,
        addresses=[("a", 80), ("b", 81), ("c", 82)],
    )

    assert sentence.startswith("임베딩 서버(a:80 외 2곳)에 닿지 못했습니다(연결 거부).")


def test_첫_주소의_호스트를_읽지_못했으면_주소_괄호를_뺀다() -> None:
    sentence = cause_sentence(
        ResultCode.EMBEDDING_UNREACHABLE,
        reason=UnreachableReason.OTHER,
        addresses=[("", 0), ("b", 81)],
    )

    assert sentence.startswith("임베딩 서버에 닿지 못했습니다(그 밖의 오류).")
    assert ":0" not in sentence


def test_상태_코드가_없으면_건강_확인_응답의_문장을_짓지_않는다() -> None:
    with pytest.raises(ValueError, match="상태 코드"):
        cause_sentence(
            ResultCode.EMBEDDING_UNREACHABLE,
            reason=UnreachableReason.BAD_STATUS,
            addresses=[("embedding", 80)],
        )


def test_닿지_못한_갈래가_없으면_닿지_못했다는_문장을_짓지_않는다() -> None:
    with pytest.raises(ValueError, match="갈래"):
        cause_sentence(ResultCode.EMBEDDING_UNREACHABLE, addresses=[("embedding", 80)])
    with pytest.raises(ValueError, match="갈래"):
        cause_sentence(ResultCode.RERANKER_UNREACHABLE, addresses=[("reranker", 80)])


def test_임베딩_주소를_알_수_없을_때의_문장은_설정_이름을_든다() -> None:
    assert cause_sentence(ResultCode.NOT_CONFIGURED, check=CheckName.EMBEDDING) == (
        "데이터베이스에서 임베딩 서버의 주소를 읽지 못했고"
        " 설정(RAG_DEFAULT_EMBEDDING_URL)에도 없어 확인하지 못했습니다."
    )


def test_어느_점검의_문장인지_모르면_알_수_없음의_문장을_짓지_않는다() -> None:
    with pytest.raises(ValueError, match="점검의 이름"):
        cause_sentence(ResultCode.NOT_CONFIGURED)
    with pytest.raises(ValueError, match="점검의 이름"):
        cause_sentence(ResultCode.NOT_CONFIGURED, check=CheckName.DATABASE)


def test_리랭커를_쓰지_않으면_쓰지_않는다고_적는다() -> None:
    assert cause_sentence(ResultCode.UNUSED) == "리랭커는 쓰지 않습니다."


# ------------------------------------------------ 관리자 페이지 컨테이너 점검(티켓 11)


def test_관리자_페이지_점검의_이름과_화면_이름과_결과_코드의_글자() -> None:
    assert CheckName.ADMIN_PAGE.value == "admin_page"
    assert CHECK_SCREEN_NAMES[CheckName.ADMIN_PAGE] == "관리자 페이지 컨테이너"
    assert ResultCode.ADMIN_PAGE_UNREACHABLE.value == "admin_page_unreachable"


@pytest.mark.parametrize(
    ("reason", "word"),
    [
        (UnreachableReason.NAME_NOT_FOUND, "이름을 찾지 못함"),
        (UnreachableReason.REFUSED, "연결 거부"),
        (UnreachableReason.TIMEOUT, "시간 초과"),
        (UnreachableReason.OTHER, "그 밖의 오류"),
    ],
)
def test_관리자_페이지에_닿지_못한_문장은_호스트와_포트와_갈래의_말과_컨테이너_확인을_든다(
    reason: UnreachableReason, word: str
) -> None:
    sentence = cause_sentence(
        ResultCode.ADMIN_PAGE_UNREACHABLE, host="admin", port=3000, reason=reason
    )

    assert sentence == (
        f"관리자 페이지(admin:3000)에 닿지 못했습니다({word})."
        " `docker compose ps`로 admin 컨테이너가 떠 있는지 보세요."
    )


def test_관리자_페이지가_200이_아닌_상태로_답하면_그_상태_코드와_로그_안내를_든다() -> None:
    sentence = cause_sentence(
        ResultCode.ADMIN_PAGE_UNREACHABLE,
        host="admin",
        port=3000,
        reason=UnreachableReason.BAD_STATUS,
        http_status=502,
    )

    assert sentence == (
        "관리자 페이지(admin:3000)가 로그인 화면에 502로 답했습니다."
        " `docker compose logs --tail 200 admin`을 보세요."
    )


def test_관리자_페이지의_호스트를_읽지_못했으면_주소_괄호를_뺀다() -> None:
    sentence = cause_sentence(ResultCode.ADMIN_PAGE_UNREACHABLE, reason=UnreachableReason.OTHER)

    assert sentence.startswith("관리자 페이지에 닿지 못했습니다(그 밖의 오류).")


def test_관리자_페이지_문장은_갈래와_상태_코드가_없으면_짓지_않는다() -> None:
    with pytest.raises(ValueError, match="갈래"):
        cause_sentence(ResultCode.ADMIN_PAGE_UNREACHABLE, host="admin", port=3000)
    with pytest.raises(ValueError, match="상태 코드"):
        cause_sentence(
            ResultCode.ADMIN_PAGE_UNREACHABLE,
            host="admin",
            port=3000,
            reason=UnreachableReason.BAD_STATUS,
        )


def test_관리자_페이지_주소를_알_수_없을_때의_문장은_설정_이름을_든다() -> None:
    assert cause_sentence(ResultCode.NOT_CONFIGURED, check=CheckName.ADMIN_PAGE) == (
        "설정에 관리자 페이지의 주소(RAG_ADMIN_PAGE_URL)가 없어 확인하지 못했습니다."
    )


def test_결과_코드의_닫힌_목록은_명세의_표와_같은_스물일곱이다() -> None:
    assert {code.value for code in ResultCode} == {
        "ok",
        "unused",
        "blocked_by_database",
        "blocked_by_migration",
        "timed_out",
        "not_configured",
        "internal_error",
        "database_unreachable",
        "migration_not_run",
        "migration_behind",
        "migration_unknown",
        "no_current_version",
        "reindex_needed",
        "no_documents",
        "embedding_unreachable",
        "reranker_unreachable",
        "source_unreadable",
        "source_path_rejected",
        "connector_unavailable",
        "connector_error",
        "source_sync_unreadable",
        "admin_page_unreachable",
        "qdrant_unreachable",
        "qdrant_bad_key",
        "qdrant_no_space",
        "qdrant_rejected",
        "search_copy_not_ready",
    }
    assert len(ResultCode) == 27
