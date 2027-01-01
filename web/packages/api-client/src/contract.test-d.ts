// 생성 API 코드의 타입 테스트. tsc 가 판정한다(`pnpm run typecheck`). 서버가 경로나 오퍼레이션 이름을 바꾸고
// 계약 파일과 생성물을 다시 만들면 아래 목록이 어긋나 화면의 타입 검사가 컴파일에서 실패한다. 고칠 자리가
// 컴파일러 앞에 선다(admin 02, 명세 스토리 65). 서버에 경로를 더하는 티켓은 이 목록에 줄을 함께 더한다.

import { expectTypeOf } from "vitest";
import type { components, operations, paths } from "./index";

// 오퍼레이션 이름은 사람이 정한 `operation_id` 다. 함수 이름을 고쳐도 이 이름은 그대로여야 한다.
expectTypeOf<keyof operations>().toEqualTypeOf<
  | "get_health"
  | "log_in"
  | "refresh_login"
  | "log_out"
  | "get_me"
  | "get_setup"
  | "set_password_by_link"
  | "change_my_password"
  | "list_accounts"
  | "create_account"
  | "create_password_link"
  | "set_account_active"
  | "unlock_account"
  | "list_backups"
  | "create_backup"
  | "delete_backup"
  | "list_backup_schedules"
  | "create_backup_schedule"
  | "update_backup_schedule"
  | "enable_backup_schedule"
  | "disable_backup_schedule"
  | "delete_backup_schedule"
  | "preview_backup_schedule"
  | "get_backup_status"
  | "get_release_info"
  | "list_diagnostic_bundles"
  | "create_diagnostic_bundle"
  | "download_diagnostic_bundle"
  | "delete_diagnostic_bundle"
  | "list_tokens"
  | "create_token"
  | "delete_token"
  | "get_job"
  | "list_jobs"
  | "get_dashboard"
  | "search_documents"
  | "list_groups"
  | "create_group"
  | "get_group"
  | "update_group"
  | "delete_group"
  | "get_document"
  | "list_documents"
  | "restore_document"
  | "reingest_document"
  | "reingest_failed_documents"
  | "get_document_original"
  | "list_document_chunks"
  | "get_document_content"
  | "list_source_folders"
  | "create_source"
  | "list_sources"
  | "get_source"
  | "delete_source"
  | "update_source"
  | "restore_source"
  | "check_source"
  | "sync_source"
  | "list_sync_records"
  | "get_sync_record"
  | "cancel_sync"
  | "pause_source"
  | "resume_source"
  | "list_knowledge_bases"
  | "create_knowledge_base"
  | "get_knowledge_base"
  | "update_knowledge_base"
  | "delete_knowledge_base"
  | "reindex_knowledge_base"
  | "add_knowledge_base_group"
  | "remove_knowledge_base_group"
  | "ingest_document"
  | "delete_ingested_document"
  | "list_evaluation_sets"
  | "create_evaluation_set"
  | "get_evaluation_set"
  | "update_evaluation_set"
  | "delete_evaluation_set"
  | "list_evaluation_queries"
  | "create_evaluation_query"
  | "get_evaluation_query"
  | "update_evaluation_query"
  | "delete_evaluation_query"
  | "preview_evaluation_query_style"
  | "get_evaluation_options"
  | "import_evaluation_set"
  | "import_evaluation_queries"
  | "export_evaluation_set"
  | "start_evaluation"
  | "start_evaluation_judgment"
  | "cancel_evaluation_judgment"
  | "list_evaluation_runs"
  | "get_evaluation_run"
  | "cancel_evaluation"
  | "delete_evaluation_run"
  | "list_evaluation_run_queries"
  | "get_evaluation_run_query"
  | "list_evaluation_candidates"
  | "add_evaluation_candidate_evidence"
  | "set_evaluation_baseline"
  | "list_evaluation_pairs"
  | "get_evaluation_pair"
  | "compare_evaluations"
  | "create_evaluation_schedule"
  | "update_evaluation_schedule"
  | "delete_evaluation_schedule"
  | "preview_evaluation_schedule"
  | "list_evaluation_attention"
>();

expectTypeOf<keyof paths>().toEqualTypeOf<
  | "/health"
  | "/api/v1/auth/login"
  | "/api/v1/auth/refresh"
  | "/api/v1/auth/logout"
  | "/api/v1/auth/me"
  | "/api/v1/auth/setup"
  | "/api/v1/auth/set-password"
  | "/api/v1/auth/password"
  | "/api/v1/accounts"
  | "/api/v1/accounts/{name}/link"
  | "/api/v1/accounts/{name}/active"
  | "/api/v1/accounts/{name}/unlock"
  | "/api/v1/admin/backups"
  | "/api/v1/admin/backups/{name}"
  | "/api/v1/admin/backup-schedules"
  | "/api/v1/admin/backup-schedules/{name}"
  | "/api/v1/admin/backup-schedules/{name}/enable"
  | "/api/v1/admin/backup-schedules/{name}/disable"
  | "/api/v1/admin/backup-schedule-previews"
  | "/api/v1/admin/backup-status"
  | "/api/v1/admin/release"
  | "/api/v1/admin/diagnostic-bundles"
  | "/api/v1/admin/diagnostic-bundles/{name}"
  | "/api/v1/admin/tokens"
  | "/api/v1/admin/tokens/{token_id}"
  | "/api/v1/admin/jobs/{job_id}"
  | "/api/v1/admin/jobs"
  | "/api/v1/admin/dashboard"
  | "/api/v1/admin/search"
  | "/api/v1/admin/groups"
  | "/api/v1/admin/groups/{group_id}"
  | "/api/v1/admin/documents/{document_id}"
  | "/api/v1/admin/documents"
  | "/api/v1/admin/documents/{document_id}/restore"
  | "/api/v1/admin/documents/{document_id}/reingest"
  | "/api/v1/admin/documents/reingest-failed"
  | "/api/v1/admin/documents/{document_id}/original"
  | "/api/v1/admin/documents/{document_id}/chunks"
  | "/api/v1/admin/documents/{document_id}/content"
  | "/api/v1/admin/source-folders"
  | "/api/v1/admin/sources"
  | "/api/v1/admin/sources/{name}"
  | "/api/v1/admin/sources/{name}/restore"
  | "/api/v1/admin/sources/{name}/check"
  | "/api/v1/admin/sources/{name}/sync"
  | "/api/v1/admin/sources/{name}/sync-records"
  | "/api/v1/admin/sources/{name}/sync-records/{record_id}"
  | "/api/v1/admin/sources/{name}/sync-records/{record_id}/cancel"
  | "/api/v1/admin/sources/{name}/pause"
  | "/api/v1/admin/sources/{name}/resume"
  | "/api/v1/admin/knowledge-bases"
  | "/api/v1/admin/knowledge-bases/{knowledge_base_id}"
  | "/api/v1/admin/knowledge-bases/{knowledge_base_id}/reindex"
  | "/api/v1/admin/knowledge-bases/{knowledge_base_id}/groups/{group_id}"
  | "/api/v1/ingest/documents"
  | "/api/v1/admin/evaluation-sets"
  | "/api/v1/admin/evaluation-sets/{set_id}"
  | "/api/v1/admin/evaluation-sets/{set_id}/queries"
  | "/api/v1/admin/evaluation-sets/{set_id}/queries/{query_id}"
  | "/api/v1/admin/evaluation-query-style-preview"
  | "/api/v1/admin/evaluation-options"
  | "/api/v1/admin/evaluation-sets/imports"
  | "/api/v1/admin/evaluation-sets/{set_id}/imports"
  | "/api/v1/admin/evaluation-sets/{set_id}/export"
  | "/api/v1/admin/evaluation-runs"
  | "/api/v1/admin/evaluation-runs/{run_id}"
  | "/api/v1/admin/evaluation-runs/{run_id}/cancel"
  | "/api/v1/admin/evaluation-runs/{run_id}/judgment"
  | "/api/v1/admin/evaluation-runs/{run_id}/judgment/cancel"
  | "/api/v1/admin/evaluation-runs/{run_id}/queries"
  | "/api/v1/admin/evaluation-runs/{run_id}/queries/{run_query_id}"
  | "/api/v1/admin/evaluation-runs/{run_id}/baseline"
  | "/api/v1/admin/evaluation-runs/{run_id}/candidates"
  | "/api/v1/admin/evaluation-runs/{run_id}/candidates/{hit_id}/evidence"
  | "/api/v1/admin/evaluation-pairs"
  | "/api/v1/admin/evaluation-pairs/{set_id}/{knowledge_base_id}"
  | "/api/v1/admin/evaluation-schedules"
  | "/api/v1/admin/evaluation-schedules/{schedule_id}"
  | "/api/v1/admin/evaluation-schedules/preview"
  | "/api/v1/admin/evaluation-attention"
  | "/api/v1/admin/evaluation-comparisons"
>();

// 서버가 응답의 칸 이름을 바꾸면 화면이 읽는 자리에서 컴파일이 실패한다. 칸 하나를 골라 이름을 고정한다.
// 칸의 값 모양까지 고정하지 않는다. 그 모양은 생성물이 그대로 따라가고 화면이 읽는 자리가 판정한다.
expectTypeOf<keyof components["schemas"]["IssuedTokenResponse"]>().toEqualTypeOf<
  "id" | "name" | "role" | "knowledge_bases" | "expires_at" | "revoked_at" | "created_at" | "token"
>();
expectTypeOf<keyof components["schemas"]["TokenListResponse"]>().toEqualTypeOf<"tokens">();
// 목록의 토큰은 회수한 시각을 싣는다. 회수한 토큰도 목록에 남아 화면이 그 칸으로 가른다(티켓 12).
expectTypeOf<components["schemas"]["TokenSummary"]["revoked_at"]>().toEqualTypeOf<string | null>();

// 그룹과 지식베이스는 이름이 아니라 UUID로 가리킨다(group-kb 02). 응답이 그 UUID를 싣는다.
// 기본 그룹은 이름이 아니라 `is_default` 표시로 찾는다(group-kb 03).
expectTypeOf<keyof components["schemas"]["GroupResponse"]>().toEqualTypeOf<
  | "id"
  | "name"
  | "description"
  | "is_default"
  | "knowledge_bases"
  | "document_count"
  | "source_count"
>();
expectTypeOf<components["schemas"]["GroupResponse"]["is_default"]>().toEqualTypeOf<boolean>();
// 그룹 하나의 응답은 삭제 창이 쓰는 수와 보관 기간이 끝나는 때를 더 싣는다(group-kb 05). 없으면 `null`이다.
expectTypeOf<keyof components["schemas"]["GroupDetailResponse"]>().toEqualTypeOf<
  | keyof components["schemas"]["GroupResponse"]
  | "deleted_document_count"
  | "deleted_source_count"
  | "retention_ends_at"
>();
expectTypeOf<components["schemas"]["GroupDetailResponse"]["retention_ends_at"]>().toEqualTypeOf<
  string | null
>();
expectTypeOf<keyof components["schemas"]["KnowledgeBaseRefResponse"]>().toEqualTypeOf<
  "id" | "name"
>();
// 삭제가 거부된 응답(`group_not_empty`)은 남은 것의 수 넷과 날짜를 싣는다.
expectTypeOf<keyof components["schemas"]["GroupNotEmptyProblem"]>().toEqualTypeOf<
  | keyof components["schemas"]["ProblemDetails"]
  | "document_count"
  | "deleted_document_count"
  | "source_count"
  | "deleted_source_count"
  | "retention_ends_at"
>();
expectTypeOf<components["schemas"]["KnowledgeBaseResponse"]["id"]>().toEqualTypeOf<string>();
expectTypeOf<
  components["schemas"]["KnowledgeBaseResponse"]["is_default"]
>().toEqualTypeOf<boolean>();
// 토큰 범위의 지운 지식베이스는 UUID만 남고 이름이 `null`이다.
expectTypeOf<keyof components["schemas"]["ScopedKnowledgeBaseResponse"]>().toEqualTypeOf<
  "id" | "name"
>();
expectTypeOf<components["schemas"]["ScopedKnowledgeBaseResponse"]["name"]>().toEqualTypeOf<
  string | null
>();
expectTypeOf<components["schemas"]["TokenSummary"]["knowledge_bases"]>().toEqualTypeOf<
  components["schemas"]["ScopedKnowledgeBaseResponse"][]
>();
expectTypeOf<components["schemas"]["IssueTokenRequest"]["knowledge_bases"]>().toEqualTypeOf<
  string[] | undefined
>();

// 백업 목록의 줄은 빈 값을 칸마다 `null`로 싣고 칸은 늘 있다(backup-upgrade 08). 상태는 셋이다.
expectTypeOf<keyof components["schemas"]["BackupResponse"]>().toEqualTypeOf<
  "name" | "status" | "started_at" | "trigger" | "schedule_name" | "size_bytes" | "failure"
>();
expectTypeOf<components["schemas"]["BackupResponse"]["status"]>().toEqualTypeOf<
  "complete" | "failed" | "running"
>();

// 백업 경고는 대시보드 응답과 백업 상태 경로가 같은 모양을 쓴다. 종류는 셋이고 빈 값은 칸마다 `null`로 싣는다(backup-upgrade 12).
expectTypeOf<keyof components["schemas"]["BackupStatusResponse"]>().toEqualTypeOf<
  "warnings" | "timezone"
>();
expectTypeOf<keyof components["schemas"]["BackupWarningResponse"]>().toEqualTypeOf<
  "kind" | "schedule_name" | "at" | "code" | "required_bytes" | "free_bytes" | "more"
>();
expectTypeOf<components["schemas"]["BackupWarningResponse"]["kind"]>().toEqualTypeOf<
  "latest_failed" | "missed" | "none_enabled"
>();
expectTypeOf<components["schemas"]["DashboardResponse"]["backup"]>().toEqualTypeOf<
  components["schemas"]["BackupStatusResponse"]
>();

// 릴리스 정보는 릴리스 번호와, 계약마다 이름과 버전을 적은 목록이다(diag-bundle 02).
expectTypeOf<keyof components["schemas"]["ReleaseInfoResponse"]>().toEqualTypeOf<
  "release" | "contracts"
>();
expectTypeOf<keyof components["schemas"]["ContractVersionResponse"]>().toEqualTypeOf<
  "name" | "version"
>();

// 진단 묶음의 목록은 묶음 목록, 남기는 개수, 일정 시간대, 가장 최근 묶음의 점검 결과다. 점검 결과의 `details`와
// 사실 칸은 싣지 않는다. 가장 최근 묶음을 읽지 못하면 `checks` 만 `null` 이다(diag-bundle 12).
expectTypeOf<keyof components["schemas"]["DiagnosticBundleListResponse"]>().toEqualTypeOf<
  "diagnostic_bundles" | "retention" | "timezone" | "latest"
>();
expectTypeOf<keyof components["schemas"]["DiagnosticBundleResponse"]>().toEqualTypeOf<
  "name" | "created_at" | "created_via" | "size_bytes"
>();
expectTypeOf<keyof components["schemas"]["LatestDiagnosticBundleResponse"]>().toEqualTypeOf<
  "name" | "created_at" | "checks"
>();
expectTypeOf<components["schemas"]["LatestDiagnosticBundleResponse"]["checks"]>().toEqualTypeOf<
  components["schemas"]["DiagnosticCheckResponse"][] | null
>();
expectTypeOf<keyof components["schemas"]["DiagnosticCheckResponse"]>().toEqualTypeOf<
  "name" | "status" | "code" | "message"
>();
expectTypeOf<components["schemas"]["DiagnosticCheckResponse"]["status"]>().toEqualTypeOf<
  "ok" | "problem" | "unchecked" | "unused"
>();
expectTypeOf<components["schemas"]["DiagnosticBundleResponse"]["created_via"]>().toEqualTypeOf<
  "screen" | "command"
>();
expectTypeOf<keyof components["schemas"]["DiagnosticBundleCreatedResponse"]>().toEqualTypeOf<
  "name" | "created_at" | "created_via" | "size_bytes" | "checks"
>();

// 요청 본문의 기본값이 있는 칸은 보내지 않아도 된다. 서버는 `{"reread": true}` 하나만 받는다.
expectTypeOf<{ reread: true }>().toExtend<components["schemas"]["SyncRequest"]>();
expectTypeOf<Record<string, never>>().toExtend<components["schemas"]["SyncRequest"]>();

// 업로드의 파일 칸은 브라우저가 고른 `File`(`Blob`)을 받는다. 글자가 아니다.
expectTypeOf<File>().toExtend<components["schemas"]["Body_ingest_document"]["file"]>();
expectTypeOf<string>().not.toExtend<components["schemas"]["Body_ingest_document"]["file"]>();
expectTypeOf<File>().toExtend<components["schemas"]["Body_import_evaluation_set"]["file"]>();
expectTypeOf<File>().toExtend<components["schemas"]["Body_import_evaluation_queries"]["file"]>();
