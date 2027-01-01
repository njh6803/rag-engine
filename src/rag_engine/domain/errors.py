"""오류 코드와 이 저장소의 예외 계층. 코드의 이름은 이 파일 한 자리에서만 정의한다.

작업 코드(`internal_error` 포함)와 HTTP·도구 코드 전부가 `ErrorCode` 하나에 든다. 판정기의
코드 둘(`judge_unavailable`, `judge_rejected`)은 판정 작업의 까닭으로 작업 행과 실행에 적히는 작업
코드이고 HTTP 응답과 도구 오류로는 나가지 않는다. 뒤의 티켓은 이 자리의 이름만 쓰고 문자열을
새로 짓지 않는다(명세 "수집 파이프라인과 작업", "관리 API", "MCP 도구").

예외의 메시지는 이 저장소가 쓴 글만 담는다. 서드파티 예외의 메시지는 옮기지 않는다. 질의, 문서 내용,
연결 정보가 들 수 있어서다(원칙 V, ADR 0015).
"""

from collections.abc import Sequence
from datetime import datetime
from enum import StrEnum
from typing import Final
from uuid import UUID

from rag_engine.domain.evaluation_csv import CsvLineError


class ErrorCode(StrEnum):
    # 작업 코드. 문서 상태·색인 상태·작업 행의 오류 코드 칸에 쓴다. 다만 `encrypted_document`는
    # 파서가 알리는 신호일 뿐이라 새로 쓰지 않는다(색인 작업이 건너뜀으로 남긴다). 업그레이드 전의
    # 작업 행에 남아 있어 값은 지우지 않는다.
    PARSE_TIMEOUT = "parse_timeout"
    PARSE_MEMORY_EXCEEDED = "parse_memory_exceeded"
    PARSE_FAILED = "parse_failed"
    TOO_MANY_PAGES = "too_many_pages"
    DOCUMENT_TOO_LARGE = "document_too_large"
    COMPRESSED_TOO_LARGE = "compressed_too_large"
    ENCRYPTED_DOCUMENT = "encrypted_document"
    EMBEDDING_REJECTED = "embedding_rejected"
    EMBEDDING_DIMENSION_MISMATCH = "embedding_dimension_mismatch"
    EMBEDDING_UNAVAILABLE = "embedding_unavailable"
    DATABASE_UNAVAILABLE = "database_unavailable"
    BLOB_STORE_ERROR = "blob_store_error"
    INTERNAL_ERROR = "internal_error"
    WORKER_LOST = "worker_lost"
    # 평가 작업만 쓰는 작업 코드 셋(eval-screen 명세 "작업자"). 도는 사이에 지식베이스의 현재 색인
    # 버전이 바뀌었거나, 리랭커가 답하지 않거나(일시 실패) 요청을 거절했다(영구 실패).
    INDEX_VERSION_CHANGED = "index_version_changed"
    RERANKER_UNAVAILABLE = "reranker_unavailable"
    RERANKER_REJECTED = "reranker_rejected"
    # 평가 작업이 검색 사본(Qdrant)에 물을 수 없다(일시 실패). 닿지 못하거나 거절하거나 사본을
    # 채우는 중이다(qdrant-search 티켓 18).
    SEARCH_COPY_UNAVAILABLE = "search_copy_unavailable"
    # HTTP 와 도구의 코드. `internal_error` 는 위 작업 코드와 같은 값이다.
    UNAUTHENTICATED = "unauthenticated"
    TOKEN_EXPIRED = "token_expired"
    FORBIDDEN = "forbidden"
    VALIDATION_ERROR = "validation_error"
    DOCUMENT_NOT_FOUND = "document_not_found"
    KNOWLEDGE_BASE_NOT_FOUND = "knowledge_base_not_found"
    GROUP_NOT_FOUND = "group_not_found"
    # 그룹을 만들고 고치고 지우는 요청이 거절하는 HTTP 코드 셋(group-kb 명세 "관리 API"). 이름이
    # 겹치면 `group_name_taken`, 문서나 원천이 남은 그룹의 삭제가 `group_not_empty`, 기본 그룹의
    # 삭제가 `group_protected`다. 모두 Problem Details에만 쓰인다.
    GROUP_NAME_TAKEN = "group_name_taken"
    GROUP_NOT_EMPTY = "group_not_empty"
    GROUP_PROTECTED = "group_protected"
    # 지식베이스를 만드는 요청이 거절하는 HTTP 코드 셋(group-kb 명세 "관리 API", "리랭커와 최소
    # 점수"). 이름이 겹치면 `knowledge_base_name_taken`(409), 최소 점수 기본값은 있는데 리랭커
    # 사용이 꺼지면 `min_score_requires_reranker`(422), 리랭커 서버가 없는 설치에서 리랭커 사용을
    # 켜거나 최소 점수 기본값을 두면 `reranker_not_installed`(422)다. 모두 Problem Details에만
    # 쓰인다.
    KNOWLEDGE_BASE_NAME_TAKEN = "knowledge_base_name_taken"
    MIN_SCORE_REQUIRES_RERANKER = "min_score_requires_reranker"
    RERANKER_NOT_INSTALLED = "reranker_not_installed"
    # 기본 지식베이스를 삭제하는 요청을 거절한다(group-kb 명세 "지식베이스 삭제", 409).
    # Problem Details에만 쓰인다.
    KNOWLEDGE_BASE_PROTECTED = "knowledge_base_protected"
    JOB_NOT_FOUND = "job_not_found"
    TOKEN_NOT_FOUND = "token_not_found"
    UPLOAD_TOO_LARGE = "upload_too_large"
    UNSUPPORTED_MEDIA_TYPE = "unsupported_media_type"
    REINDEX_IN_PROGRESS = "reindex_in_progress"
    SEARCH_UNAVAILABLE = "search_unavailable"
    INVALID_ARGUMENT = "invalid_argument"
    SOURCE_NOT_FOUND = "source_not_found"
    SOURCE_ALREADY_EXISTS = "source_already_exists"
    WRONG_SOURCE_KIND = "wrong_source_kind"
    SOURCE_FOLDER_OVERLAP = "source_folder_overlap"
    SYNC_IN_PROGRESS = "sync_in_progress"
    SYNC_RECORD_NOT_FOUND = "sync_record_not_found"
    # 폴더 목록이 가는 길의 토막이 없거나 폴더가 아니거나 링크일 때의 HTTP 코드(admin 명세
    # "폴더 목록").
    FOLDER_NOT_FOUND = "folder_not_found"
    # 동기화 취소(admin 명세 "동기화 취소"). `sync_cancelled`는 HTTP 응답의 코드가 아니라 작업과
    # 동기화 기록에 적히는 코드이고, `sync_not_running`은 끝났거나 시작하지 못한 동기화를 취소하려는
    # 요청을 거절하는 HTTP 코드다.
    SYNC_CANCELLED = "sync_cancelled"
    SYNC_NOT_RUNNING = "sync_not_running"
    # 가져오는 원천의 작업 코드(source-sync 명세 "오류 코드"). 문서의 색인에는 `source_unreadable`
    # (일시 실패)과 `source_changed`(영구 실패)가 쓰이고, 동기화 작업과 동기화 기록의 실패 사유에는
    # `source_unreadable`, `nothing_accepted`, `source_path_rejected`, `connector_unavailable`,
    # `connector_error`, `source_deleted`, `sync_cancelled`가 쓰인다. `source_deleted`는 Problem
    # Details에도 쓰여 지운 원천을 고치거나 수집을 보내는 요청을 409로 거절한다.
    # `source_unreadable`도 Problem Details에 쓰여 서버 폴더 목록이 폴더를 읽지 못한 요청을 503으로
    # 거절한다. `source_protected`는 `default`와 `upload`를 지우려는 요청을 거절한다.
    # `source_not_deleted`,
    # `source_change_in_progress`, `source_retention_expired`는 원천을 복구하거나 지우는 요청을
    # 거절하는 HTTP 코드다.
    SOURCE_UNREADABLE = "source_unreadable"
    SOURCE_CHANGED = "source_changed"
    NOTHING_ACCEPTED = "nothing_accepted"
    SOURCE_PATH_REJECTED = "source_path_rejected"
    CONNECTOR_UNAVAILABLE = "connector_unavailable"
    CONNECTOR_ERROR = "connector_error"
    SOURCE_DELETED = "source_deleted"
    SOURCE_PROTECTED = "source_protected"
    SOURCE_NOT_DELETED = "source_not_deleted"
    SOURCE_CHANGE_IN_PROGRESS = "source_change_in_progress"
    SOURCE_RETENTION_EXPIRED = "source_retention_expired"
    # 문서 복구가 지워지지 않은 문서를 거절하는 코드. Problem Details에만 쓰인다.
    DOCUMENT_NOT_DELETED = "document_not_deleted"
    # 문서 하나 다시 수집이 화면의 문서 상태가 실패나 건너뜀이 아닌 문서를 거절하는 코드(admin
    # 명세 "다시 수집"). Problem Details에만 쓰인다.
    DOCUMENT_NOT_RETRYABLE = "document_not_retryable"
    # 문서의 원본을 내는 요청이 거절하는 HTTP 코드 둘(admin 명세 "원본 내기"). 가져온 문서의 파일이
    # 마지막 동기화 뒤에 바뀌었거나 사라졌거나 링크로 바뀌었을 때가 `original_changed`, 임시 삭제한
    # 가져온 문서가 `original_unavailable`이다. 원천을 읽지 못한 때는 `source_unreadable`을 쓴다.
    ORIGINAL_CHANGED = "original_changed"
    ORIGINAL_UNAVAILABLE = "original_unavailable"
    # 운영자 계정 관리의 HTTP 코드 여섯(admin 명세 "오류 코드"). `account_protected`는 시스템
    # 관리자의 계정에는 할 수 없는 일, `account_locked`는 잠긴 계정이 내 비밀번호를 바꾸려 할 때,
    # `link_unusable`은 없거나 쓰였거나 기한이 지났거나 못 쓰게 한 비밀번호 링크다.
    ACCOUNT_NOT_FOUND = "account_not_found"
    ACCOUNT_ALREADY_EXISTS = "account_already_exists"
    ACCOUNT_PROTECTED = "account_protected"
    ACCOUNT_DISABLED = "account_disabled"
    ACCOUNT_LOCKED = "account_locked"
    LINK_UNUSABLE = "link_unusable"
    # 백업 작업의 실패 코드 여섯(backup-upgrade 명세 "백업 폴더에 두는 것"). 작업 행의
    # `last_error_code`와 실패 기록의 `code`에 적힌다. `interrupted`는 끝나기 전에 끊긴 백업,
    # `database_unreachable`은 데이터베이스에 닿지 못한 것, `dump_failed`는 `pg_dump`의 실패,
    # `blob_copy_failed`는 원본을 읽지 못한 것, `no_space`는 백업 볼륨에 자리가 모자란 것,
    # `write_failed`는 백업 볼륨에 쓰지 못한 것이다.
    INTERRUPTED = "interrupted"
    DATABASE_UNREACHABLE = "database_unreachable"
    DUMP_FAILED = "dump_failed"
    BLOB_COPY_FAILED = "blob_copy_failed"
    NO_SPACE = "no_space"
    WRITE_FAILED = "write_failed"
    # 복원이 닫는 코드(backup-upgrade 명세 "복원이 데이터에 손대는 것"). 백업한 순간에 대기 중이거나
    # 돌던 `backup` 작업 가운데 그 백업을 만든 것이 아닌 작업과, 대기 중이거나 돌던 평가와 그 작업은
    # 복원이 이 코드로 실패로 닫는다.
    RESTORE_CANCELLED = "restore_cancelled"
    # 백업을 지우는 관리 API의 HTTP 코드 둘(backup-upgrade 명세 "오류 코드와 로그"). 그 이름의 다 된
    # 백업이나 실패 기록이 없으면 `backup_not_found`(404), 만드는 중인 백업이면
    # `backup_in_progress`(409)다. `backup_in_progress`는 '지금 백업'을 거절하는 코드이기도 하다.
    BACKUP_NOT_FOUND = "backup_not_found"
    BACKUP_IN_PROGRESS = "backup_in_progress"
    # 백업 예약을 다루는 관리 API의 HTTP 코드 둘(같은 명세 절). 없는 예약이면
    # `backup_schedule_not_found`(404), 예약의 이름이 겹치면 `backup_schedule_name_taken`(409)이다.
    BACKUP_SCHEDULE_NOT_FOUND = "backup_schedule_not_found"
    BACKUP_SCHEDULE_NAME_TAKEN = "backup_schedule_name_taken"
    # 진단 묶음을 다루는 관리 API의 HTTP 코드 넷(diag-bundle 명세 "오류 코드와 로그"). 그 이름의
    # 묶음이 없으면 `diagnostic_bundle_not_found`(404), 앞선 생성이 아직 돌면
    # `diagnostic_bundle_in_progress`(409), 묶음 폴더가 없거나 쓸 수 없으면
    # `diagnostic_folder_unavailable`(503), 폴더 확인을 지난 뒤 묶음을 쓰지 못하면
    # `diagnostic_bundle_write_failed`(503)다. 점검의 결과 코드는 이 목록이 아니다.
    DIAGNOSTIC_BUNDLE_NOT_FOUND = "diagnostic_bundle_not_found"
    DIAGNOSTIC_BUNDLE_IN_PROGRESS = "diagnostic_bundle_in_progress"
    DIAGNOSTIC_FOLDER_UNAVAILABLE = "diagnostic_folder_unavailable"
    DIAGNOSTIC_BUNDLE_WRITE_FAILED = "diagnostic_bundle_write_failed"
    # 평가 세트를 다루는 관리 API의 HTTP 코드 아홉(eval-screen 명세 "관리 API"). 없는 세트면
    # `evaluation_set_not_found`(404), 세트의 이름이 겹치면 `evaluation_set_name_taken`(409)이다.
    # 그 세트에 없는 질의면 `evaluation_query_not_found`(404), 추가한 뒤의 질의 수가 상한을 넘으면
    # `too_many_queries`(422)다. 다음 셋(422)은 저장하려는 질의에 새로 적은 기대 근거가 지금
    # 문서와 맞지 않을 때다. 문서가 없거나 삭제됐음, 글귀가 문서에 없음, 쪽이 문서에 없음이다.
    # 끝의 둘(422)은 올린 CSV를 거절한다. 틀린 줄이 있으면 `csv_invalid`, 글자를 읽지 못하면
    # `csv_not_decodable`이다.
    EVALUATION_SET_NOT_FOUND = "evaluation_set_not_found"
    EVALUATION_SET_NAME_TAKEN = "evaluation_set_name_taken"
    EVALUATION_QUERY_NOT_FOUND = "evaluation_query_not_found"
    # 빠진 정답 후보를 기대 근거에 추가하는 요청의 HTTP 코드 셋(eval-screen 명세 "빠진 정답 후보").
    # 그 실행에 그런 후보가 없으면 `evaluation_candidate_not_found`(404), 더할 질의를 세트에서 찾지
    # 못했거나 그 글이 바뀌었으면 `evaluation_query_changed`(409), 더하면 기대 근거가 상한을 넘으면
    # `too_many_evidence`(422)다.
    EVALUATION_CANDIDATE_NOT_FOUND = "evaluation_candidate_not_found"
    EVALUATION_QUERY_CHANGED = "evaluation_query_changed"
    TOO_MANY_EVIDENCE = "too_many_evidence"
    # 평가 실행의 HTTP 코드 넷(eval-screen 명세 "관리 API"). 없는 실행이면
    # `evaluation_run_not_found`(404), 질의가 없는 세트로 시작하면 `evaluation_set_empty`(409), 현재
    # 색인 버전이 없는 지식베이스면 `knowledge_base_not_indexed`(409)다. 대기 중이거나 도는 평가가
    # 있는 세트나 지식베이스를 삭제하면 `evaluation_in_progress`(409)다.
    EVALUATION_RUN_NOT_FOUND = "evaluation_run_not_found"
    EVALUATION_SET_EMPTY = "evaluation_set_empty"
    KNOWLEDGE_BASE_NOT_INDEXED = "knowledge_base_not_indexed"
    EVALUATION_IN_PROGRESS = "evaluation_in_progress"
    # 평가를 취소하는 요청의 HTTP 코드(같은 명세 "취소"). 끝났거나 이미 취소된 실행이다.
    EVALUATION_NOT_RUNNING = "evaluation_not_running"
    # 끝까지 돌지 않은 실행의 질의 결과를 읽으려는 요청의 HTTP 코드(같은 명세 "관리 API").
    EVALUATION_NOT_COMPLETED = "evaluation_not_completed"
    # 평가 작업이 닫는 코드 둘(같은 명세 "취소", "평가 실행"). `evaluation_cancelled`는 취소됐거나
    # 삭제된 실행의 작업, `evaluation_settings_changed`는 이어 돌 때 리랭커 모델이나 후보 수가
    # 실행에 적힌 것과 다른 실행과 작업이다.
    EVALUATION_CANCELLED = "evaluation_cancelled"
    EVALUATION_SETTINGS_CHANGED = "evaluation_settings_changed"
    # 평가 일정을 다루는 관리 API의 HTTP 코드 둘(같은 명세 "관리 API"). 없는 일정이면
    # `evaluation_schedule_not_found`(404), 그 짝에 일정이 이미 있으면
    # `evaluation_schedule_exists`(409)다.
    EVALUATION_SCHEDULE_NOT_FOUND = "evaluation_schedule_not_found"
    EVALUATION_SCHEDULE_EXISTS = "evaluation_schedule_exists"
    TOO_MANY_QUERIES = "too_many_queries"
    EVIDENCE_DOCUMENT_NOT_FOUND = "evidence_document_not_found"
    PASSAGE_NOT_IN_DOCUMENT = "passage_not_in_document"
    PAGE_NOT_IN_DOCUMENT = "page_not_in_document"
    CSV_INVALID = "csv_invalid"
    CSV_NOT_DECODABLE = "csv_not_decodable"
    # LLM 관련성 판정(eval-screen 티켓 23, 명세 "관리 API"). 지식베이스가 LLM으로 내보내기를
    # 허용하지 않으면 `llm_export_not_allowed`, 판정기의 설정이 없으면 `judge_not_configured`,
    # 그 실행에 대기 중이거나 도는 판정이 있으면 `judgment_in_progress`, 판정이 돌고 있지 않은데
    # 취소하면 `judgment_not_running`(모두 409)이다. 앞의 둘은 판정 작업이 닫는 코드이기도 하다.
    LLM_EXPORT_NOT_ALLOWED = "llm_export_not_allowed"
    JUDGE_NOT_CONFIGURED = "judge_not_configured"
    JUDGMENT_IN_PROGRESS = "judgment_in_progress"
    JUDGMENT_NOT_RUNNING = "judgment_not_running"
    # 관련성 판정기(ADR 0019). 평가 도구와 판정 작업이 쓴다. 판정 작업에서는 작업 행과 실행의
    # 까닭으로 나가고 HTTP 응답의 코드로는 나가지 않는다.
    JUDGE_UNAVAILABLE = "judge_unavailable"
    JUDGE_REJECTED = "judge_rejected"


# 영구 실패의 코드. 다시 시도하지 않는다. `encrypted_document`를 뺀 코드는 작업이 `failed`로
# 끝나고, `encrypted_document`는 색인 작업이 건너뜀으로 쓰고 작업이 `succeeded`로 끝난다.
PERMANENT_FAILURE_CODES = frozenset(
    {
        ErrorCode.PARSE_TIMEOUT,
        ErrorCode.PARSE_MEMORY_EXCEEDED,
        ErrorCode.PARSE_FAILED,
        ErrorCode.TOO_MANY_PAGES,
        ErrorCode.DOCUMENT_TOO_LARGE,
        ErrorCode.COMPRESSED_TOO_LARGE,
        ErrorCode.ENCRYPTED_DOCUMENT,
        ErrorCode.EMBEDDING_REJECTED,
        ErrorCode.EMBEDDING_DIMENSION_MISMATCH,
        ErrorCode.SOURCE_CHANGED,
        ErrorCode.RERANKER_REJECTED,
        ErrorCode.JUDGE_REJECTED,
    }
)

# 일시 실패의 코드. 백오프로 다시 예약하고 시도를 다 쓰면 재시도 소진으로 끝난다.
TRANSIENT_FAILURE_CODES = frozenset(
    {
        ErrorCode.EMBEDDING_UNAVAILABLE,
        ErrorCode.DATABASE_UNAVAILABLE,
        ErrorCode.BLOB_STORE_ERROR,
        ErrorCode.SOURCE_UNREADABLE,
        ErrorCode.RERANKER_UNAVAILABLE,
        ErrorCode.SEARCH_COPY_UNAVAILABLE,
        ErrorCode.JUDGE_UNAVAILABLE,
    }
)

# 동기화 작업이 원천 쪽의 까닭으로 실패했을 때의 코드. 작업의 재시도 규칙을 타지 않고 한 번에 실패로
# 끝난다(명세 "동기화의 차례"). `source_unreadable`은 일시 실패의 코드이기도 하지만 동기화에서는
# 다시 예약하지 않는다.
SYNC_FAILURE_CODES = frozenset(
    {
        ErrorCode.SOURCE_UNREADABLE,
        ErrorCode.NOTHING_ACCEPTED,
        ErrorCode.SOURCE_PATH_REJECTED,
        ErrorCode.CONNECTOR_UNAVAILABLE,
        ErrorCode.CONNECTOR_ERROR,
        ErrorCode.SOURCE_DELETED,
        ErrorCode.SYNC_CANCELLED,
    }
)

# 관련성 판정기(`RelevanceJudge`)의 실패 코드. 위의 영구 실패와 일시 실패의 집합에 든다.
JUDGE_PERMANENT_FAILURE_CODES = frozenset({ErrorCode.JUDGE_REJECTED})
JUDGE_TRANSIENT_FAILURE_CODES = frozenset({ErrorCode.JUDGE_UNAVAILABLE})

# 백업 작업이 실패로 끝날 때의 코드. 작업의 재시도 규칙을 타지 않는다(명세 "한 번에 하나와 끊긴
# 백업").
BACKUP_FAILURE_CODES = frozenset(
    {
        ErrorCode.INTERRUPTED,
        ErrorCode.DATABASE_UNREACHABLE,
        ErrorCode.DUMP_FAILED,
        ErrorCode.BLOB_COPY_FAILED,
        ErrorCode.NO_SPACE,
        ErrorCode.WRITE_FAILED,
    }
)

# 복원이 백업 작업과 평가, 판정을 닫을 때의 코드. 백업 작업이 스스로 실패하는 코드
# (`BACKUP_FAILURE_CODES`)가 아니라서 백업의 실패 기록에는 적히지 않는다.
RESTORE_CLOSE_CODES = frozenset({ErrorCode.RESTORE_CANCELLED})

# 평가 작업이나 판정 작업을 유스케이스가 바로 실패로 닫을 때의 코드. 예외로 올리지 않고
# 재시도하지 않는다. `reranker_not_installed`, `llm_export_not_allowed`, `judge_not_configured`는
# 요청을 거절하는 HTTP 코드이기도 하다.
EVALUATION_CLOSE_CODES = frozenset(
    {
        ErrorCode.INDEX_VERSION_CHANGED,
        ErrorCode.RERANKER_NOT_INSTALLED,
        ErrorCode.EVALUATION_CANCELLED,
        ErrorCode.EVALUATION_SETTINGS_CHANGED,
        ErrorCode.LLM_EXPORT_NOT_ALLOWED,
        ErrorCode.JUDGE_NOT_CONFIGURED,
    }
)

# 작업 행과 문서·색인 상태의 오류 코드 칸에 들어갈 수 있는 값 마흔. 이 가운데
# `encrypted_document`는 업그레이드 전에 쓰인 행에만 남는다.
JOB_ERROR_CODES = (
    PERMANENT_FAILURE_CODES
    | TRANSIENT_FAILURE_CODES
    | SYNC_FAILURE_CODES
    | BACKUP_FAILURE_CODES
    | RESTORE_CLOSE_CODES
    | EVALUATION_CLOSE_CODES
    | frozenset({ErrorCode.INTERNAL_ERROR, ErrorCode.WORKER_LOST})
)

# 도구 오류(`isError`가 참인 결과)의 `code`로 낼 수 있는 값 다섯.
TOOL_ERROR_CODES = frozenset(
    {
        ErrorCode.KNOWLEDGE_BASE_NOT_FOUND,
        ErrorCode.DOCUMENT_NOT_FOUND,
        ErrorCode.INVALID_ARGUMENT,
        ErrorCode.SEARCH_UNAVAILABLE,
        ErrorCode.INTERNAL_ERROR,
    }
)

# Problem Details 의 `code`로 낼 수 있는 값 일흔일곱(그룹을 만들고 고치고 지우는 요청의 코드 셋과
# 지식베이스를 만드는 요청의 코드 셋과 지식베이스를 삭제하는 요청의 코드 하나를 포함한다).
# `source_unreadable`은 작업 코드이기도 한데 폴더 목록이 부모 폴더를 읽지 못할 때와 원본 읽기가
# 원천을 읽지 못할 때 503으로 낸다. 그 뒤의 둘은 원본을 내는 요청의 코드이고, 그 뒤의 여섯은 운영자
# 계정 관리의 코드이며, 그 뒤의 넷은 백업과 백업 예약을 다루는 요청의 코드이고, 그 뒤의 넷은
# 진단 묶음을 다루는 요청의 코드이고, 그 뒤의 열둘은 평가 세트와 그 질의, 빠진 정답 후보의 추가를
# 다루는 요청의 코드이며, 그 뒤의
# 여섯은 평가 실행을 다루는 요청의 코드이고, 그 뒤의 둘은 평가 일정을 다루는 요청의 코드이며,
# 끝의 넷은 LLM 관련성 판정을 다루는 요청의 코드다.
PROBLEM_ERROR_CODES = frozenset(
    {
        ErrorCode.UNAUTHENTICATED,
        ErrorCode.TOKEN_EXPIRED,
        ErrorCode.FORBIDDEN,
        ErrorCode.VALIDATION_ERROR,
        ErrorCode.DOCUMENT_NOT_FOUND,
        ErrorCode.KNOWLEDGE_BASE_NOT_FOUND,
        ErrorCode.GROUP_NOT_FOUND,
        ErrorCode.GROUP_NAME_TAKEN,
        ErrorCode.GROUP_NOT_EMPTY,
        ErrorCode.GROUP_PROTECTED,
        ErrorCode.KNOWLEDGE_BASE_NAME_TAKEN,
        ErrorCode.MIN_SCORE_REQUIRES_RERANKER,
        ErrorCode.RERANKER_NOT_INSTALLED,
        ErrorCode.KNOWLEDGE_BASE_PROTECTED,
        ErrorCode.JOB_NOT_FOUND,
        ErrorCode.TOKEN_NOT_FOUND,
        ErrorCode.UPLOAD_TOO_LARGE,
        ErrorCode.UNSUPPORTED_MEDIA_TYPE,
        ErrorCode.REINDEX_IN_PROGRESS,
        ErrorCode.SEARCH_UNAVAILABLE,
        ErrorCode.INTERNAL_ERROR,
        ErrorCode.SOURCE_NOT_FOUND,
        ErrorCode.SOURCE_ALREADY_EXISTS,
        ErrorCode.WRONG_SOURCE_KIND,
        ErrorCode.SOURCE_FOLDER_OVERLAP,
        ErrorCode.SYNC_IN_PROGRESS,
        ErrorCode.SYNC_RECORD_NOT_FOUND,
        ErrorCode.SYNC_NOT_RUNNING,
        ErrorCode.SOURCE_DELETED,
        ErrorCode.SOURCE_PROTECTED,
        ErrorCode.SOURCE_NOT_DELETED,
        ErrorCode.SOURCE_CHANGE_IN_PROGRESS,
        ErrorCode.SOURCE_RETENTION_EXPIRED,
        ErrorCode.DOCUMENT_NOT_DELETED,
        ErrorCode.DOCUMENT_NOT_RETRYABLE,
        ErrorCode.FOLDER_NOT_FOUND,
        ErrorCode.SOURCE_UNREADABLE,
        ErrorCode.ORIGINAL_CHANGED,
        ErrorCode.ORIGINAL_UNAVAILABLE,
        ErrorCode.ACCOUNT_NOT_FOUND,
        ErrorCode.ACCOUNT_ALREADY_EXISTS,
        ErrorCode.ACCOUNT_PROTECTED,
        ErrorCode.ACCOUNT_DISABLED,
        ErrorCode.ACCOUNT_LOCKED,
        ErrorCode.LINK_UNUSABLE,
        ErrorCode.BACKUP_NOT_FOUND,
        ErrorCode.BACKUP_IN_PROGRESS,
        ErrorCode.BACKUP_SCHEDULE_NOT_FOUND,
        ErrorCode.BACKUP_SCHEDULE_NAME_TAKEN,
        ErrorCode.DIAGNOSTIC_BUNDLE_NOT_FOUND,
        ErrorCode.DIAGNOSTIC_BUNDLE_IN_PROGRESS,
        ErrorCode.DIAGNOSTIC_FOLDER_UNAVAILABLE,
        ErrorCode.DIAGNOSTIC_BUNDLE_WRITE_FAILED,
        ErrorCode.EVALUATION_SET_NOT_FOUND,
        ErrorCode.EVALUATION_SET_NAME_TAKEN,
        ErrorCode.EVALUATION_QUERY_NOT_FOUND,
        ErrorCode.EVALUATION_CANDIDATE_NOT_FOUND,
        ErrorCode.EVALUATION_QUERY_CHANGED,
        ErrorCode.TOO_MANY_EVIDENCE,
        ErrorCode.TOO_MANY_QUERIES,
        ErrorCode.EVIDENCE_DOCUMENT_NOT_FOUND,
        ErrorCode.PASSAGE_NOT_IN_DOCUMENT,
        ErrorCode.PAGE_NOT_IN_DOCUMENT,
        ErrorCode.CSV_INVALID,
        ErrorCode.CSV_NOT_DECODABLE,
        ErrorCode.EVALUATION_RUN_NOT_FOUND,
        ErrorCode.EVALUATION_SET_EMPTY,
        ErrorCode.KNOWLEDGE_BASE_NOT_INDEXED,
        ErrorCode.EVALUATION_IN_PROGRESS,
        ErrorCode.EVALUATION_NOT_RUNNING,
        ErrorCode.EVALUATION_NOT_COMPLETED,
        ErrorCode.EVALUATION_SCHEDULE_NOT_FOUND,
        ErrorCode.EVALUATION_SCHEDULE_EXISTS,
        ErrorCode.LLM_EXPORT_NOT_ALLOWED,
        ErrorCode.JUDGE_NOT_CONFIGURED,
        ErrorCode.JUDGMENT_IN_PROGRESS,
        ErrorCode.JUDGMENT_NOT_RUNNING,
    }
)


class ConfigurationError(Exception):
    """운영자가 고칠 설정의 오류. 관리 명령이 메시지를 찍고 종료 코드 1로 끝난다. 설정 값은 메시지에
    싣지 않는다(비밀번호가 들 수 있다. 원칙 V). 작업 오류 코드나 HTTP 응답으로 나가는 오류가
    아니라서 오류 코드를 드는 `RagEngineError` 밖에 둔다."""


class DatabaseToolError(Exception):
    """데이터베이스 도구(`pg_dump`, `pg_restore`, `psql`)가 실패했다. `DatabaseTools`가 올린다.
    도구의 이름과 종료 코드만 든다. 도구가 표준 오류에 낸 글에는 접속 주소와 문서의 내용이 들 수
    있어 싣지 않는다(원칙 V, backup-upgrade 명세 "오류 코드와 로그"). `exit_code`가 `None`이면
    도구를 띄우지 못한 것이다. 오류 코드를 드는 `RagEngineError` 밖에 둔다. 응답으로 바꾸는 일은
    부르는 쪽이 한다."""

    def __init__(self, tool: str, exit_code: int | None) -> None:
        if exit_code is None:
            message = f"{tool}를 띄우지 못했다"
        else:
            message = f"{tool}가 종료 코드 {exit_code}로 끝났다"
        super().__init__(message)
        self.tool = tool
        self.exit_code = exit_code


class DatabaseUnreachableError(Exception):
    """데이터베이스에 닿지 못했다. 복원 명령이 덮어쓸 데이터베이스를 읽다가 접속하지 못했을 때
    `RestoreProbe`가 올린다. 드라이버의 오류 글에는 접속 주소가 들 수 있어 옮기지 않는다(원칙 V).
    오류 코드를 드는 `RagEngineError` 밖에 둔다."""


class CopyFailureReason(StrEnum):
    """`SearchCopy`가 요청을 마치지 못한 까닭의 닫힌 목록 여섯."""

    UNREACHABLE = "unreachable"  # 닿지 못했거나 시간 안에 마쳤다는 답이 없다
    BAD_KEY = "bad_key"  # 비밀 키가 다르거나 권한이 모자란다
    NO_SPACE = "no_space"  # 저장소의 디스크에 자리가 없다
    MISSING = "missing"  # 컬렉션이 없다
    INVALID = "invalid"  # 요청에 실은 값이 잘못됐다
    REJECTED = "rejected"  # 그 밖의 거절


# 그 문서의 표시에만 적는 까닭. 다른 문서에서 만난 문서와 상관없는 까닭은 덮지 않고, 채우기만
# 남긴 표시에 적혀도 문서를 '수집 중'으로 친다.
DOCUMENT_COPY_REASONS: Final = frozenset({CopyFailureReason.INVALID, CopyFailureReason.REJECTED})


class SearchCopyError(Exception):
    """검색 사본의 저장소가 요청을 마치지 못했다. `SearchCopy`가 올린다. 까닭과 HTTP 상태 번호만
    든다(답을 받지 못했으면 `status`가 `None`이다). 저장소가 보낸 글에는 요청에 실은 벡터와 낱말이
    되돌아올 수 있어 싣지 않는다(원칙 V). 오류 코드를 드는 `RagEngineError` 밖에 둔다. 무엇을 할지는
    부르는 쪽이 까닭을 보고 정한다."""

    def __init__(
        self, reason: CopyFailureReason, status: int | None = None, *, timed_out: bool = False
    ) -> None:
        answered = "" if status is None else f", HTTP {status}"
        super().__init__(f"검색 사본 요청이 실패했다: {reason.value}{answered}")
        self.reason = reason
        self.status = status
        # 시간 안에 답이 없어 닿지 못한 것인지. 진단 묶음이 닿지 못한 갈래를 가를 때 본다.
        self.timed_out = timed_out


class InvalidScheduleError(ValueError):
    """일정 표현식을 받지 않는다. 칸 수가 다섯이 아니거나 값이 틀리거나 오지 않는 날짜다.
    `ScheduleCalculator`가 올린다. 메시지는 이 저장소가 쓴 글만 담고 라이브러리의 예외 글은 옮기지
    않는다(응답에 옮기지 않는다. source-sync 명세 "일정과 일정 확인"). 오류 코드를 드는
    `RagEngineError` 밖에 둔다. 응답으로 바꾸는 일은 일정을 받는 쪽이 한다."""


class EvaluationSetNameTakenError(Exception):
    """같은 이름의 평가 세트가 이미 있다. `EvaluationSetStore`의 `add`와 `update`가 유일 제약의
    위반을 이 예외로 바꿔 올린다. 응답으로 바꾸는 일은 유스케이스가 한다. 오류 코드를 드는
    `RagEngineError` 밖에 둔다."""


class EvaluationScheduleExistsError(Exception):
    """그 평가 세트와 지식베이스의 짝에 평가 일정이 이미 있다. `EvaluationScheduleStore.add`가 유일
    제약의 위반을 이 예외로 바꿔 올린다. 응답으로 바꾸는 일은 유스케이스가 한다. 오류 코드를 드는
    `RagEngineError` 밖에 둔다."""


class BackupScheduleNameTakenError(Exception):
    """같은 이름의 백업 예약이 이미 있다. `BackupScheduleStore.add`가 유일 제약의 위반을 이 예외로
    바꿔 올린다. 응답으로 바꾸는 일은 예약을 만드는 유스케이스가 한다. 오류 코드를 드는
    `RagEngineError` 밖에 둔다."""


class DocumentAlreadyExistsError(Exception):
    """같은 (원천, 키)의 문서가 이미 있다. `DocumentStore.add`가 유일 제약의 위반을 이 예외로
    바꿔 올린다. 같은 키를 동시에 넣은 수집이 진 쪽에서 받고, 이긴 문서로 갱신을 다시 한다. 응답으로
    나가는 오류가 아니라서 오류 코드를 드는 `RagEngineError` 밖에 둔다."""


class SourceAlreadyExistsError(Exception):
    """같은 이름의 원천이 이미 있다(지운 원천 포함). `Catalog.create_source`가 유일 제약의 위반을
    이 예외로 바꿔 올린다. 응답으로 바꾸는 일은 원천을 만드는 유스케이스가 한다. 오류 코드를 드는
    `RagEngineError` 밖에 둔다."""


class ReaderTokensChanged(Exception):
    """이름이 같은 살아 있는 읽기 토큰이 확인한 뒤 저장하기 전에 달라졌다. `TokenStore`의
    `replace_live_readers`가 아무것도 쓰지 않고 올린다. 오류 코드를 드는 `RagEngineError` 밖에
    둔다."""


class AttemptLostError(Exception):
    """작업 담당 기록의 기한이 끝나 다른 작업자가 가져간 작업의 시도. 작업 행
    조건(`JobQueue.hold_attempt`)이 알린다. 그 시도는 문서에도 작업 행에도 쓰지 않고 버린다. 오류
    코드를 드는 `RagEngineError` 밖에 둔다. 응답이나 작업 결과로 나가는 오류가 아니라 시도를 멈추는
    신호다."""


class RagEngineError(Exception):
    """이 저장소가 올리는 예외의 뿌리. 오류 코드를 든다."""

    def __init__(self, code: ErrorCode, message: str) -> None:
        super().__init__(message)
        self.code = code


class PermanentFailure(RagEngineError):
    """영구 실패. 같은 입력으로 다시 해도 같은 결과라 재시도하지 않는다."""

    def __init__(self, code: ErrorCode, message: str) -> None:
        if code not in PERMANENT_FAILURE_CODES:
            raise ValueError(f"영구 실패의 코드가 아니다: {code}")
        super().__init__(code, message)


class TransientFailure(RagEngineError):
    """일시 실패. 시간이 지나면 풀릴 수 있어 백오프로 다시 예약한다."""

    def __init__(self, code: ErrorCode, message: str) -> None:
        if code not in TRANSIENT_FAILURE_CODES:
            raise ValueError(f"일시 실패의 코드가 아니다: {code}")
        super().__init__(code, message)


class JudgeFailureCategory(StrEnum):
    """판정기가 실패한 갈래. 실행에 코드와 함께 적는다(eval-screen 명세 "LLM 관련성 판정"). LLM이
    돌려준 글은 싣지 않는다."""

    NO_RESPONSE = "no_response"
    AUTHENTICATION = "authentication"
    USAGE_LIMIT = "usage_limit"
    OTHER_REJECTION = "other_rejection"


class JudgeRejected(PermanentFailure):
    """판정기가 요청을 거절했다(`judge_rejected`). 갈래를 든다."""

    def __init__(self, category: JudgeFailureCategory, message: str) -> None:
        super().__init__(ErrorCode.JUDGE_REJECTED, message)
        self.category = category


class JudgeUnavailable(TransientFailure):
    """판정기가 잠시 답하지 않는다(`judge_unavailable`). 갈래를 든다."""

    def __init__(self, category: JudgeFailureCategory, message: str) -> None:
        super().__init__(ErrorCode.JUDGE_UNAVAILABLE, message)
        self.category = category


class RequestError(RagEngineError):
    """요청을 거절하는 오류. HTTP 응답(Problem Details)과 도구 오류의 `code`가 된다."""

    def __init__(self, code: ErrorCode, message: str) -> None:
        if code not in PROBLEM_ERROR_CODES | TOOL_ERROR_CODES:
            raise ValueError(f"요청 오류의 코드가 아니다: {code}")
        super().__init__(code, message)


class SearchUnavailableCause(StrEnum):
    """검색 시험의 503 `search_unavailable`을 화면이 가르는 까닭(qdrant-search 명세 "관리 API").
    `qdrant_refused`는 비밀 키가 다름, 자리가 없음, 그 밖의 거절을 묶는다. 그 밖의 까닭은 이 목록에
    넣지 않는다."""

    QDRANT_UNREACHABLE = "qdrant_unreachable"
    QDRANT_REFUSED = "qdrant_refused"
    SEARCH_COPY_FILLING = "search_copy_filling"
    EMBEDDING_MODEL_CHANGED = "embedding_model_changed"


class SearchUnavailable(RequestError):
    """까닭을 가를 수 있는 `search_unavailable`. `cause`는 관리 API의 검색 시험 응답에만 실리고 MCP
    도구의 오류에는 싣지 않는다(코드와 제목만 간다)."""

    def __init__(self, cause: SearchUnavailableCause, message: str) -> None:
        super().__init__(ErrorCode.SEARCH_UNAVAILABLE, message)
        self.cause = cause


class InvalidArgument(RequestError):
    """검색 입력의 칸 하나가 규칙에 어긋난다. 코드는 `invalid_argument`이고 MCP 도구 오류가 된다.
    `field`는 어긋난 입력 칸의 이름이라, 같은 유스케이스를 부르는 REST 경로(검색 시험)가 그 칸을
    가리키는 422 `validation_error`로 옮길 수 있다."""

    def __init__(self, field: str, message: str) -> None:
        super().__init__(ErrorCode.INVALID_ARGUMENT, message)
        self.field = field


class GroupNameTakenError(Exception):
    """같은 이름의 그룹이 이미 있다. `Catalog.create_group`과 `Catalog.update_group`이 유일 제약의
    위반을 이 예외로 바꿔 올린다. 응답으로 바꾸는 일은 그룹을 만들고 고치는 유스케이스가 한다. 오류
    코드를 드는 `RagEngineError` 밖에 둔다."""


class KnowledgeBaseNameTakenError(Exception):
    """같은 이름의 지식베이스가 이미 있다. `Catalog.create_knowledge_base`가 유일 제약의 위반을 이
    예외로 바꿔 올린다. 응답으로 바꾸는 일은 지식베이스를 만드는 유스케이스가 한다."""


class GroupNotEmptyError(RequestError):
    """문서나 원천이 남은 그룹의 삭제를 거절한다. 응답은 409 `group_not_empty`이고 남은 것의 수 넷과
    보관 기간이 가장 늦게 끝나는 때를 본문에 싣는다(group-kb 명세 "관리 API")."""

    def __init__(
        self,
        *,
        document_count: int,
        deleted_document_count: int,
        source_count: int,
        deleted_source_count: int,
        retention_ends_at: datetime | None,
    ) -> None:
        super().__init__(ErrorCode.GROUP_NOT_EMPTY, "그룹에 문서나 원천이 남아 있다")
        self.document_count = document_count
        self.deleted_document_count = deleted_document_count
        self.source_count = source_count
        self.deleted_source_count = deleted_source_count
        self.retention_ends_at = retention_ends_at


class TooManyQueriesError(RequestError):
    """평가 세트의 질의 수가 상한을 넘게 되는 추가를 거절한다. 응답은 422 `too_many_queries`이고
    상한과 넘은 수를 본문에 싣는다(eval-screen 명세 "관리 API")."""

    def __init__(self, *, max_queries: int, excess: int) -> None:
        super().__init__(
            ErrorCode.TOO_MANY_QUERIES, "평가 세트의 질의 수가 상한을 넘게 되어 추가하지 않았다"
        )
        self.max_queries = max_queries
        self.excess = excess


class EvidenceRefusedError(RequestError):
    """새로 적은 기대 근거가 지금 문서와 맞지 않아 질의를 저장하지 않았다. 응답은 422이고
    `evidence_index`(요청에 적은 기대 근거의 자리. 0부터 센다)를 본문에 싣는다. 적은 글귀는
    싣지 않는다(원칙 V)."""

    def __init__(self, code: ErrorCode, message: str, *, evidence_index: int) -> None:
        super().__init__(code, message)
        self.evidence_index = evidence_index


class CsvInvalidError(RequestError):
    """CSV에 틀린 줄이 있어 아무것도 저장하지 않았다. 응답은 422 `csv_invalid`이고 틀린 곳의
    목록(처음 100곳)과 틀린 곳의 수, 틀린 줄의 수를 본문에 싣는다(eval-screen 명세 "CSV")."""

    def __init__(
        self, *, line_errors: Sequence[CsvLineError], error_count: int, bad_line_count: int
    ) -> None:
        super().__init__(ErrorCode.CSV_INVALID, "CSV에 틀린 줄이 있어 저장하지 않았다")
        self.line_errors = tuple(line_errors)
        self.error_count = error_count
        self.bad_line_count = bad_line_count


class EvaluationInProgressError(RequestError):
    """대기 중이거나 도는 평가가 있어 평가 세트나 지식베이스의 삭제를 거절한다. 응답은 409
    `evaluation_in_progress`이고 삭제를 막는 실행의 UUID를 본문에 싣는다(eval-screen 명세 "관리
    API")."""

    def __init__(self, run_ids: tuple[UUID, ...]) -> None:
        super().__init__(
            ErrorCode.EVALUATION_IN_PROGRESS, "대기 중이거나 도는 평가가 있어 삭제할 수 없다"
        )
        self.run_ids = run_ids


class InvalidInput(RequestError):
    """입력 값 하나가 규칙에 어긋난다. 응답은 422 `validation_error`이고 `loc`이 어느 입력인지
    가리킨다(`loc`은 입력 칸의 이름이고 요청의 어느 자리인지는 바깥 층이 붙인다)."""

    def __init__(self, loc: tuple[str | int, ...], kind: str, message: str) -> None:
        super().__init__(ErrorCode.VALIDATION_ERROR, message)
        self.loc = loc
        self.kind = kind
