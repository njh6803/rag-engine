"""오류 코드는 한 자리에서 정의되고, 예외는 자기 갈래의 코드만 받는다(명세 "수집 파이프라인과
작업")."""

import pytest

from rag_engine.domain.errors import (
    JOB_ERROR_CODES,
    JUDGE_PERMANENT_FAILURE_CODES,
    JUDGE_TRANSIENT_FAILURE_CODES,
    PERMANENT_FAILURE_CODES,
    PROBLEM_ERROR_CODES,
    TOOL_ERROR_CODES,
    TRANSIENT_FAILURE_CODES,
    ErrorCode,
    InvalidInput,
    PermanentFailure,
    RequestError,
    TransientFailure,
)

# 명세가 적은 작업 코드 열넷에 가져오는 원천의 일곱(source-sync 명세 "오류 코드")과 취소 하나(admin
# 명세 "동기화 취소"), 백업의 실패 코드 여섯(backup-upgrade 명세 "백업 폴더에 두는 것")과 복원이
# 닫는 코드 하나(`restore_cancelled`, 같은 명세 "복원이 데이터에 손대는 것")와 평가 작업이 닫는 코드
# 넷(eval-screen 명세 "작업자"와 "관리 API"의 `index_version_changed`, `reranker_unavailable`,
# `reranker_rejected`, `reranker_not_installed`)과 평가를 취소하거나 이어 돌다 닫는 코드
# 둘(eval-screen 명세 "취소"의 `evaluation_cancelled`, "평가 실행"의
# `evaluation_settings_changed`)과 판정 작업이 닫는 코드 넷(eval-screen 명세 "관리 API"의
# `judge_unavailable`, `judge_rejected`, `llm_export_not_allowed`, `judge_not_configured`)을 더한
# 서른아홉과, qdrant-search 18이 평가 작업의 일시 실패에 더한 `search_copy_unavailable`까지
# 마흔.
# 명세의 문장에서 옮긴 것이라 코드와 따로 늘어나지 않는다.
SPEC_JOB_CODES = {
    "parse_timeout",
    "parse_memory_exceeded",
    "parse_failed",
    "too_many_pages",
    "document_too_large",
    "compressed_too_large",
    "encrypted_document",
    "embedding_rejected",
    "embedding_dimension_mismatch",
    "embedding_unavailable",
    "database_unavailable",
    "blob_store_error",
    "internal_error",
    "worker_lost",
    "source_unreadable",
    "source_changed",
    "nothing_accepted",
    "source_path_rejected",
    "connector_unavailable",
    "connector_error",
    "source_deleted",
    "sync_cancelled",
    "interrupted",
    "database_unreachable",
    "dump_failed",
    "blob_copy_failed",
    "no_space",
    "write_failed",
    "restore_cancelled",
    "index_version_changed",
    "reranker_unavailable",
    "search_copy_unavailable",
    "reranker_rejected",
    "reranker_not_installed",
    "evaluation_cancelled",
    "evaluation_settings_changed",
    "judge_unavailable",
    "judge_rejected",
    "llm_export_not_allowed",
    "judge_not_configured",
}

# 관련성 판정기의 실패 코드 둘(ADR 0019, search-eval 12). 판정 작업의 까닭으로 작업 행과 실행에
# 적히고(eval-screen 명세 "관리 API"), HTTP 응답과 도구 오류의 코드로는 나가지 않는다.
SPEC_JUDGE_CODES = {"judge_unavailable", "judge_rejected"}

# Problem Details 의 코드 목록(명세 "관리 API").
SPEC_PROBLEM_CODES = {
    "unauthenticated",
    "token_expired",
    "forbidden",
    "validation_error",
    "document_not_found",
    "knowledge_base_not_found",
    "knowledge_base_protected",
    "group_not_found",
    "knowledge_base_name_taken",
    "min_score_requires_reranker",
    "reranker_not_installed",
    "job_not_found",
    "token_not_found",
    "upload_too_large",
    "unsupported_media_type",
    "reindex_in_progress",
    "search_unavailable",
    "internal_error",
    "source_not_found",
    "source_already_exists",
    "wrong_source_kind",
    "source_folder_overlap",
    "sync_in_progress",
    "sync_record_not_found",
    "sync_not_running",
    "source_deleted",
    "source_protected",
    "source_not_deleted",
    "source_change_in_progress",
    "source_retention_expired",
    "document_not_deleted",
    "document_not_retryable",
    "folder_not_found",
    "source_unreadable",
    "original_changed",
    "original_unavailable",
    "account_not_found",
    "account_already_exists",
    "account_protected",
    "account_disabled",
    "account_locked",
    "link_unusable",
    "backup_not_found",
    "backup_in_progress",
    "backup_schedule_not_found",
    "backup_schedule_name_taken",
    "evaluation_set_not_found",
    "evaluation_set_name_taken",
    "evaluation_query_not_found",
    "evaluation_candidate_not_found",
    "evaluation_query_changed",
    "too_many_evidence",
    "too_many_queries",
    "evidence_document_not_found",
    "passage_not_in_document",
    "page_not_in_document",
    "csv_invalid",
    "csv_not_decodable",
    "evaluation_run_not_found",
    "evaluation_set_empty",
    "knowledge_base_not_indexed",
    "evaluation_in_progress",
    "evaluation_not_running",
    "evaluation_not_completed",
    "evaluation_schedule_not_found",
    "evaluation_schedule_exists",
    "llm_export_not_allowed",
    "judge_not_configured",
    "judgment_in_progress",
    "judgment_not_running",
    "diagnostic_bundle_not_found",
    "diagnostic_bundle_in_progress",
    "diagnostic_folder_unavailable",
    "diagnostic_bundle_write_failed",
    "group_name_taken",
    "group_not_empty",
    "group_protected",
}

# 도구 오류의 코드(명세 "MCP 도구").
SPEC_TOOL_CODES = {
    "knowledge_base_not_found",
    "document_not_found",
    "invalid_argument",
    "search_unavailable",
    "internal_error",
}


def test_작업_코드_마흔이_모두_정의되어_있다() -> None:
    assert {code.value for code in JOB_ERROR_CODES} == SPEC_JOB_CODES


def test_HTTP_코드_일흔일곱이_모두_정의되어_있다() -> None:
    assert {code.value for code in PROBLEM_ERROR_CODES} == SPEC_PROBLEM_CODES


def test_도구_오류_코드_다섯이_모두_정의되어_있다() -> None:
    assert {code.value for code in TOOL_ERROR_CODES} == SPEC_TOOL_CODES


def test_정의된_코드는_작업_코드와_HTTP_도구_코드와_판정기_코드의_합집합이다() -> None:
    expected = SPEC_JOB_CODES | SPEC_PROBLEM_CODES | SPEC_TOOL_CODES | SPEC_JUDGE_CODES

    assert {code.value for code in ErrorCode} == expected


def test_판정기_코드는_작업_코드이고_HTTP_코드와_도구_코드는_아니다() -> None:
    judge = JUDGE_PERMANENT_FAILURE_CODES | JUDGE_TRANSIENT_FAILURE_CODES

    assert {code.value for code in judge} == SPEC_JUDGE_CODES
    assert judge <= JOB_ERROR_CODES
    assert judge.isdisjoint(PROBLEM_ERROR_CODES | TOOL_ERROR_CODES)


def test_판정기의_거절은_영구_실패이고_답_없음은_일시_실패다() -> None:
    assert JUDGE_PERMANENT_FAILURE_CODES <= PERMANENT_FAILURE_CODES
    assert JUDGE_TRANSIENT_FAILURE_CODES <= TRANSIENT_FAILURE_CODES


def test_판정기의_영구_실패와_일시_실패는_각자_자기_코드를_받는다() -> None:
    assert PermanentFailure(ErrorCode.JUDGE_REJECTED, "거부").code is ErrorCode.JUDGE_REJECTED
    assert TransientFailure(ErrorCode.JUDGE_UNAVAILABLE, "불통").code is ErrorCode.JUDGE_UNAVAILABLE
    with pytest.raises(ValueError, match="영구 실패의 코드가 아니다"):
        PermanentFailure(ErrorCode.JUDGE_UNAVAILABLE, "메시지")
    with pytest.raises(ValueError, match="일시 실패의 코드가 아니다"):
        TransientFailure(ErrorCode.JUDGE_REJECTED, "메시지")


def test_영구_실패와_일시_실패의_코드는_겹치지_않는다() -> None:
    assert PERMANENT_FAILURE_CODES & TRANSIENT_FAILURE_CODES == frozenset()


@pytest.mark.parametrize("code", sorted(PERMANENT_FAILURE_CODES))
def test_영구_실패는_영구_코드를_받는다(code: ErrorCode) -> None:
    error = PermanentFailure(code, "메시지")

    assert error.code is code
    assert str(error) == "메시지"


@pytest.mark.parametrize("code", sorted(TRANSIENT_FAILURE_CODES))
def test_일시_실패는_일시_코드를_받는다(code: ErrorCode) -> None:
    assert TransientFailure(code, "메시지").code is code


def test_영구_실패에_일시_코드를_주면_거부한다() -> None:
    with pytest.raises(ValueError, match="영구 실패의 코드가 아니다"):
        PermanentFailure(ErrorCode.DATABASE_UNAVAILABLE, "메시지")


def test_일시_실패에_영구_코드를_주면_거부한다() -> None:
    with pytest.raises(ValueError, match="일시 실패의 코드가 아니다"):
        TransientFailure(ErrorCode.PARSE_FAILED, "메시지")


def test_internal_error와_worker_lost는_영구도_일시도_아니다() -> None:
    for code in (ErrorCode.INTERNAL_ERROR, ErrorCode.WORKER_LOST):
        assert code in JOB_ERROR_CODES
        assert code not in PERMANENT_FAILURE_CODES | TRANSIENT_FAILURE_CODES


def test_요청_오류는_HTTP_코드와_도구_코드를_받는다() -> None:
    assert RequestError(ErrorCode.GROUP_NOT_FOUND, "없는 그룹").code is ErrorCode.GROUP_NOT_FOUND
    assert (
        RequestError(ErrorCode.INVALID_ARGUMENT, "잘못된 인자").code is ErrorCode.INVALID_ARGUMENT
    )


def test_요청_오류에_작업_전용_코드를_주면_거부한다() -> None:
    with pytest.raises(ValueError, match="요청 오류의 코드가 아니다"):
        RequestError(ErrorCode.PARSE_FAILED, "메시지")


def test_입력_오류는_validation_error_코드와_입력_칸을_싣는다() -> None:
    error = InvalidInput(("name",), "string_too_short", "이름이 비어 있다")

    assert isinstance(error, RequestError)
    assert error.code is ErrorCode.VALIDATION_ERROR
    assert (error.loc, error.kind, str(error)) == (
        ("name",),
        "string_too_short",
        "이름이 비어 있다",
    )
