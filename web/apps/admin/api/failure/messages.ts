// 오류 코드마다 사람의 말(admin 명세 "오류 코드"). 서버의 Problem Details 는 `code` 를 싣고, 화면은 그 코드의 말을 보인다.
// 모르는 코드(서버가 화면보다 먼저 새 코드를 낸 때)는 서버가 준 제목과 문구(`title`, `detail`)를 그대로 보인다. 말투는
// -습니다, 권하는 말은 -세요다(그려 둔 보드의 규칙).
//
// 키는 계약의 `ErrorCode` 이고 값은 그 코드를 만난 운영자가 읽을 말이다. 계약(`openapi.json`)의 코드가 모두 말을 가졌는지는
// `messages.test.ts` 가 계약과 맞대어 본다. 서버에 코드를 더하는 티켓은 여기에 그 코드의 말을 더해야 그 시험이 초록이다.
// 화면이 코드를 직접 맞대는 자리(로그인 실패의 하나뿐인 문구 따위)는 여기를 거치지 않는다.

/** 서버에 닿지 못했을 때(응답이 없거나 Problem Details 가 아닌 응답)의 문구. */
export const UNREACHABLE = "서버에 닿지 못했습니다. 잠시 뒤에 다시 하세요.";

const MESSAGES: Readonly<Record<string, string>> = {
  // 로그인과 권한.
  unauthenticated: "로그인이 필요합니다.",
  token_expired: "토큰이 끝났습니다. 새 토큰을 받으세요.",
  forbidden: "이 계정으로는 할 수 없습니다.",
  // 입력.
  validation_error: "입력한 값이 맞지 않습니다. 표시된 칸을 고치세요.",
  invalid_argument: "입력한 값이 맞지 않습니다. 표시된 칸을 고치세요.",
  upload_too_large: "파일이 너무 커서 올릴 수 없습니다.",
  unsupported_media_type: "이 형식의 파일은 올릴 수 없습니다.",
  // 없는 것.
  document_not_found: "문서를 찾을 수 없습니다.",
  knowledge_base_not_found: "지식베이스를 찾을 수 없습니다.",
  group_not_found: "그룹을 찾을 수 없습니다.",
  evaluation_set_not_found: "평가 세트를 찾을 수 없습니다.",
  evaluation_set_name_taken: "같은 이름의 평가 세트가 이미 있습니다.",
  evaluation_query_not_found: "평가 세트에서 질의를 찾을 수 없습니다.",
  evaluation_candidate_not_found: "빠진 정답 후보를 찾을 수 없습니다. 목록을 다시 확인하세요.",
  evaluation_query_changed:
    "평가 세트가 그사이 바뀌어 이 질의를 찾지 못했습니다. 평가 세트에서 직접 추가하세요.",
  too_many_evidence:
    "질의 하나의 기대 근거는 20개까지입니다. 평가 세트에서 이 질의의 기대 근거를 줄인 뒤 추가하세요.",
  evaluation_run_not_found: "평가 실행을 찾을 수 없습니다.",
  // 평가를 시작하는 요청의 거절과 삭제의 거절(eval-screen 09).
  evaluation_set_empty: "평가 세트에 질의가 없어 평가를 시작할 수 없습니다. 질의를 먼저 넣으세요.",
  knowledge_base_not_indexed:
    "색인된 버전이 없는 지식베이스라 평가를 시작할 수 없습니다. 색인이 끝난 뒤에 하세요.",
  evaluation_in_progress:
    "대기 중이거나 도는 평가나 판정이 있어 삭제할 수 없습니다. 취소하거나 끝난 뒤에 삭제하세요.",
  evaluation_not_completed:
    "평가가 끝까지 돌지 않아 질의의 결과가 없습니다. 평가가 끝난 뒤에 다시 여세요.",
  evaluation_not_running:
    "이미 끝났거나 취소한 평가라 취소할 수 없습니다. 목록을 새로 고쳐 보세요.",
  evaluation_schedule_not_found: "그 평가 일정이 이미 없습니다. 목록을 새로 고쳐 보세요.",
  evaluation_schedule_exists:
    "이 평가 세트와 지식베이스에는 일정이 이미 있습니다. 있는 일정을 고치세요.",
  too_many_queries: "평가 세트의 질의 수가 상한을 넘어 추가할 수 없습니다.",
  // 새로 적은 기대 근거가 지금 문서와 맞지 않아 질의를 저장하지 않은 거절(eval-screen 05). 어느 기대 근거인지는 응답 본문의 다른
  // 칸(`evidence_index`)에 실린다.
  evidence_document_not_found:
    "기대 근거로 적은 문서를 찾을 수 없습니다. 원천과 문서 키를 확인하세요.",
  passage_not_in_document: "기대 근거로 적은 글귀가 그 문서에 없습니다.",
  page_not_in_document: "기대 근거로 적은 쪽이 그 문서에 없습니다.",
  // CSV 로 올리기의 거절(eval-screen 06). 틀린 줄의 목록은 응답 본문의 다른 칸(`line_errors`)에 실린다.
  csv_invalid: "CSV에 틀린 줄이 있어 저장하지 않았습니다. 틀린 곳을 고쳐 다시 올리세요.",
  csv_not_decodable:
    "파일의 글자를 읽지 못해 저장하지 않았습니다. 엑셀에서 'CSV UTF-8'로 저장해 다시 올리세요.",
  // 그룹을 만들고 고치고 지울 때의 거절(group-kb 05). 지울 때 남은 것의 수는 응답 본문의 다른 칸에 실려 창이 따로 보인다.
  group_name_taken: "같은 이름의 그룹이 이미 있습니다.",
  group_not_empty: "문서나 원천이 남은 그룹은 삭제할 수 없습니다. 비운 뒤에 삭제하세요.",
  group_protected: "기본 그룹은 삭제할 수 없습니다.",
  // 지식베이스를 생성할 때의 거절(group-kb 06). 리랭커 규칙은 값이 맞아도 설정끼리 어긋난 것이라 422 지만 화면이 칸 아래에 따로 말한다.
  knowledge_base_name_taken: "같은 이름의 지식베이스가 이미 있습니다.",
  min_score_requires_reranker:
    "최소 점수 기본값이 있는 지식베이스는 리랭커를 끌 수 없습니다. 최소 점수 기본값을 비우거나 리랭커를 켜 두세요.",
  reranker_not_installed: "설치에 리랭커 서버가 없습니다.",
  // 지식베이스를 삭제할 때의 거절(group-kb 10).
  knowledge_base_protected: "기본 지식베이스는 삭제할 수 없습니다.",
  job_not_found: "작업을 찾을 수 없습니다.",
  token_not_found: "토큰을 찾을 수 없습니다.",
  source_not_found: "원천을 찾을 수 없습니다.",
  sync_record_not_found: "동기화 기록을 찾을 수 없습니다.",
  folder_not_found: "폴더를 찾을 수 없습니다.",
  // 지금은 할 수 없는 것(409).
  reindex_in_progress: "재색인이 아직 끝나지 않았습니다. 끝난 뒤에 다시 하세요.",
  source_already_exists: "같은 이름의 원천이 이미 있습니다.",
  wrong_source_kind: "이 갈래의 원천에는 할 수 없는 일입니다.",
  source_folder_overlap: "다른 원천이 쓰는 폴더와 겹칩니다.",
  sync_in_progress: "이 원천의 동기화가 이미 돌고 있습니다.",
  sync_not_running: "돌고 있는 동기화가 아닙니다.",
  source_deleted: "지운 원천입니다.",
  source_protected: "기본으로 있는 원천이라 지울 수 없습니다.",
  source_not_deleted: "지우지 않은 원천입니다.",
  source_change_in_progress:
    "앞선 지우기, 복구, 그룹 옮기기가 아직 끝나지 않았습니다. 잠시 뒤에 다시 하세요.",
  source_retention_expired: "보관 기간이 지나 복구할 수 없습니다.",
  document_not_deleted: "지우지 않은 문서입니다.",
  document_not_retryable:
    "실패하거나 건너뛴 문서만 다시 수집할 수 있습니다. 그사이 상태가 바뀌었을 수 있습니다.",
  // 원본(admin 18). 원천에서 가져온 문서의 파일은 원천에 있어, 동기화 뒤에 바뀌거나 사라질 수 있다.
  original_changed:
    "원천의 파일이 마지막 동기화 뒤에 바뀌었거나 사라졌습니다. 다음 동기화가 반영합니다.",
  original_unavailable: "임시 삭제한 문서라 원본을 볼 수 없습니다. 문서를 복구한 뒤에 다시 여세요.",
  // 계정과 비밀번호 링크(admin 06).
  account_not_found: "그 이름의 계정을 찾을 수 없습니다.",
  account_already_exists: "같은 이름의 계정이 이미 있습니다.",
  account_protected: "시스템 관리자의 계정에는 할 수 없는 일입니다.",
  account_disabled: "비활성 계정이라 할 수 없습니다.",
  account_locked:
    "계정이 잠시 잠겨 있습니다. 잠시 뒤에 다시 하거나 시스템 관리자에게 잠금을 풀어 달라고 하세요.",
  link_unusable: "이 링크는 더 쓸 수 없습니다.",
  backup_not_found: "그 백업이 이미 없습니다. 목록을 새로 고쳐 보세요.",
  backup_in_progress: "지금 만들고 있는 백업입니다. 끝난 뒤에 지울 수 있습니다.",
  backup_schedule_not_found: "그 예약이 이미 없습니다. 목록을 새로 고쳐 보세요.",
  backup_schedule_name_taken: "같은 이름의 예약이 이미 있습니다. 다른 이름으로 생성하세요.",
  diagnostic_bundle_not_found: "그 진단 묶음이 이미 없습니다. 목록을 새로 고쳐 보세요.",
  diagnostic_bundle_in_progress:
    "이미 진단 묶음을 생성하는 중입니다. 잠시 뒤 '새로 고침'을 누르세요.",
  diagnostic_folder_unavailable:
    "진단 묶음을 둘 폴더가 없습니다. compose.yaml을 새 배포 파일 묶음의 것으로 바꾸세요. 이미 바꿨다면 서버가 진단 묶음 볼륨에 쓸 수 있는지 보세요.",
  diagnostic_bundle_write_failed:
    "진단 묶음 파일을 쓰지 못했습니다. 서버의 디스크에 남은 자리가 있는지 보세요.",
  // 서버가 일을 못 한 것.
  source_unreadable: "원천의 폴더를 읽을 수 없습니다. 폴더가 연결돼 있는지 확인하세요.",
  search_unavailable: "지금은 검색을 쓸 수 없습니다. 잠시 뒤에 다시 하세요.",
  internal_error: "서버에 문제가 생겼습니다. 잠시 뒤에 다시 하세요.",
  // 문서를 읽고 색인하다 실패한 사유(문서와 작업에 적힌다).
  parse_timeout: "문서를 읽는 데 시간이 너무 오래 걸려 멈췄습니다.",
  parse_memory_exceeded: "문서를 읽다가 메모리가 모자라 멈췄습니다.",
  parse_failed: "문서를 읽지 못했습니다. 파일이 깨졌거나 읽을 수 없는 모양일 수 있습니다.",
  too_many_pages: "쪽수가 너무 많아 읽지 않았습니다.",
  document_too_large: "문서가 너무 커서 읽지 않았습니다.",
  compressed_too_large: "압축을 풀면 너무 커져서 읽지 않았습니다.",
  encrypted_document: "암호가 걸린 문서라 읽을 수 없어 건너뛰었습니다.",
  embedding_rejected: "임베딩 서버가 이 문서의 글을 받아 주지 않았습니다.",
  embedding_dimension_mismatch: "임베딩 결과의 차원이 색인과 맞지 않습니다.",
  embedding_unavailable: "임베딩 서버에 닿지 못했습니다. 서버가 돌고 있는지 확인하세요.",
  database_unavailable: "데이터베이스에 닿지 못했습니다. 잠시 뒤에 다시 하세요.",
  blob_store_error: "원본 파일을 두는 저장소에 문제가 있습니다.",
  worker_lost: "작업하던 작업자가 멈췄습니다. 다시 시도하세요.",
  // 평가 실행이 실패한 까닭(eval-screen 09).
  index_version_changed:
    "평가하는 동안 색인 버전이 바뀌어 평가를 멈췄습니다. 평가를 다시 시작하세요.",
  reranker_unavailable: "리랭커 서버에 닿지 못했습니다. 서버가 돌고 있는지 확인하세요.",
  reranker_rejected: "리랭커 서버가 요청을 거절했습니다. 리랭커 설정을 확인하세요.",
  search_copy_unavailable:
    "검색에 쓰는 Qdrant를 쓸 수 없었습니다. Qdrant가 돌고 있는지 확인한 뒤 다시 하세요.",
  evaluation_cancelled: "취소하거나 삭제한 평가라 작업을 닫았습니다.",
  evaluation_settings_changed:
    "평가하는 동안 리랭커 설정이나 검색 후보 수가 바뀌어 평가를 멈췄습니다. 평가를 다시 시작하세요.",
  // 백업이 끝나기 전에 만들던 쪽이 멈췄다(백업 폴더에 반쯤 쓴 파일은 치웠다).
  interrupted: "백업이 끝나기 전에 끊겼습니다. 다시 백업하세요.",
  // 백업을 만들다 실패한 사유(백업 폴더의 실패 기록과 작업에 적힌다).
  database_unreachable:
    "백업하다가 데이터베이스에 닿지 못했습니다. 데이터베이스가 돌고 있는지 확인하고 다시 백업하세요.",
  dump_failed:
    "데이터베이스를 덤프하는 도구가 실패했습니다. 서버 기계에서 `rag-engine backup create`를 쳐 도구가 낸 글을 확인하세요.",
  blob_copy_failed:
    "올린 원본 파일을 읽지 못해 백업을 마치지 못했습니다. 데이터 폴더의 파일 권한을 확인하고 다시 백업하세요.",
  no_space:
    "백업 폴더에 남은 자리가 모자라 백업하지 못했습니다. 오래된 백업을 지우거나 자리를 늘린 뒤 다시 백업하세요.",
  write_failed:
    "백업 파일을 쓰지 못했습니다. 백업 폴더를 쓸 수 있는 상태인지 확인하고 다시 백업하세요.",
  // 백업 파일로 복원하면서 닫은 작업의 사유(복원 명령이 작업에 적는다). 백업과 평가의 작업에 남는다.
  restore_cancelled: "백업 파일로 복원하면서 닫았습니다. 필요하면 다시 시작하세요.",
  // 원천을 동기화하다 실패한 사유(동기화 기록에 적힌다).
  sync_cancelled: "동기화를 취소했습니다.",
  source_changed: "읽는 동안 원본이 바뀌었습니다. 다시 동기화하세요.",
  nothing_accepted: "받아들인 문서가 하나도 없습니다.",
  source_path_rejected: "원천이 허용하지 않는 경로라 읽지 않았습니다.",
  connector_unavailable: "원천에 연결하지 못했습니다. 연결 설정과 원천의 상태를 확인하세요.",
  connector_error: "원천을 읽는 중에 오류가 났습니다.",
  // LLM 관련성 판정(eval-screen 23). 앞의 둘은 걸 때의 거절이자 판정 작업이 닫는 까닭이고, 판정 서버의 둘은 판정 작업이
  // 실패한 까닭이다.
  llm_export_not_allowed:
    "이 지식베이스는 LLM으로 내보내기를 허용하지 않습니다. 지식베이스 설정에서 허용한 뒤 다시 하세요.",
  judge_not_configured: "판정할 LLM이 설정되어 있지 않습니다. 서버와 작업자의 설정을 확인하세요.",
  judgment_in_progress: "이 평가의 판정이 이미 대기 중이거나 돌고 있습니다.",
  judgment_not_running:
    "대기 중이거나 도는 판정이 아니라 취소할 수 없습니다. 화면을 새로 고쳐 보세요.",
  judge_unavailable: "판정 서버에 닿지 못했습니다.",
  judge_rejected: "판정 서버가 요청을 받아 주지 않았습니다.",
};

/** 이 코드의 말. 모르는 코드이면 null 이다. */
export function messageOfCode(code: string): string | null {
  return Object.hasOwn(MESSAGES, code) ? (MESSAGES[code] ?? null) : null;
}

/** 말을 가진 코드들. 계약의 코드와 맞대는 시험이 쓴다. */
export function codesWithMessages(): readonly string[] {
  return Object.keys(MESSAGES);
}
