"""진단 묶음 점검의 이름과 상태와 결과 코드, 원인 문장의 표(diag-bundle 명세 "점검과 결과 코드",
"원인 문장").

표는 이 모듈 한 자리에 둔다. 점검을 짓는 티켓이 자기 점검의 줄을 채운다. 지금은 모든 점검에 드는
줄(`ok`, 생성 전체의 한도가 찼을 때의 `timed_out`, `internal_error`), 데이터베이스 연결의 줄
(`database_unreachable`), 마이그레이션의 줄(`migration_not_run`, `migration_behind`,
`migration_unknown`), Qdrant 연결의 줄(`qdrant_unreachable`, `qdrant_bad_key`, `qdrant_no_space`,
`qdrant_rejected`), 색인의 줄(`no_current_version`, `search_copy_not_ready`, `reindex_needed`,
`no_documents`), 임베딩
서버와 리랭커의 줄(`embedding_unreachable`, `reranker_unreachable`, `not_configured`, `unused`),
원천 폴더의 줄(`source_unreadable`, `source_path_rejected`, `connector_unavailable`,
`connector_error`, `source_sync_unreadable`), 관리자 페이지 컨테이너의
줄(`admin_page_unreachable`)과 앞 점검이 막았을 때의 줄(`blocked_by_database`,
`blocked_by_migration`)이 있다. 결과 코드는 관리 API의 오류 코드와 따로 둔 닫힌 목록이다. 같은 뜻의
오류 코드가 이미 있으면 글자만 같게 쓴다.

원인 문장은 서버가 짓고 화면은 받은 문장을 그대로 보인다. 문장에 넣는 값은 호스트와 포트, 갈래의
말, 한도의 초, HTTP 상태 코드, 마이그레이션 번호(데이터베이스에 적힌 값 그대로이고 모양은 거르지
않는다), 재색인 까닭(닫힌 목록의 코드)과 문제가 있는 대상의 이름과 주소(원천의 이름처럼 문장이
대상을 가리킬 때 들고, 여럿이면 점검이 "외 N곳"이나 "외 N개"로 줄인다)다. 폴더 경로, 접속 주소의
다른 부분, 예외의 글은 넣지 않는다(원칙 V).
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Final, assert_never

from rag_engine.domain.diag_bundles import DiagBundleVia
from rag_engine.domain.entities import JsonValue, ReindexReason, reindex_reasons_text
from rag_engine.domain.service_reach import REACH_LIMIT_SECONDS, UnreachableReason

# 생성 전체의 한도(초). 화면은 서버가 20초 안에 끝내고, 명령은 300초까지 기다린다(명세 "점검의
# 한도").
SCREEN_TOTAL_LIMIT_SECONDS: Final = 20.0
COMMAND_TOTAL_LIMIT_SECONDS: Final = 300.0
# 데이터베이스를 읽는 일은 읽기 하나마다의 한도(초)다. 연결은 받는데 제품의 표를 읽는 질의에
# 답하지 않는 설치에서, 명령이 그 질의 하나를 300초 동안 기다리지 않게 한다(명세 "점검의 한도").
DATABASE_READ_LIMIT_SECONDS: Final = 5.0


def total_limit_seconds(via: DiagBundleVia) -> float:
    """만든 길마다 정해 둔 생성 전체의 한도(초)."""
    if via is DiagBundleVia.SCREEN:
        return SCREEN_TOTAL_LIMIT_SECONDS
    return COMMAND_TOTAL_LIMIT_SECONDS


class CheckName(StrEnum):
    """점검의 이름. 묶음의 `name` 값이다. 점검을 짓는 티켓이 자기 이름을 더한다."""

    DATABASE = "database"
    MIGRATION = "migration"
    QDRANT = "qdrant"
    INDEX = "index"
    EMBEDDING = "embedding"
    RERANKER = "reranker"
    SOURCES = "sources"
    ADMIN_PAGE = "admin_page"


class CheckStatus(StrEnum):
    """점검 하나의 상태. 묶음의 `status` 값이다."""

    OK = "ok"
    PROBLEM = "problem"
    UNCHECKED = "unchecked"
    UNUSED = "unused"


class ResultCode(StrEnum):
    """결과 코드의 닫힌 목록. 묶음의 `code` 값이다. 점검을 짓는 티켓이 자기 코드를 더하고 같은
    자리에서 `cause_sentence`에 문장을 채운다."""

    OK = "ok"
    TIMED_OUT = "timed_out"
    INTERNAL_ERROR = "internal_error"
    DATABASE_UNREACHABLE = "database_unreachable"
    BLOCKED_BY_DATABASE = "blocked_by_database"
    BLOCKED_BY_MIGRATION = "blocked_by_migration"
    MIGRATION_NOT_RUN = "migration_not_run"
    MIGRATION_BEHIND = "migration_behind"
    MIGRATION_UNKNOWN = "migration_unknown"
    SOURCE_UNREADABLE = "source_unreadable"
    SOURCE_PATH_REJECTED = "source_path_rejected"
    CONNECTOR_UNAVAILABLE = "connector_unavailable"
    CONNECTOR_ERROR = "connector_error"
    SOURCE_SYNC_UNREADABLE = "source_sync_unreadable"
    NO_CURRENT_VERSION = "no_current_version"
    REINDEX_NEEDED = "reindex_needed"
    NO_DOCUMENTS = "no_documents"
    NOT_CONFIGURED = "not_configured"
    UNUSED = "unused"
    EMBEDDING_UNREACHABLE = "embedding_unreachable"
    RERANKER_UNREACHABLE = "reranker_unreachable"
    ADMIN_PAGE_UNREACHABLE = "admin_page_unreachable"
    QDRANT_UNREACHABLE = "qdrant_unreachable"
    QDRANT_BAD_KEY = "qdrant_bad_key"
    QDRANT_NO_SPACE = "qdrant_no_space"
    QDRANT_REJECTED = "qdrant_rejected"
    SEARCH_COPY_NOT_READY = "search_copy_not_ready"


# 결과 코드가 정하는 점검의 상태(명세 "점검과 결과 코드"의 표).
_CODE_STATUS: Final = {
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


def status_of(code: ResultCode) -> CheckStatus:
    """결과 코드가 정하는 점검의 상태."""
    return _CODE_STATUS[code]


# 터미널과 화면이 점검의 상태를 부르는 말.
STATUS_WORDS: Final = {
    CheckStatus.OK: "정상",
    CheckStatus.PROBLEM: "문제",
    CheckStatus.UNCHECKED: "확인 못 함",
    CheckStatus.UNUSED: "쓰지 않음",
}

# 점검의 화면 이름. 터미널의 줄(`[문제] 데이터베이스 연결: …`)이 쓴다.
CHECK_SCREEN_NAMES: Final = {
    CheckName.DATABASE: "데이터베이스 연결",
    CheckName.MIGRATION: "마이그레이션",
    CheckName.QDRANT: "Qdrant 연결",
    CheckName.INDEX: "색인",
    CheckName.EMBEDDING: "임베딩 서버",
    CheckName.RERANKER: "리랭커",
    CheckName.SOURCES: "원천 폴더",
    CheckName.ADMIN_PAGE: "관리자 페이지 컨테이너",
}

# 닿지 못한 갈래를 사람이 읽게 부르는 말(명세 "원인 문장"). `bad_status`는 HTTP 점검만 내므로
# 임베딩 서버와 리랭커의 문장이 따로 다룬다. 데이터베이스에는 없는 갈래라 "그 밖의 오류"로 둔다.
_REASON_WORDS: Final = {
    UnreachableReason.NAME_NOT_FOUND: "이름을 찾지 못함",
    UnreachableReason.REFUSED: "연결 거부",
    UnreachableReason.TIMEOUT: "시간 초과",
    UnreachableReason.OTHER: "그 밖의 오류",
}
_OTHER_WORD: Final = _REASON_WORDS[UnreachableReason.OTHER]
_HOST_PATTERN: Final = re.compile(r"[\w.:%-]+")


@dataclass(frozen=True, slots=True)
class CheckResult:
    """점검 하나의 결과. `message`는 원인 문장이고 `details`는 그 점검이 본 사실이다."""

    name: CheckName
    status: CheckStatus
    code: ResultCode
    message: str
    details: Mapping[str, JsonValue]


def reportable_host(host: str, *, url: str) -> str:
    """묶음과 문장에 실어도 되는 호스트. 호스트 이름과 주소에 쓰는 글자(글자와 숫자, `.`, `-`, `:`,
    `%`, `_`)만 있으면 그대로 내고, 아니면 빈 글자다. 인코딩하지 않은 `@`가 든 비밀번호
    (`rag:pa@ss@db`)는 주소를 읽는 쪽이 비밀번호의 뒷부분(`ss@db`)을 호스트로 내므로, 사용자 이름과
    비밀번호가 호스트 자리에 새지 않게 닫는다(원칙 V). 글자만 보면 `rag:pa@ss/x@db`나
    `rag:pa@ss?x@db`처럼 `/`나 `?`가 비밀번호 안에 있어 뒷부분이 `ss`라는 멀쩡한 호스트로 읽히는
    꼴을 거르지 못한다. 어디서 끊어 읽는지는 읽는 쪽마다 달라 주소에서 따로 가를 수 없으므로,
    주소 전체에 `@`가 둘 이상이면 호스트를 읽을 수 없다고 보고 비운다. `@`가 하나여도 첫 `/`,
    `?`, `#` 뒤에 있으면(`rag:123/abc@db:80`은 `/`에서 끊어 `rag`를 호스트로, `123`을 포트로
    읽는 쪽이 있다) 같은 까닭으로 비운다. 경로나 질의에 `@`가 든 멀쩡한 주소도 비우는 쪽으로
    틀리고(호스트 칸만 비고 점검은 그대로다), 인코딩한 `%40`은 `@`로 세지 않는다."""
    after_scheme = url.split("://", 1)[-1]
    ends = [after_scheme.find(mark) for mark in "/?#"]
    authority_end = min((end for end in ends if end >= 0), default=len(after_scheme))
    if url.count("@") > 1 or "@" in after_scheme[authority_end:]:
        return ""
    return host if _HOST_PATTERN.fullmatch(host) else ""


def _address(host: str, port: int) -> str:
    """문장에 넣는 `(호스트:포트)`. 호스트를 읽지 못했으면 괄호째 뺀다."""
    return f"({host}:{port})" if host else ""


def _timed_out_sentence(via: DiagBundleVia) -> str:
    if via is DiagBundleVia.SCREEN:
        seconds = int(SCREEN_TOTAL_LIMIT_SECONDS)
        return (
            f"정해 둔 시간({seconds}초) 안에 끝나지 않아 확인하지 못했습니다."
            " 서버에서 명령으로 생성하면 더 오래 기다립니다."
        )
    seconds = int(COMMAND_TOTAL_LIMIT_SECONDS)
    return f"정해 둔 시간({seconds}초) 안에 끝나지 않아 확인하지 못했습니다."


def _database_sentence(host: str, port: int, reason: UnreachableReason) -> str:
    where = _address(host, port)
    if reason is UnreachableReason.REJECTED:
        return (
            f"데이터베이스{where}가 접속을 받지 않았습니다(접속 거절)."
            " 비밀번호가 다르거나 데이터베이스가 아직 뜨는 중일 수 있습니다."
            " `docker compose logs --tail 200 postgres`를 보세요."
        )
    word = _REASON_WORDS.get(reason, _OTHER_WORD)
    return (
        f"데이터베이스{where}에 연결하지 못했습니다({word})."
        " `docker compose ps`로 postgres 컨테이너가 떠 있는지 보세요."
    )


def database_read_timed_out_sentence() -> str:
    """데이터베이스를 읽는 일이 읽기 하나의 한도를 넘겼을 때의 원인 문장. 생성 전체의 한도가
    찬 `timed_out`(`cause_sentence`)과 코드는 같고 문장이 달라 따로 낸다."""
    seconds = int(DATABASE_READ_LIMIT_SECONDS)
    return (
        f"데이터베이스가 {seconds}초 안에 답하지 않아 확인하지 못했습니다."
        " `docker compose logs --tail 200 postgres`를 보세요."
    )


def _migration_sentence(code: ResultCode, applied: str | None, expected: str) -> str:
    if code is ResultCode.MIGRATION_NOT_RUN:
        return (
            "데이터베이스에 마이그레이션이 적용되지 않았습니다."
            " `docker compose up -d --wait`로 다시 띄워 준비 명령(migrate)이 돌게 하고,"
            " 실패하면 `docker compose logs migrate`를 보세요."
        )
    if applied is None:
        raise ValueError(f"{code.value}의 문장은 적용된 번호가 있어야 짓는다")
    if code is ResultCode.MIGRATION_BEHIND:
        return (
            "데이터베이스가 이 릴리스가 기대하는 것보다 옛 모양입니다"
            f"(적용된 번호 {applied}, 기대하는 번호 {expected})."
            " `docker compose logs migrate`로 준비 명령(migrate)이 끝났는지 보세요."
        )
    return (
        f"데이터베이스에 이 릴리스가 모르는 마이그레이션({applied})이 적용돼 있습니다."
        " 더 새 릴리스가 쓰던 데이터베이스에 옛 릴리스를 띄웠을 수 있습니다."
        " 설치 안내의 '되돌리기'를 보세요."
    )


def _source_sentence(code: ResultCode, sources: Sequence[str]) -> str:
    """원천 폴더 점검의 문장. 문장에 드는 것은 원천의 이름뿐이고 폴더 경로는 넣지 않는다."""
    if not sources:
        raise ValueError(f"{code.value}의 문장은 원천의 이름이 있어야 짓는다")
    names = name_list(sources)
    if code is ResultCode.SOURCE_UNREADABLE:
        return (
            f"원천 {names}의 폴더를 읽을 수 없습니다. 공유 폴더가 서버와 작업자에 붙었는지 보세요."
        )
    if code is ResultCode.SOURCE_PATH_REJECTED:
        return f"원천 {names}의 폴더가 허용된 자리 밖을 가리킵니다. 원천 화면에서 폴더를 고치세요."
    if code is ResultCode.CONNECTOR_UNAVAILABLE:
        return (
            f"원천 {names}이 쓰는 커넥터를 이 서버에서 쓸 수 없습니다."
            " 커넥터가 설치돼 있는지 보세요."
        )
    if code is ResultCode.CONNECTOR_ERROR:
        return (
            f"원천 {names}의 커넥터가 연결 확인에서 오류를 냈습니다."
            " `docker compose logs --tail 200 server`를 보세요."
        )
    return (
        f"원천 {names}의 폴더는 지금 서버에서 읽히지만, 가장 최근 동기화가 폴더를 읽지 못해"
        " 실패했습니다. 폴더가 비어 있지 않은지와 작업자 컨테이너에도 붙었는지 보고"
        " 동기화를 다시 시작하세요."
    )


def _index_sentence(
    code: ResultCode,
    knowledge_bases: Sequence[str],
    reindex_reasons: Sequence[ReindexReason],
    other_knowledge_bases: int,
) -> str:
    """색인 점검의 문장. 점검의 코드에 해당하는 지식베이스만 이름으로 들고(이름 차례로 셋까지,
    더 있으면 "외 N개"), 다른 코드에 해당하는 지식베이스가 더 있으면 그 수를 끝에 붙인다.
    `no_documents`는 설치 전체의 코드라 지식베이스 이름을 넣지 않는다(group-kb 명세 "진단 묶음과의
    관계")."""
    if code is ResultCode.NO_DOCUMENTS:
        return "설치에 문서가 하나도 없습니다. 문서를 올리거나 원천을 동기화하세요."
    names = name_list(knowledge_bases)
    if code is ResultCode.NO_CURRENT_VERSION:
        sentence = (
            f"{names} 지식베이스에 검색이 찾아볼 색인 버전이 없습니다."
            " 대시보드에서 재색인을 시작하세요."
        )
    elif code is ResultCode.SEARCH_COPY_NOT_READY:
        sentence = (
            f"{names} 지식베이스는 검색 사본을 다 채우지 못해 아직 검색되지 않습니다."
            " 작업자가 저절로 채웁니다. Qdrant 연결이 정상인데 대시보드의 진행이 늘지 않으면"
            " `docker compose logs --tail 200 worker`를 보세요."
        )
    elif code is ResultCode.REINDEX_NEEDED:
        if not reindex_reasons:
            raise ValueError("reindex_needed의 문장은 재색인 까닭이 있어야 짓는다")
        sentence = (
            f"{names} 지식베이스를 다시 색인해야 합니다({reindex_reasons_text(reindex_reasons)})."
            " 대시보드에서 '재색인 시작'을 누르세요."
        )
    else:
        raise ValueError(f"색인 점검의 코드가 아니다: {code.value}")
    return append_other_problems(sentence, other_knowledge_bases)


def _service_where(addresses: Sequence[tuple[str, int]]) -> str:
    """임베딩 서버와 리랭커 이름 뒤에 붙는 `(호스트:포트)`. 문제가 있는 주소가 여럿이면 첫 주소
    하나를 들고 "외 N곳"을 붙인다. 첫 주소의 호스트를 읽지 못했으면 괄호째 뺀다."""
    if not addresses or not addresses[0][0]:
        return ""
    return f"({address_list(addresses)})"


def _service_sentence(
    name: str,
    folder: str,
    addresses: Sequence[tuple[str, int]],
    reason: UnreachableReason,
    http_status: int | None,
) -> str:
    """임베딩 서버(`name`이 "임베딩 서버", `folder`가 `embedding`)와 리랭커(`name`이 "리랭커",
    `folder`가 `reranker`)가 건강 확인에 닿지 못했을 때의 원인 문장. 리랭커의 문장은 임베딩 서버의
    문장에서 이름과 폴더만 바꾼 것이다(명세 "원인 문장")."""
    where = _service_where(addresses)
    if reason is UnreachableReason.TIMEOUT:
        seconds = int(REACH_LIMIT_SECONDS)
        return (
            f"{name}{where}가 {seconds}초 안에 답하지 않았습니다(시간 초과)."
            f" {name}가 멈췄거나 일이 밀려 있을 수 있습니다."
            f" `docker compose logs --tail 200 {folder}`을 보세요."
        )
    if reason is UnreachableReason.BAD_STATUS:
        if http_status is None:
            raise ValueError("bad_status의 문장은 HTTP 상태 코드가 있어야 짓는다")
        return (
            f"{name}{where}가 건강 확인에 {http_status}로 답했습니다."
            " 모델을 아직 올리는 중일 수 있습니다. 잠시 뒤 다시 생성해 보세요."
        )
    if reason in (UnreachableReason.NAME_NOT_FOUND, UnreachableReason.REFUSED):
        return (
            f"{name}{where}에 닿지 못했습니다({_REASON_WORDS[reason]})."
            f" 모델 폴더 models/{folder}/이 비어 {name}가 다시 뜨기를 되풀이하는지 먼저 보세요."
        )
    return (
        f"{name}{where}에 닿지 못했습니다({_OTHER_WORD})."
        f" `docker compose logs --tail 200 {folder}`을 보세요."
    )


def _admin_page_sentence(
    host: str, port: int, reason: UnreachableReason, http_status: int | None
) -> str:
    """관리자 페이지 컨테이너가 로그인 화면에 닿지 못했을 때의 원인 문장."""
    where = _address(host, port)
    if reason is UnreachableReason.BAD_STATUS:
        if http_status is None:
            raise ValueError("bad_status의 문장은 HTTP 상태 코드가 있어야 짓는다")
        return (
            f"관리자 페이지{where}가 로그인 화면에 {http_status}로 답했습니다."
            " `docker compose logs --tail 200 admin`을 보세요."
        )
    word = _REASON_WORDS.get(reason, _OTHER_WORD)
    return (
        f"관리자 페이지{where}에 닿지 못했습니다({word})."
        " `docker compose ps`로 admin 컨테이너가 떠 있는지 보세요."
    )


def _qdrant_sentence(
    code: ResultCode, host: str, port: int, reason: UnreachableReason | None
) -> str:
    """Qdrant 연결 점검의 원인 문장(qdrant-search 명세 "진단 묶음과 로그"의 표). 디스크의 자리가
    없는 문장만 주소를 넣지 않는다."""
    where = _address(host, port)
    logs = " `docker compose logs --tail 200 qdrant`를 보세요."
    if code is ResultCode.QDRANT_NO_SPACE:
        return (
            "Qdrant의 디스크에 남은 자리가 없어 새 조각을 받지 못하고 있습니다."
            " 자리를 늘리면 저절로 이어서 마칩니다."
        )
    if code is ResultCode.QDRANT_BAD_KEY:
        return (
            f"Qdrant{where}가 비밀 키를 받지 않았습니다. Qdrant와 서버, 작업자에 적은 비밀 키가"
            " 같은지 확인한 뒤 다시 띄우세요."
        )
    if code is ResultCode.QDRANT_REJECTED:
        return f"Qdrant{where}가 요청을 거절했습니다.{logs}"
    if reason is None:
        raise ValueError("qdrant_unreachable의 문장은 닿지 못한 갈래가 있어야 짓는다")
    if reason is UnreachableReason.TIMEOUT:
        seconds = int(REACH_LIMIT_SECONDS)
        return f"Qdrant{where}가 {seconds}초 안에 답하지 않았습니다(시간 초과).{logs}"
    word = _REASON_WORDS.get(reason, _OTHER_WORD)
    return (
        f"Qdrant{where}에 닿지 못했습니다({word})."
        " `docker compose ps`로 qdrant 컨테이너가 떠 있는지 보세요."
    )


def cause_sentence(
    code: ResultCode,
    *,
    via: DiagBundleVia | None = None,
    host: str = "",
    port: int = 0,
    reason: UnreachableReason | None = None,
    applied: str | None = None,
    expected: str = "",
    sources: Sequence[str] = (),
    knowledge_bases: Sequence[str] = (),
    reindex_reasons: Sequence[ReindexReason] = (),
    other_knowledge_bases: int = 0,
    check: CheckName | None = None,
    addresses: Sequence[tuple[str, int]] = (),
    http_status: int | None = None,
) -> str:
    """결과 코드와 그 코드가 기대는 사실로 원인 문장을 짓는다. `timed_out`은 생성 전체의 한도가
    찬 문장이라 만든 길(`via`)이 있어야 한다(읽기 하나의 한도가 찬 문장은
    `database_read_timed_out_sentence`다). Qdrant의 네 코드는 호스트와 포트를 받고
    `qdrant_unreachable`은 갈래도 있어야 한다. `database_unreachable`은 닿아 본 호스트와 포트와
    갈래(`reason`)가, `migration_behind`와 `migration_unknown`은 적용된 번호(`applied`)가 있어야
    하고 앞의 것은 기대하는 번호(`expected`)도 든다. 색인의 `no_current_version`,
    `search_copy_not_ready`, `reindex_needed`는 점검의 코드에 해당하는 지식베이스의
    이름(`knowledge_bases`)이 하나는 있어야 하고, `reindex_needed`는 그 지식베이스들의 재색인
    까닭(`reindex_reasons`)도 든다. `no_documents`는 설치 전체의 코드라 이름도
    `other_knowledge_bases`도 받지 않는다(다른 코드가 하나라도 있으면 점검의 코드가 되지 않는다). 그
    밖의 색인 코드에서는 다른 코드의 지식베이스가 더 있을 때 그 수가 `other_knowledge_bases`다.
    `embedding_unreachable`과 `reranker_unreachable`은 갈래가 있어야 하고, 문제가 있는
    주소들(`addresses`. 호스트와 포트의 짝이고 첫 주소를 문장에 든다)과 `bad_status`일 때의 HTTP
    상태 코드(`http_status`)를 받는다. `not_configured`는 어느 점검의 문장인지(`check`)가 있어야
    한다. 원천 폴더의 다섯 코드는 그 코드에 해당하는 원천의 이름(`sources`)이 하나는 있어야 한다.
    없으면 `ValueError`다(부르는 쪽의 잘못이다)."""
    if code is ResultCode.OK:
        return "정상입니다."
    if code is ResultCode.INTERNAL_ERROR:
        return (
            "점검하다 예상하지 못한 오류가 나 확인하지 못했습니다."
            " `docker compose logs --tail 200 server`를 보세요."
        )
    if code is ResultCode.TIMED_OUT:
        if via is None:
            raise ValueError("timed_out의 문장은 만든 길이 있어야 짓는다")
        return _timed_out_sentence(via)
    if code is ResultCode.BLOCKED_BY_DATABASE:
        return "데이터베이스에 연결하지 못해 확인하지 못했습니다."
    if code is ResultCode.BLOCKED_BY_MIGRATION:
        return "마이그레이션이 정상으로 확인되지 않아 확인하지 못했습니다."
    if code is ResultCode.DATABASE_UNREACHABLE:
        if reason is None:
            raise ValueError("database_unreachable의 문장은 닿지 못한 갈래가 있어야 짓는다")
        return _database_sentence(host, port, reason)
    if code in (
        ResultCode.MIGRATION_NOT_RUN,
        ResultCode.MIGRATION_BEHIND,
        ResultCode.MIGRATION_UNKNOWN,
    ):
        return _migration_sentence(code, applied, expected)
    if code in (
        ResultCode.SOURCE_UNREADABLE,
        ResultCode.SOURCE_PATH_REJECTED,
        ResultCode.CONNECTOR_UNAVAILABLE,
        ResultCode.CONNECTOR_ERROR,
        ResultCode.SOURCE_SYNC_UNREADABLE,
    ):
        return _source_sentence(code, sources)
    if code in (
        ResultCode.QDRANT_UNREACHABLE,
        ResultCode.QDRANT_BAD_KEY,
        ResultCode.QDRANT_NO_SPACE,
        ResultCode.QDRANT_REJECTED,
    ):
        return _qdrant_sentence(code, host, port, reason)
    if code in (
        ResultCode.NO_CURRENT_VERSION,
        ResultCode.SEARCH_COPY_NOT_READY,
        ResultCode.REINDEX_NEEDED,
        ResultCode.NO_DOCUMENTS,
    ):
        return _index_sentence(code, knowledge_bases, reindex_reasons, other_knowledge_bases)
    if code in (ResultCode.EMBEDDING_UNREACHABLE, ResultCode.RERANKER_UNREACHABLE):
        if reason is None:
            raise ValueError(f"{code.value}의 문장은 닿지 못한 갈래가 있어야 짓는다")
        if code is ResultCode.EMBEDDING_UNREACHABLE:
            return _service_sentence("임베딩 서버", "embedding", addresses, reason, http_status)
        return _service_sentence("리랭커", "reranker", addresses, reason, http_status)
    if code is ResultCode.ADMIN_PAGE_UNREACHABLE:
        if reason is None:
            raise ValueError("admin_page_unreachable의 문장은 닿지 못한 갈래가 있어야 짓는다")
        return _admin_page_sentence(host, port, reason, http_status)
    if code is ResultCode.NOT_CONFIGURED:
        if check is CheckName.EMBEDDING:
            return (
                "데이터베이스에서 임베딩 서버의 주소를 읽지 못했고"
                " 설정(RAG_DEFAULT_EMBEDDING_URL)에도 없어 확인하지 못했습니다."
            )
        if check is CheckName.ADMIN_PAGE:
            return "설정에 관리자 페이지의 주소(RAG_ADMIN_PAGE_URL)가 없어 확인하지 못했습니다."
        raise ValueError("not_configured의 문장은 그 코드를 내는 점검의 이름이 있어야 짓는다")
    if code is ResultCode.UNUSED:
        return "리랭커는 쓰지 않습니다."
    # 결과 코드를 더하고 문장을 빠뜨리면 여기서 타입 검사가 걸린다.
    assert_never(code)


def judge_migration(applied: str | None, chain: Sequence[str]) -> ResultCode:
    """데이터베이스에 적힌 모양 번호(`applied`. 표가 없거나 줄이 없으면 `None`)를 이 릴리스의
    마이그레이션 사슬(`chain`. 오래된 것부터 끝까지)과 견준다(명세 "점검과 결과 코드"). 사슬의
    끝과 같으면 정상, 번호가 없으면 `migration_not_run`, 사슬 안의 옛 번호면 `migration_behind`,
    사슬에 없는 번호면 `migration_unknown`이다."""
    if applied is None:
        return ResultCode.MIGRATION_NOT_RUN
    if applied == chain[-1]:
        return ResultCode.OK
    if applied in chain:
        return ResultCode.MIGRATION_BEHIND
    return ResultCode.MIGRATION_UNKNOWN


def table_read_block(database: CheckResult, migration: CheckResult) -> ResultCode | None:
    """제품의 표를 읽어도 되는지(명세 "점검과 결과 코드"). 데이터베이스 연결이 정상이 아니면
    `blocked_by_database`, 연결은 정상인데 마이그레이션이 정상이 아니면(문제일 때와 확인하지
    못했을 때 모두) `blocked_by_migration`, 읽어도 되면 `None`이다. 색인과 원천 폴더 점검과
    데이터베이스를 읽는 사실 칸이 제품의 표를 읽기 전에 이 판정을 먼저 받는다."""
    if database.status is not CheckStatus.OK:
        return ResultCode.BLOCKED_BY_DATABASE
    if migration.status is not CheckStatus.OK:
        return ResultCode.BLOCKED_BY_MIGRATION
    return None


# 대상이 여럿일 때의 문장 규칙(명세 "원인 문장"). 점검의 코드에 해당하는 대상만 문장에 들고,
# 전부는 `details`에 있다.
_LISTED_NAMES: Final = 3


def name_list(names: Sequence[str]) -> str:
    """이름을 이름 차례로 셋까지 쉼표로 잇고 더 있으면 "외 N개"를 붙인다(`a, b, c 외 2개`).
    받은 차례와 상관없이 같은 글을 낸다."""
    if not names:
        raise ValueError("이름 목록에 대상이 하나는 있어야 문장을 짓는다")
    ordered = sorted(names)
    listed = ", ".join(ordered[:_LISTED_NAMES])
    rest = len(ordered) - _LISTED_NAMES
    return f"{listed} 외 {rest}개" if rest > 0 else listed


def address_list(addresses: Sequence[tuple[str, int]]) -> str:
    """주소는 받은 차례의 첫 주소 하나를 `호스트:포트`로 들고 더 있으면 "외 N곳"을 붙인다."""
    if not addresses:
        raise ValueError("주소 목록에 대상이 하나는 있어야 문장을 짓는다")
    host, port = addresses[0]
    rest = len(addresses) - 1
    first = f"{host}:{port}"
    return f"{first} 외 {rest}곳" if rest > 0 else first


def append_other_problems(sentence: str, other_count: int) -> str:
    """점검의 코드와 다른 코드에 해당하는 대상이 더 있으면 문장 끝에 그 수를 붙인다."""
    if other_count < 0:
        raise ValueError("다른 문제의 수가 음수일 수 없다")
    if other_count == 0:
        return sentence
    return f"{sentence} 다른 문제가 있는 것이 {other_count}개 더 있습니다."
