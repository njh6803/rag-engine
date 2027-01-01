// 생성물이다. 손으로 고치지 않는다. 루트 openapi.json 에서 `pnpm -C web run generate:api-client` 로 만든다.
// openapi-typescript 의 출력 그대로다(web/tools/generate-api-client.ts).

export interface paths {
  "/health": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Health */
    get: operations["get_health"];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/tokens": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** List All */
    get: operations["list_tokens"];
    put?: never;
    /** Issue */
    post: operations["create_token"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/tokens/{token_id}": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    post?: never;
    /** Revoke */
    delete: operations["delete_token"];
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/auth/login": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /**
     * Log In Route
     * @description 계정 이름과 비밀번호로 로그인한다. 성공하면 쿠키 둘(`__Host-rag_at`, `__Host-rag_rt`)을
     *     심는다. 본문의 칸이 형식에 맞으면(이름 1~32자, 비밀번호 1~1024자) 어느 갈래로 실패하든 401
     *     `unauthenticated`와 같은 문구 하나다. 형식이 틀린 본문은 422다.
     */
    post: operations["log_in"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/auth/refresh": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /**
     * Refresh Login Route
     * @description 갱신용 번호(쿠키 `__Host-rag_rt`)로 새 번호와 새 짧은 JWT를 받아 쿠키 둘을 심는다. 짧은
     *     JWT는 보지 않는다. 번호가 없거나 모르는 번호이거나, 그 로그인이 끊겼거나 쉬는 시간이나 총
     *     시간이 지났거나, 계정이 비활성이거나 잠겼거나, 이미 쓴 번호가 10초가 지나 다시 오면 401과
     *     쿠키를 지우는 줄 둘이다. 로그인 없이 연다.
     */
    post: operations["refresh_login"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/auth/logout": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /**
     * Log Out Route
     * @description 로그인 한 건을 끊고 쿠키를 지운다. 짧은 JWT가 만료됐으면 화면이 갱신한 뒤 다시 부른다.
     */
    post: operations["log_out"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/auth/set-password": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /**
     * Set Password By Link Route
     * @description 비밀번호 링크의 토큰으로 자기 비밀번호를 정한다. 로그인 없이 연다. 판정은 형식(422) →
     *     링크(없거나 쓰였거나 기한이 지났거나 못 쓰게 한 것이면 404 `link_unusable`) → 비밀번호
     *     규칙(422) 차례다. 성공하면 잠금과 틀린 횟수를 지우고 그 계정의 로그인을 모두 끊는다.
     *     자동으로 로그인시키지 않는다.
     */
    post: operations["set_password_by_link"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/auth/password": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /**
     * Change My Password Route
     * @description 로그인한 계정의 비밀번호를 바꾼다. 판정은 형식(422) → 새 비밀번호의 규칙(422, 틀린
     *     횟수에 들지 않는다) → 잠김(409 `account_locked`) → 지금 비밀번호 견줌(틀리면 422이고 어긴
     *     칸은 `current_password`) 차례다. 성공하면 바꾼 브라우저의 로그인만 남기고 그 계정의 다른
     *     로그인을 모두 끊는다.
     */
    post: operations["change_my_password"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/auth/me": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /**
     * Get Me
     * @description 지금 로그인한 계정이 누구인지 낸다. 짧은 JWT만 보고 쿠키를 새로 내지 않는다.
     */
    get: operations["get_me"];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/auth/setup": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /**
     * Get Setup
     * @description 운영자 계정이 하나도 없는지 낸다. 로그인 없이 열리므로 그 밖의 것은 싣지 않는다.
     */
    get: operations["get_setup"];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/accounts": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /**
     * List All
     * @description 운영자 계정을 시스템 관리자를 먼저, 나머지를 이름순으로 낸다. 비활성 계정도 낸다.
     */
    get: operations["list_accounts"];
    put?: never;
    /**
     * Create
     * @description 관리자의 계정을 만들고 첫 비밀번호 링크를 낸다. 계정에는 비밀번호가 없고(비밀번호
     *     미설정), 당사자가 링크로 정한다.
     */
    post: operations["create_account"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/accounts/{name}/link": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /**
     * Create Link
     * @description 비밀번호 링크를 다시 만든다. 앞의 쓰지 않은 링크는 못 쓰게 된다.
     */
    post: operations["create_password_link"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/accounts/{name}/active": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    /**
     * Set Active
     * @description 계정을 비활성으로 바꾸거나 활성으로 되돌린다. 이미 그 상태면 아무것도 바꾸지 않고
     *     204다. 시스템 관리자의 계정에는 `active` 값과 상관없이 409 `account_protected`다.
     */
    put: operations["set_account_active"];
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/accounts/{name}/unlock": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /**
     * Unlock
     * @description 틀린 횟수와 잠금을 지운다. 잠기지 않은 계정과 시스템 관리자의 계정에도 204다.
     */
    post: operations["unlock_account"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/jobs/{job_id}": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Job */
    get: operations["get_job"];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/jobs": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Jobs */
    get: operations["list_jobs"];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/documents/{document_id}": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Document */
    get: operations["get_document"];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/documents": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Documents */
    get: operations["list_documents"];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/groups": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Groups */
    get: operations["list_groups"];
    put?: never;
    /** Create */
    post: operations["create_group"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/groups/{group_id}": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Group */
    get: operations["get_group"];
    put?: never;
    post?: never;
    /** Delete */
    delete: operations["delete_group"];
    options?: never;
    head?: never;
    /** Update */
    patch: operations["update_group"];
    trace?: never;
  };
  "/api/v1/admin/dashboard": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Dashboard */
    get: operations["get_dashboard"];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/backups": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Backups */
    get: operations["list_backups"];
    put?: never;
    /**
     * Create
     * @description 백업 작업을 대기열에 넣는다. 만드는 일은 작업자가 한다. 넣기 전에 기한이 지난 도는 백업
     *     작업을 닫고 남은 `.partial`을 치우되, 그 일이 실패해도 요청은 실패하지 않는다.
     */
    post: operations["create_backup"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/backup-status": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Backup Status */
    get: operations["get_backup_status"];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/backups/{name}": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    post?: never;
    /** Remove */
    delete: operations["delete_backup"];
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/backup-schedules": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Schedules */
    get: operations["list_backup_schedules"];
    put?: never;
    /** Create */
    post: operations["create_backup_schedule"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/backup-schedules/{name}": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    post?: never;
    /** Remove */
    delete: operations["delete_backup_schedule"];
    options?: never;
    head?: never;
    /** Update */
    patch: operations["update_backup_schedule"];
    trace?: never;
  };
  "/api/v1/admin/backup-schedules/{name}/enable": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Enable */
    post: operations["enable_backup_schedule"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/backup-schedules/{name}/disable": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Disable */
    post: operations["disable_backup_schedule"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/backup-schedule-previews": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Preview */
    post: operations["preview_backup_schedule"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/evaluation-sets": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Evaluation Sets */
    get: operations["list_evaluation_sets"];
    put?: never;
    /** Create */
    post: operations["create_evaluation_set"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/evaluation-sets/{set_id}": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Evaluation Set */
    get: operations["get_evaluation_set"];
    put?: never;
    post?: never;
    /** Delete */
    delete: operations["delete_evaluation_set"];
    options?: never;
    head?: never;
    /** Update */
    patch: operations["update_evaluation_set"];
    trace?: never;
  };
  "/api/v1/admin/evaluation-sets/imports": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Import Set */
    post: operations["import_evaluation_set"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/evaluation-sets/{set_id}/imports": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Import Queries */
    post: operations["import_evaluation_queries"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/evaluation-sets/{set_id}/export": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Export Set */
    get: operations["export_evaluation_set"];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/evaluation-sets/{set_id}/queries": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Evaluation Queries */
    get: operations["list_evaluation_queries"];
    put?: never;
    /** Create */
    post: operations["create_evaluation_query"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/evaluation-sets/{set_id}/queries/{query_id}": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Evaluation Query */
    get: operations["get_evaluation_query"];
    /** Update */
    put: operations["update_evaluation_query"];
    post?: never;
    /** Delete */
    delete: operations["delete_evaluation_query"];
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/evaluation-query-style-preview": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Preview Style */
    post: operations["preview_evaluation_query_style"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/evaluation-options": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Evaluation Options */
    get: operations["get_evaluation_options"];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/evaluation-runs": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Evaluation Runs */
    get: operations["list_evaluation_runs"];
    put?: never;
    /** Start */
    post: operations["start_evaluation"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/evaluation-runs/{run_id}": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Evaluation Run */
    get: operations["get_evaluation_run"];
    put?: never;
    post?: never;
    /** Delete */
    delete: operations["delete_evaluation_run"];
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/evaluation-runs/{run_id}/queries": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Run Queries */
    get: operations["list_evaluation_run_queries"];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/evaluation-runs/{run_id}/queries/{run_query_id}": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Run Query */
    get: operations["get_evaluation_run_query"];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/evaluation-runs/{run_id}/candidates": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Candidates */
    get: operations["list_evaluation_candidates"];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/evaluation-runs/{run_id}/candidates/{hit_id}/evidence": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Add Evidence */
    post: operations["add_evaluation_candidate_evidence"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/evaluation-runs/{run_id}/cancel": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Cancel */
    post: operations["cancel_evaluation"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/evaluation-runs/{run_id}/judgment": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Start Judgment */
    post: operations["start_evaluation_judgment"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/evaluation-runs/{run_id}/judgment/cancel": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Cancel Judgment */
    post: operations["cancel_evaluation_judgment"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/evaluation-runs/{run_id}/baseline": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    /** Set Baseline */
    put: operations["set_evaluation_baseline"];
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/evaluation-pairs": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Evaluation Pairs */
    get: operations["list_evaluation_pairs"];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/evaluation-pairs/{set_id}/{knowledge_base_id}": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Evaluation Pair */
    get: operations["get_evaluation_pair"];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/evaluation-comparisons": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Comparison */
    get: operations["compare_evaluations"];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/evaluation-schedules": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Create */
    post: operations["create_evaluation_schedule"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/evaluation-schedules/{schedule_id}": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    post?: never;
    /** Remove */
    delete: operations["delete_evaluation_schedule"];
    options?: never;
    head?: never;
    /** Update */
    patch: operations["update_evaluation_schedule"];
    trace?: never;
  };
  "/api/v1/admin/evaluation-schedules/preview": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Preview */
    post: operations["preview_evaluation_schedule"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/evaluation-attention": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Attention */
    get: operations["list_evaluation_attention"];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/release": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Release Info */
    get: operations["get_release_info"];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/diagnostic-bundles": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Bundles */
    get: operations["list_diagnostic_bundles"];
    put?: never;
    /**
     * Create
     * @description 본문 없이 서버가 그 자리에서 점검해 묶음 하나를 만든다. 작업 대기열을 거치지 않는다.
     */
    post: operations["create_diagnostic_bundle"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/diagnostic-bundles/{name}": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Download */
    get: operations["download_diagnostic_bundle"];
    put?: never;
    post?: never;
    /** Remove */
    delete: operations["delete_diagnostic_bundle"];
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/search": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Search Test */
    post: operations["search_documents"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/documents/{document_id}/original": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Original */
    get: operations["get_document_original"];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/documents/{document_id}/restore": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Restore */
    post: operations["restore_document"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/documents/{document_id}/reingest": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Reingest */
    post: operations["reingest_document"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/documents/reingest-failed": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Reingest Failed */
    post: operations["reingest_failed_documents"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/documents/{document_id}/chunks": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Chunks */
    get: operations["list_document_chunks"];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/documents/{document_id}/content": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Content */
    get: operations["get_document_content"];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/source-folders": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Folders */
    get: operations["list_source_folders"];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/sources": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Sources */
    get: operations["list_sources"];
    put?: never;
    /** Create */
    post: operations["create_source"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/sources/{name}": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Source */
    get: operations["get_source"];
    put?: never;
    post?: never;
    /** Delete */
    delete: operations["delete_source"];
    options?: never;
    head?: never;
    /** Update */
    patch: operations["update_source"];
    trace?: never;
  };
  "/api/v1/admin/sources/{name}/restore": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Restore */
    post: operations["restore_source"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/sources/{name}/check": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Check */
    post: operations["check_source"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/sources/{name}/sync": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Sync */
    post: operations["sync_source"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/sources/{name}/sync-records": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Sync Records */
    get: operations["list_sync_records"];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/sources/{name}/sync-records/{record_id}": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Sync Record */
    get: operations["get_sync_record"];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/sources/{name}/sync-records/{record_id}/cancel": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Cancel */
    post: operations["cancel_sync"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/sources/{name}/pause": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Pause */
    post: operations["pause_source"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/sources/{name}/resume": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Resume */
    post: operations["resume_source"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/knowledge-bases": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Knowledge Bases */
    get: operations["list_knowledge_bases"];
    put?: never;
    /** Create */
    post: operations["create_knowledge_base"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/knowledge-bases/{knowledge_base_id}": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Knowledge Base */
    get: operations["get_knowledge_base"];
    put?: never;
    post?: never;
    /**
     * Delete
     * @description 지식베이스를 삭제한다. 되돌릴 수 없다. 그 지식베이스의 검색과 조회는 바로
     *     `knowledge_base_not_found`가 되고 조각이 차지한 자리는 작업자가 뒤에서 비운다. 기본
     *     지식베이스는 409 `knowledge_base_protected`다. 대기 중이거나 도는 평가가 있으면 409
     *     `evaluation_in_progress`이고, 끝난 평가 실행은 함께 삭제된다. 그 지식베이스를 범위에 적은
     *     인증 토큰의 범위는 그대로 남아 아무것도 더 보지 못한다.
     */
    delete: operations["delete_knowledge_base"];
    options?: never;
    head?: never;
    /** Update */
    patch: operations["update_knowledge_base"];
    trace?: never;
  };
  "/api/v1/admin/knowledge-bases/{knowledge_base_id}/groups/{group_id}": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    /**
     * Add Group
     * @description 그룹을 지식베이스에 넣는다. 이미 든 그룹을 다시 넣어도 204다. 그 지식베이스의 맞추기
     *     작업을 넣으며, 그룹 문서의 색인은 작업자가 이어서 한다.
     */
    put: operations["add_knowledge_base_group"];
    post?: never;
    /**
     * Remove Group
     * @description 그룹을 지식베이스에서 뺀다. 들지 않은 그룹을 빼도 204다. 빼면 그 그룹 문서의 조각이 그
     *     지식베이스의 검색에서 바로 빠지고 지식베이스 화면의 문서 수와 조각 수도 바로 줄어든다.
     *     조각이 차지한 자리는 작업자가 뒤에서 비운다. 같은 그룹이 든 다른 지식베이스는 영향이
     *     없다.
     */
    delete: operations["remove_knowledge_base_group"];
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/admin/knowledge-bases/{knowledge_base_id}/reindex": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Reindex */
    post: operations["reindex_knowledge_base"];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  "/api/v1/ingest/documents": {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Ingest */
    post: operations["ingest_document"];
    /** Delete */
    delete: operations["delete_ingested_document"];
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
}
export type webhooks = Record<string, never>;
export interface components {
  schemas: {
    /** AccountListResponse */
    AccountListResponse: {
      /**
       * Accounts
       * @description 시스템 관리자를 먼저, 나머지를 이름순으로 낸다. 비활성 계정도 든다
       */
      accounts: components["schemas"]["AccountSummary"][];
    };
    /**
     * AccountState
     * @description 계정의 상태 셋. 저장하지 않고 비밀번호 해시가 있는지와 비활성으로 바꾼 시각에서
     *     낸다(`account_state`). 잠김은 상태가 아니라 활성 계정에 겹쳐 보이는 표지다.
     * @enum {string}
     */
    AccountState: "active" | "disabled" | "password_unset";
    /** AccountSummary */
    AccountSummary: {
      /** Name */
      name: string;
      /** @description 계정의 단계 */
      tier: components["schemas"]["OperatorTier"];
      /** @description 활성, 비활성, 비밀번호 미설정 */
      state: components["schemas"]["AccountState"];
      /**
       * Locked Until
       * @description 지금 잠겨 있을 때 풀리는 시각. 아니면 null
       */
      locked_until: string | null;
      /**
       * Created At
       * Format: date-time
       */
      created_at: string;
    };
    /**
     * BackupFailureResponse
     * @description 실패한 백업의 까닭. 자리가 모자라 실패했고 필요한 자리를 알 때만 두 수가 있다.
     */
    BackupFailureResponse: {
      /** @description 실패 코드 */
      code: components["schemas"]["ErrorCode"];
      /**
       * Required Bytes
       * @description 필요한 자리(바이트). 모르면 빈 값
       */
      required_bytes: number | null;
      /**
       * Free Bytes
       * @description 그때 남은 자리(바이트). 모르면 빈 값
       */
      free_bytes: number | null;
    };
    /** BackupListResponse */
    BackupListResponse: {
      /** Backups */
      backups: components["schemas"]["BackupResponse"][];
      /**
       * Total Count
       * @description 줄 전체의 수. 파일이 아직 없는 작업의 줄도 센다
       */
      total_count: number;
      /**
       * Total Bytes
       * @description 다 된 백업과 만드는 중인 파일의 크기 합(바이트)
       */
      total_bytes: number;
      /**
       * Free Bytes
       * @description 백업 볼륨이 든 디스크에 남은 자리(바이트)
       */
      free_bytes: number;
      /**
       * Timezone
       * @description 서버의 일정 시간대 이름
       */
      timezone: string;
    };
    /**
     * BackupOutcome
     * @description 예약의 가장 최근 기록의 결과. 다 됐거나 실패했다.
     * @enum {string}
     */
    BackupOutcome: "complete" | "failed";
    /**
     * BackupRequestedResponse
     * @description '지금 백업' 요청의 응답(202). 백업은 뒤에서 작업자가 만든다.
     */
    BackupRequestedResponse: {
      /**
       * Job Id
       * Format: uuid
       * @description 대기열에 넣은 백업 작업의 식별자
       */
      job_id: string;
    };
    /**
     * BackupResponse
     * @description 백업 목록의 줄 하나. `name`과 `started_at`은 파일이 아직 없고 줄기도 정해지지 않은 백업
     *     작업의 줄에서만 비어 있다.
     */
    BackupResponse: {
      /**
       * Name
       * @description 백업의 이름(`<줄기>.backup`)
       */
      name: string | null;
      /** @description 다 됨, 실패, 백업 중 */
      status: components["schemas"]["BackupStatus"];
      /**
       * Started At
       * @description 백업을 시작한 때(UTC)
       */
      started_at: string | null;
      /** @description 생성 방법. 예약, '지금 백업', 명령 */
      trigger: components["schemas"]["BackupTrigger"];
      /**
       * Schedule Name
       * @description 예약이 만든 백업이면 그 예약의 이름
       */
      schedule_name: string | null;
      /**
       * Size Bytes
       * @description 다 된 것과 만드는 중인 것의 파일 크기(바이트)
       */
      size_bytes: number | null;
      /** @description 실패한 백업의 까닭 */
      failure: components["schemas"]["BackupFailureResponse"] | null;
    };
    /**
     * BackupScheduleItemResponse
     * @description 목록의 예약 하나. 예약의 칸에 그 예약이 만든 다 된 백업의 수와 가장 최근 기록이 더해진다.
     */
    BackupScheduleItemResponse: {
      /**
       * Name
       * @description 예약의 이름
       */
      name: string;
      /**
       * Schedule
       * @description 일정(cron 표현식)
       */
      schedule: string;
      /**
       * Retention
       * @description 보관 개수
       */
      retention: number;
      /**
       * Enabled
       * @description 켜져 있는가
       */
      enabled: boolean;
      /**
       * Next Run At
       * @description 다음 실행 시각(UTC). 꺼져 있으면 빈 값
       */
      next_run_at: string | null;
      /**
       * Backup Count
       * @description 그 예약이 만든 다 된 백업의 수
       */
      backup_count: number;
      /** @description 그 예약의 가장 최근 기록. 기록이 없으면 빈 값 */
      last_backup: components["schemas"]["LastBackupResponse"] | null;
    };
    /** BackupScheduleListResponse */
    BackupScheduleListResponse: {
      /** Schedules */
      schedules: components["schemas"]["BackupScheduleItemResponse"][];
      /**
       * Timezone
       * @description 서버의 일정 시간대 이름
       */
      timezone: string;
    };
    /** BackupSchedulePreviewRequest */
    BackupSchedulePreviewRequest: {
      /**
       * Schedule
       * @description 일정. 분, 시, 일, 월, 요일 다섯 칸의 cron 표현식이다. 서버의 일정 시간대로 읽는다
       */
      schedule: string;
    };
    /** BackupSchedulePreviewResponse */
    BackupSchedulePreviewResponse: {
      /**
       * Next Runs
       * @description 지금보다 뒤의 실행 시각 셋(UTC)
       */
      next_runs: string[];
      /**
       * Timezone
       * @description 일정을 읽는 시간대 이름
       */
      timezone: string;
    };
    /**
     * BackupScheduleResponse
     * @description 예약 하나. `next_run_at`은 꺼져 있으면 `null`이고, 켜져 있으면 다음 실행 시각(UTC)이다.
     */
    BackupScheduleResponse: {
      /**
       * Name
       * @description 예약의 이름
       */
      name: string;
      /**
       * Schedule
       * @description 일정(cron 표현식)
       */
      schedule: string;
      /**
       * Retention
       * @description 보관 개수
       */
      retention: number;
      /**
       * Enabled
       * @description 켜져 있는가
       */
      enabled: boolean;
      /**
       * Next Run At
       * @description 다음 실행 시각(UTC). 꺼져 있으면 빈 값
       */
      next_run_at: string | null;
    };
    /**
     * BackupStatus
     * @description 목록의 줄 하나의 상태. 다 된 백업, 실패 기록, 만드는 중이다.
     * @enum {string}
     */
    BackupStatus: "complete" | "failed" | "running";
    /**
     * BackupStatusResponse
     * @description 백업 경고의 목록과 서버의 일정 시간대 이름. 경고가 없으면 목록이 비어 있다.
     */
    BackupStatusResponse: {
      /** Warnings */
      warnings: components["schemas"]["BackupWarningResponse"][];
      /**
       * Timezone
       * @description 서버의 일정 시간대 이름
       */
      timezone: string;
    };
    /**
     * BackupTrigger
     * @description 백업을 시킨 것. 예약, '지금 백업', 관리 명령이다.
     * @enum {string}
     */
    BackupTrigger: "schedule" | "now" | "command";
    /**
     * BackupWarningResponse
     * @description 백업 경고 하나. `kind`에 따라 값이 있는 칸이 다르다.
     */
    BackupWarningResponse: {
      /** @description 경고의 종류. 마지막 백업 실패, 예약한 때에 시작되지 않음, 켜진 예약 없음 */
      kind: components["schemas"]["WarningKind"];
      /**
       * Schedule Name
       * @description 경고가 가리키는 예약의 이름. 켜진 예약 없음에서는 빈 값
       */
      schedule_name: string | null;
      /**
       * At
       * @description 실패한 백업을 시작한 때나 밀린 때(UTC). 켜진 예약 없음에서는 빈 값
       */
      at: string | null;
      /** @description 실패 코드. 마지막 백업 실패에만 있다 */
      code: components["schemas"]["ErrorCode"] | null;
      /**
       * Required Bytes
       * @description 필요한 자리(바이트). 백업 상태 경로에서 필요한 자리를 알 때만 값이 찬다. 대시보드 응답에서는 늘 빈 값
       */
      required_bytes: number | null;
      /**
       * Free Bytes
       * @description 그때 남은 자리(바이트). 백업 상태 경로에서 필요한 자리를 알 때만 값이 찬다. 대시보드 응답에서는 늘 빈 값
       */
      free_bytes: number | null;
      /**
       * More
       * @description 더 밀린 예약의 수. 예약한 때에 시작되지 않음에만 있다
       */
      more: number | null;
    };
    /**
     * BaselineComparisonResponse
     * @description 그 짝의 기준 실행과 견준 것. 함께 든 질의(지문이 같고 두 실행 모두에서 평가할 수 있는
     *     질의)만으로 다시 계산한다.
     */
    BaselineComparisonResponse: {
      /**
       * Baseline Run Id
       * Format: uuid
       */
      baseline_run_id: string;
      /** @description 기준 실행을 시작한 때(UTC) */
      baseline_started_at: components["schemas"]["UtcTime"] | null;
      /**
       * Common Query Count
       * @description 함께 든 질의의 수. 0이면 `stages`가 비어 있다
       */
      common_query_count: number;
      /**
       * Baseline Stages
       * @description 기준 실행이 잰 단계
       */
      baseline_stages: string[];
      /**
       * Stages
       * @description 두 실행이 모두 잰 단계마다의 차이. 최소 점수로 거른 참고 단계 `min_score`의 차이는 실행 하나를 읽는 응답에만 싣는다
       */
      stages: {
        [key: string]: components["schemas"]["StageDeltaResponse"];
      };
      /** @description 두 실행의 평가 세트 지문이 같으면 null. 문체와 꼬리표의 수정은 지문을 바꾸지 않는다 */
      evaluation_set_change: components["schemas"]["EvaluationSetChangeResponse"] | null;
    };
    /**
     * BlockKind
     * @enum {string}
     */
    BlockKind: "heading" | "paragraph" | "table" | "list_item";
    /**
     * BlockResponse
     * @description 파서가 낸 블록 하나. 표 블록의 글은 행마다 한 줄이고 칸은 ` | `로 잇는다.
     */
    BlockResponse: {
      /**
       * Ordinal
       * @description 문서 안의 순번(0부터). 조각의 `block_range`가 가리킨다
       */
      ordinal: number;
      kind: components["schemas"]["BlockKind"];
      /** Text */
      text: string;
      /**
       * Level
       * @description 제목 블록의 수준(1부터). 그 밖의 블록은 null
       */
      level: number | null;
      /**
       * Page
       * @description 쪽 번호(1부터). 쪽이 없는 형식은 null
       */
      page: number | null;
    };
    /** Body_import_evaluation_queries */
    Body_import_evaluation_queries: {
      /**
       * File
       * @description 평가 세트의 CSV. UTF-8이나 CP949이고 10MiB까지다
       */
      file: Blob;
      /** @description `replace`면 지금 질의를 모두 삭제하고 파일의 질의를 넣는다. `append`면 뒤에 더하고 같은 질의가 있어도 합치지 않는다 */
      mode: components["schemas"]["ImportMode"];
    };
    /** Body_import_evaluation_set */
    Body_import_evaluation_set: {
      /**
       * File
       * @description 평가 세트의 CSV. UTF-8이나 CP949이고 10MiB까지다
       */
      file: Blob;
      /**
       * Name
       * @description 평가 세트의 이름. 저장하기 전에 다듬는다(NFC, 앞뒤 공백, 이어진 공백). 다듬은 이름은 1자 이상 100자 이하이고 줄 바꿈이나 탭 같은 제어 문자를 담지 않는다. 같은 이름의 세트가 있으면 409다. 대소문자는 가린다
       */
      name: string;
      /**
       * Description
       * @description 세트의 설명. 500자 이하이고 비어도 된다
       * @default
       */
      description?: string;
    };
    /** Body_ingest_document */
    Body_ingest_document: {
      /**
       * Key
       * @description 원천 안의 문서 키. 없으면 파일 이름이다
       */
      key?: string | null;
      /** @description 문서를 넣을 밀어 넣는 원천의 이름. 없으면 `default`다 */
      source?: components["schemas"]["SourceName"] | null;
      /**
       * Group
       * @description 그룹의 UUID. 없으면 기본 그룹이다
       */
      group?: string | null;
      /**
       * Metadata
       * @description 문서의 메타데이터(JSON 객체 문자열로 받는다)
       */
      metadata?: {
        [key: string]: components["schemas"]["JsonValue"];
      };
      /**
       * Updated At
       * @description 문서의 갱신일(ISO 8601, 오프셋 포함). 없으면 수집 시각이다
       */
      updated_at?: string | null;
      /**
       * File
       * @description 문서 파일(PDF, DOCX, HWPX)
       */
      file: Blob;
    };
    /**
     * BuildProgressResponse
     * @description 만드는 중인 버전의 진행. 색인 상태 행을 상태마다 센 값이다. 색인 상태가 성공이어도 검색
     *     사본에 아직 반영하지 못한 문서는 `pending`으로 센다. 재색인을 시작한 뒤에 지식베이스에 든 문서는
     *     만드는 중인 버전에 색인 상태가 없어 세지 않는다.
     */
    BuildProgressResponse: {
      /**
       * Index Version Id
       * Format: uuid
       */
      index_version_id: string;
      /**
       * Number
       * @description 만드는 중인 버전의 번호. 현재 버전의 번호와 같은 차례로 센다. 화면의 '색인 버전 4를 만듭니다'의 번호다
       */
      number: number;
      /** Total */
      total: number;
      /** Pending */
      pending: number;
      /** Indexed */
      indexed: number;
      /** Failed */
      failed: number;
    };
    /**
     * CandidateAdditionResponse
     * @description 기대 근거에 추가한 기록. 뒤에 세트에서 그 기대 근거를 지워도 남는다.
     */
    CandidateAdditionResponse: {
      /** @description 추가한 때(UTC) */
      at: components["schemas"]["UtcTime"];
      /** @description 추가한 사람이나 관리 토큰 */
      by: components["schemas"]["RunStarterResponse"];
    };
    /**
     * CandidateEvidenceResponse
     * @description 후보의 질의에 지금 있는 기대 근거 하나.
     */
    CandidateEvidenceResponse: {
      /** @description 정하는 방식 */
      kind: components["schemas"]["EvidenceKind"];
      /**
       * Source
       * @description 문서를 가진 원천의 이름
       */
      source: string;
      /**
       * Key
       * @description 그 원천 안의 문서 키
       */
      key: string;
      /**
       * Passage
       * @description 글귀. 글귀 방식이 아니면 null
       */
      passage: string | null;
      /**
       * Page
       * @description 쪽. 쪽 방식이 아니면 null
       */
      page: number | null;
      /**
       * Document Id
       * @description 그 원천의 그 키의 문서가 지금 있으면 그 UUID. 원천이나 문서가 삭제됐거나 없으면 null
       */
      document_id: string | null;
    };
    /** ChangePasswordRequest */
    ChangePasswordRequest: {
      /**
       * Current Password
       * @description 지금 비밀번호
       */
      current_password: string;
      /**
       * New Password
       * @description 새 비밀번호
       */
      new_password: string;
    };
    /**
     * ChangeSince
     * @description 평가 세트가 언제 뒤에 수정됐는지: 기준 실행 뒤인지, 보고 있는 실행 뒤인지.
     * @enum {string}
     */
    ChangeSince: "baseline" | "run";
    /**
     * CheckStatus
     * @description 점검 하나의 상태. 묶음의 `status` 값이다.
     * @enum {string}
     */
    CheckStatus: "ok" | "problem" | "unchecked" | "unused";
    /** ChunkListResponse */
    ChunkListResponse: {
      /**
       * Knowledge Base
       * @description 조각을 읽은 지식베이스 이름. 그 문서의 그룹이 어느 지식베이스에도 들지 않았으면 null
       */
      knowledge_base: string | null;
      /**
       * Index Version
       * @description 읽은 버전의 번호(그 지식베이스에서 만든 차례, 1부터). 현재 버전이 있으면 그 버전이고 없으면 만드는 중인 버전이다. 살아 있는 버전이 없으면 null
       */
      index_version: number | null;
      /**
       * Chunks
       * @description `ordinal` 순이다. 임시 삭제한 문서와 아직 색인하지 않은 문서는 빈 목록이다
       */
      chunks: components["schemas"]["ChunkResponse"][];
      /**
       * Total
       * @description 그 버전에 든 그 문서의 조각 수. `limit`과 `after`는 보지 않는다
       */
      total: number;
    };
    /**
     * ChunkLocationResponse
     * @description 조각의 근거 위치. 조각이 덮는 블록들에서 만든다.
     */
    ChunkLocationResponse: {
      /**
       * Page
       * @description 첫 블록의 쪽 번호(1부터). 쪽이 없는 형식은 null
       */
      page: number | null;
      /**
       * Section
       * @description 절 경로의 제목 글을 바깥에서 안쪽 순으로. 절이 없으면 빈 목록
       */
      section: string[];
      /** @description 첫 블록의 종류 */
      block_kind: components["schemas"]["BlockKind"];
      /**
       * Block Range
       * @description 덮은 블록 순번의 처음과 끝(0부터, 양 끝 포함). 파싱 결과의 `ordinal`과 같은 순번이다
       */
      block_range: [number, number];
    };
    /** ChunkResponse */
    ChunkResponse: {
      /**
       * Id
       * Format: uuid
       */
      id: string;
      /**
       * Ordinal
       * @description 그 버전 안의 조각 차례(0부터). `after`가 이 값을 받는다
       */
      ordinal: number;
      /** Text */
      text: string;
      /** Token Count */
      token_count: number;
      location: components["schemas"]["ChunkLocationResponse"];
    };
    /**
     * ChunkingField
     * @description 재색인 기록이 "바뀐 청킹 설정의 칸"으로 적는 이름. 값은 `ChunkingConfig`의 칸 이름이고 선언
     *     순서가 칸의 순서다.
     * @enum {string}
     */
    ChunkingField: "strategy" | "max_tokens" | "overlap_tokens";
    /**
     * ChunkingRequest
     * @description 청킹의 세 값. 전략은 지금 구조 우선(`structure_first`) 하나뿐이다.
     */
    ChunkingRequest: {
      /**
       * Strategy
       * @description 청킹 전략. 설치 정보의 `chunking_strategies` 중 하나
       */
      strategy: string;
      /**
       * Max Tokens
       * @description 조각 최대 크기. 64 이상 8192 이하
       */
      max_tokens: number;
      /**
       * Overlap Tokens
       * @description 조각 사이의 겹침. 0 이상이고 조각 최대 크기의 절반 이하
       */
      overlap_tokens: number;
    };
    /** ChunkingResponse */
    ChunkingResponse: {
      /** Strategy */
      strategy: string;
      /** Max Tokens */
      max_tokens: number;
      /** Overlap Tokens */
      overlap_tokens: number;
    };
    /**
     * ComparedQueryCountsResponse
     * @description 견준 질의의 수.
     */
    ComparedQueryCountsResponse: {
      /**
       * Common
       * @description 함께 든 질의
       */
      common: number;
      /**
       * Left Only
       * @description 왼쪽에만 든 질의
       */
      left_only: number;
      /**
       * Right Only
       * @description 오른쪽에만 든 질의
       */
      right_only: number;
      /**
       * Unevaluable
       * @description 어느 한쪽에서 평가할 수 없어 뺀 질의
       */
      unevaluable: number;
    };
    /**
     * ComparedRunResponse
     * @description 견주는 실행 하나.
     */
    ComparedRunResponse: {
      /**
       * Run Id
       * Format: uuid
       */
      run_id: string;
      /**
       * Evaluation Set Id
       * Format: uuid
       */
      evaluation_set_id: string;
      /** Evaluation Set Name */
      evaluation_set_name: string | null;
      /**
       * Knowledge Base Id
       * Format: uuid
       */
      knowledge_base_id: string;
      /** Knowledge Base Name */
      knowledge_base_name: string | null;
      /** Rerank */
      rerank: boolean;
      requested_at: components["schemas"]["UtcTime"];
      started_at: components["schemas"]["UtcTime"] | null;
      /** Is Baseline */
      is_baseline: boolean;
      /**
       * Query Count
       * @description 시작할 때 평가 세트의 질의 수
       */
      query_count: number;
      /** @description 시작할 때 평가 세트의 수정한 때(UTC) */
      evaluation_set_modified_at: components["schemas"]["UtcTime"] | null;
      settings: components["schemas"]["RunSettingsResponse"] | null;
    };
    /**
     * Condition
     * @description 두 실행에서 다를 수 있는 조건.
     * @enum {string}
     */
    Condition:
      | "knowledge_base"
      | "index_version"
      | "chunking"
      | "embedding_model"
      | "reranker"
      | "min_score"
      | "candidates"
      | "rerank_measured"
      | "evaluation_set";
    /**
     * ConditionDifferenceResponse
     * @description 두 실행에서 다른 조건 한 줄.
     */
    ConditionDifferenceResponse: {
      /** @description 조건의 이름. 뒤에 늘 수 있다 */
      condition: components["schemas"]["Condition"];
      /**
       * Field
       * @description `chunking`은 설정의 칸 이름, `reranker`는 `enabled`나 `model`. 그 밖에는 null
       */
      field: string | null;
      /** @description `evaluation_set`은 지문으로만 가려 null이다. 이름, 질의 수, 수정한 때는 `left`와 `right` 실행에 있다 */
      left: components["schemas"]["ConditionValue"];
      right: components["schemas"]["ConditionValue"];
    };
    ConditionValue: string | number | boolean | null;
    /**
     * ConnectionCheckCode
     * @description 연결 확인이 실패했을 때 응답이 싣는 코드 넷(source-sync 명세 "관리 API").
     * @enum {string}
     */
    ConnectionCheckCode:
      "source_unreadable" | "source_path_rejected" | "connector_unavailable" | "connector_error";
    /** ConnectionCheckResponse */
    ConnectionCheckResponse: {
      /**
       * Ok
       * @description 원천을 읽을 수 있으면 참
       */
      ok: boolean;
      /** @description 읽을 수 없을 때의 까닭. 읽을 수 있으면 null */
      code: components["schemas"]["ConnectionCheckCode"] | null;
    };
    /** ContentResponse */
    ContentResponse: {
      /**
       * Blocks
       * @description `ordinal` 순이다. 아직 파싱하지 않은 문서는 빈 목록이다
       */
      blocks: components["schemas"]["BlockResponse"][];
      /**
       * Total
       * @description 문서의 블록 전체 수. `start`와 `limit`은 보지 않는다
       */
      total: number;
    };
    /** ContractVersionResponse */
    ContractVersionResponse: {
      /**
       * Name
       * @description 계약의 이름. `rag-engine --version`이 찍는 한국어 이름 그대로다
       */
      name: string;
      /** Version */
      version: string;
    };
    /**
     * CopyReadiness
     * @description 화면이 보이는 사본의 모습(qdrant-search 명세 "관리 API").
     * @enum {string}
     */
    CopyReadiness: "ready" | "filling" | "waiting";
    /**
     * CopyWaiting
     * @description 문서의 색인 버전 하나가 검색 사본에 반영되기를 기다리는 까닭. `queued`는 까닭이 적히지 않은
     *     것이고, '값이 잘못됨'은 그 밖의 거절(`rejected`)에 든다(qdrant-search 명세 "문서의 상태와 한
     *     줄").
     * @enum {string}
     */
    CopyWaiting: "queued" | "unreachable" | "bad_key" | "no_space" | "rejected";
    /** CreateAccountRequest */
    CreateAccountRequest: {
      /**
       * Name
       * @description 만들 계정의 이름. 영문 대문자는 소문자로 바꾼 뒤 규칙에 댄다
       */
      name: string;
    };
    /**
     * CreateBackupScheduleRequest
     * @description 예약을 만드는 본문. 이름은 `now`와 `command`를 쓰지 못하고(값을 보는 검사로 거절한다) 만든
     *     뒤에는 고칠 수 없다.
     */
    CreateBackupScheduleRequest: {
      /**
       * Name
       * @description 예약의 이름. 설치 안에서 하나뿐이다. `now`와 `command`는 쓰지 못한다
       */
      name: string;
      /**
       * Schedule
       * @description 일정. 분, 시, 일, 월, 요일 다섯 칸의 cron 표현식이다. 서버의 일정 시간대로 읽는다
       */
      schedule: string;
      /**
       * Retention
       * @description 보관 개수. 그 예약이 만든 백업을 이만큼 남기고 더 오래된 것을 지운다
       * @default 7
       */
      retention?: number;
      /**
       * Enabled
       * @description 켜진 채 만들지
       * @default true
       */
      enabled?: boolean;
    };
    /**
     * CreateEvaluationScheduleRequest
     * @description 일정을 만드는 본문. 만든 일정은 켜진 채로 시작한다.
     */
    CreateEvaluationScheduleRequest: {
      /**
       * Evaluation Set Id
       * Format: uuid
       * @description 회차가 잴 평가 세트
       */
      evaluation_set_id: string;
      /**
       * Knowledge Base Id
       * Format: uuid
       * @description 회차가 잴 지식베이스
       */
      knowledge_base_id: string;
      /**
       * Schedule
       * @description 일정. 분, 시, 일, 월, 요일 다섯 칸의 cron 표현식이다. 서버의 일정 시간대로 읽는다
       */
      schedule: string;
      /**
       * Rerank
       * @description 회차가 리랭크 뒤까지 잴지. 적지 않으면 만들 때의 지식베이스의 리랭커 사용 설정을 따른다
       */
      rerank?: boolean | null;
      /**
       * @description 알리는 하락 폭. 적중률@5나 MRR이 기준 실행보다 얼마나 내려간 것을 떨어짐으로 볼지다. 0보다 크고 1 이하이며 소수 셋째 자리까지다
       * @default 0.02
       */
      drop_threshold?: components["schemas"]["DropThreshold"];
      /**
       * Judge
       * @description 회차의 평가가 끝나면 LLM으로 관련성을 판정할지
       * @default false
       */
      judge?: boolean;
    };
    /**
     * CreateEvaluationSetRequest
     * @description 평가 세트 생성의 본문.
     */
    CreateEvaluationSetRequest: {
      /**
       * Name
       * @description 평가 세트의 이름. 저장하기 전에 다듬는다(NFC, 앞뒤 공백, 이어진 공백). 다듬은 이름은 1자 이상 100자 이하이고 줄 바꿈이나 탭 같은 제어 문자를 담지 않는다. 같은 이름의 세트가 있으면 409다. 대소문자는 가린다
       */
      name: string;
      /**
       * Description
       * @description 세트의 설명. 500자 이하이고 비어도 된다
       * @default
       */
      description?: string;
    };
    /**
     * CreateGroupRequest
     * @description 그룹 생성의 본문.
     */
    CreateGroupRequest: {
      /**
       * Name
       * @description 그룹 이름. 저장하기 전에 다듬는다(NFC, 앞뒤 공백, 이어진 공백). 다듬은 이름은 1자 이상 50자 이하이고 줄 바꿈이나 UUID 모양의 글자를 담지 않는다. 같은 이름의 그룹이 있으면 409다. 대소문자는 가린다
       */
      name: string;
      /**
       * Description
       * @description 그룹의 설명. 500자 이하이고 비어도 된다
       * @default
       */
      description?: string;
    };
    /**
     * CreateKnowledgeBaseRequest
     * @description 지식베이스 생성의 본문. 임베딩 서버와 모델, 리랭커 서버는 고르지 않는다(ADR 0029). LLM으로
     *     내보내기 허용도 받지 않는다. 새 지식베이스는 늘 꺼진 채 시작하고 수정으로만 켠다.
     */
    CreateKnowledgeBaseRequest: {
      /**
       * Name
       * @description 지식베이스 이름. 저장하기 전에 다듬는다(NFC, 앞뒤 공백, 이어진 공백). 다듬은 이름은 1자 이상 50자 이하이고 줄 바꿈이나 UUID 모양의 글자를 담지 않는다. 같은 이름이 있으면 409다. 대소문자는 가린다
       */
      name: string;
      /**
       * Description
       * @description 설명. 500자 이하이고 비어도 된다
       * @default
       */
      description?: string;
      /**
       * Groups
       * @description 처음부터 넣을 그룹의 UUID 목록. 없는 그룹이 있으면 404
       */
      groups?: string[];
      /** @description 청킹. 적지 않으면 제품의 기본값(구조 우선, 512, 64) */
      chunking?: components["schemas"]["ChunkingRequest"] | null;
      /**
       * Reranker Enabled
       * @description 리랭커 사용. 적지 않으면 설치에 리랭커 서버가 있을 때 켜고 없을 때 끈다
       */
      reranker_enabled?: boolean | null;
      /**
       * Min Score
       * @description 검색의 최소 점수 기본값. 0 이상 1 이하. 적지 않으면 비운다
       */
      min_score?: number | null;
    };
    /**
     * CreatePullSourceRequest
     * @description 가져오는 원천을 만드는 본문. `schedule`은 다섯 칸 cron 표현식이고 적지 않으면 일정이 없다.
     */
    CreatePullSourceRequest: {
      name: components["schemas"]["SourceName"];
      /**
       * @description 원천의 갈래. 가져오는 원천 (enum property replaced by openapi-typescript)
       * @enum {string}
       */
      kind: "pull";
      /**
       * Connector
       * @description 커넥터 이름. 서버 경로 원천은 `server_path`
       */
      connector: string;
      /**
       * Config
       * @description 커넥터 설정(JSON 객체). 비밀 값을 넣지 않는다. 서버 경로 원천은 `folder` 하나
       */
      config: {
        [key: string]: components["schemas"]["JsonValue"];
      };
      /**
       * Group
       * @description 문서가 드는 그룹의 UUID. 적지 않으면 기본 그룹
       */
      group?: string | null;
      /**
       * Exclude Patterns
       * @description 이 패턴에 맞는 키는 동기화에서 거른다
       */
      exclude_patterns?: string[];
      /**
       * Schedule
       * @description 일정. 분, 시, 일, 월, 요일 다섯 칸의 cron 표현식(예: `0 2 * * *`). 시각은 서버 설정의 시간대(`RAG_SCHEDULE_TIMEZONE`)로 읽는다
       */
      schedule?: string | null;
    };
    /**
     * CreatePushSourceRequest
     * @description 밀어 넣는 원천을 만드는 본문. 받는 칸은 `name`과 `kind` 둘이므로 그 밖의 칸은 모두 422다.
     */
    CreatePushSourceRequest: {
      name: components["schemas"]["SourceName"];
      /**
       * @description 원천의 갈래. 밀어 넣는 원천 (enum property replaced by openapi-typescript)
       * @enum {string}
       */
      kind: "push";
    };
    /**
     * CsvColumn
     * @description CSV의 칸. 머리 줄에 이 이름 여덟이 모두 있어야 하고 차례는 자유롭다.
     * @enum {string}
     */
    CsvColumn: "query" | "group" | "style" | "tags" | "source" | "key" | "passage" | "page";
    /**
     * CsvInvalidProblem
     * @description 422 `csv_invalid` 응답. 올린 CSV의 틀린 곳을 싣는다(eval-screen 명세 "CSV").
     */
    CsvInvalidProblem: {
      /**
       * Type
       * @description 문제 유형. 지금은 늘 `about:blank`다.
       * @default about:blank
       */
      type?: string;
      /**
       * Title
       * @description 사람이 읽는 짧은 제목
       */
      title: string;
      /**
       * Status
       * @description HTTP 상태 코드
       */
      status: number;
      /** @description 기계가 읽는 오류 코드 */
      code: components["schemas"]["ErrorCode"];
      /**
       * Request Id
       * Format: uuid
       * @description 요청 ID(UUIDv7). 응답 헤더 `X-Request-Id`와 같다
       */
      request_id: string;
      /**
       * Detail
       * @description 자세한 설명(선택)
       */
      detail?: string | null;
      /**
       * Line Errors
       * @description 틀린 곳. 파일의 차례대로 처음 100곳까지
       */
      line_errors: components["schemas"]["CsvLineProblem"][];
      /**
       * Error Count
       * @description 틀린 곳의 수
       */
      error_count: number;
      /**
       * Bad Line Count
       * @description 틀린 곳이 있는 줄의 수
       */
      bad_line_count: number;
    };
    /**
     * CsvLineProblem
     * @description CSV의 틀린 곳 하나. 질의와 글귀 칸의 값은 싣지 않는다. 다만 머리 줄이 없는 파일은 첫 줄의
     *     글이 모르는 이름으로 실린다.
     */
    CsvLineProblem: {
      /**
       * Line
       * @description 파일의 줄 번호(1부터). 여러 줄에 걸친 기록은 시작한 줄이다
       */
      line: number;
      /** @description 틀린 칸. 줄 전체이거나 머리 줄의 모르는 이름이면 null */
      column: components["schemas"]["CsvColumn"] | null;
      /** @description 까닭. 뒤에 늘 수 있다 */
      reason: components["schemas"]["CsvReason"];
      /**
       * Value
       * @description 문체, 쪽, 머리 줄의 모르는 이름의 값(50자까지). 그 밖에는 null
       */
      value: string | null;
      /**
       * Cells
       * @description 칸 수가 다른 줄의 칸 수. 그 밖에는 null
       */
      cells: number | null;
    };
    /**
     * CsvReason
     * @description 틀린 곳의 까닭. 화면이 까닭마다 문장을 짓는다.
     * @enum {string}
     */
    CsvReason:
      | "column_missing"
      | "column_unknown"
      | "column_duplicated"
      | "unreadable_line"
      | "cell_count_mismatch"
      | "required"
      | "too_long"
      | "invalid_character"
      | "too_many_tags"
      | "style_unknown"
      | "page_not_a_number"
      | "page_out_of_range"
      | "passage_and_page"
      | "group_mismatch"
      | "too_many_evidence";
    /** DashboardResponse */
    DashboardResponse: {
      documents: components["schemas"]["DocumentTotalsResponse"];
      /**
       * Chunks
       * @description 지식베이스마다 현재 색인 버전에서 그 지식베이스에 든 그룹의 문서가 가진 조각 수의 합을 더한 값
       */
      chunks: number;
      search_latency: components["schemas"]["SearchLatencyResponse"];
      /** @description 백업 경고와 서버의 일정 시간대 이름. 디스크의 자리 두 칸은 늘 빈 값이다 */
      backup: components["schemas"]["BackupStatusResponse"];
      /** @description 실패한 문서가 검색되는지와 까닭. 실패한 문서가 없으면 수가 모두 0이다 */
      failed_documents: components["schemas"]["FailedDocumentsResponse"];
      /**
       * Evaluation Attention
       * @description 일정으로 돈 평가의 떨어짐과 실패. 최근에 끝난 실행의 것부터
       */
      evaluation_attention: components["schemas"]["EvaluationAttentionResponse"][];
      search_copy: components["schemas"]["DashboardSearchCopyResponse"];
    };
    /** DashboardSearchCopyResponse */
    DashboardSearchCopyResponse: {
      /** @description `ok`, 닿지 못함(`unreachable`), 비밀 키가 다름(`bad_key`), 작업자의 비밀 키만 다름(`worker_bad_key`), Qdrant의 디스크에 남은 자리가 없음(`no_space`), 그 밖의 거절(`rejected`) */
      status: components["schemas"]["QdrantStatus"];
      /**
       * Knowledge Bases
       * @description 검색 사본을 채우고 있거나 기다리는 지식베이스와, 지금 채우는 것이 시작한 뒤에 다 채운 지식베이스. 조각이 없는 지식베이스는 넣지 않고, 채우는 것이 없으면 비어 있다
       */
      knowledge_bases: components["schemas"]["PreparingKnowledgeBaseResponse"][];
    };
    /**
     * DiagBundleVia
     * @description 묶음을 만든 길. `screen`은 시스템 화면, `command`는 관리 명령이다.
     * @enum {string}
     */
    DiagBundleVia: "screen" | "command";
    /**
     * DiagnosticBundleCreatedResponse
     * @description 새 묶음의 이름과 점검 결과(201).
     */
    DiagnosticBundleCreatedResponse: {
      /**
       * Name
       * @description 새 묶음 파일의 이름
       */
      name: string;
      /**
       * Created At
       * Format: date-time
       * @description 만든 때(UTC)
       */
      created_at: string;
      /** @description 만든 길. 이 경로는 늘 `screen`이다 */
      created_via: components["schemas"]["DiagBundleVia"];
      /**
       * Size Bytes
       * @description 파일 크기(바이트)
       */
      size_bytes: number;
      /**
       * Checks
       * @description 점검마다의 결과
       */
      checks: components["schemas"]["DiagnosticCheckResponse"][];
    };
    /** DiagnosticBundleListResponse */
    DiagnosticBundleListResponse: {
      /**
       * Items
       * @description 묶음 목록. 최근 것부터
       */
      items: components["schemas"]["DiagnosticBundleResponse"][];
      /**
       * Retention
       * @description 남기는 묶음의 수
       */
      retention: number;
      /**
       * Timezone
       * @description 서버의 일정 시간대 이름
       */
      timezone: string;
      /** @description 가장 최근 묶음의 점검 결과. 묶음이 없으면 `null` */
      latest: components["schemas"]["LatestDiagnosticBundleResponse"] | null;
    };
    /**
     * DiagnosticBundleResponse
     * @description 목록의 묶음 하나. 시각과 만든 길은 파일 이름에서, 크기는 파일에서 읽었다.
     */
    DiagnosticBundleResponse: {
      /**
       * Name
       * @description 묶음 파일의 이름
       */
      name: string;
      /**
       * Created At
       * Format: date-time
       * @description 만든 때(UTC)
       */
      created_at: string;
      /** @description 만든 길. 시스템 화면(`screen`)이나 명령 */
      created_via: components["schemas"]["DiagBundleVia"];
      /**
       * Size Bytes
       * @description 파일 크기(바이트)
       */
      size_bytes: number;
    };
    /**
     * DiagnosticCheckResponse
     * @description 점검 하나의 결과. `details`와 사실 칸은 싣지 않는다.
     */
    DiagnosticCheckResponse: {
      /**
       * Name
       * @description 점검의 이름
       */
      name: string;
      /** @description 정상, 문제, 확인 못 함, 쓰지 않음 */
      status: components["schemas"]["CheckStatus"];
      /**
       * Code
       * @description 결과 코드. 모르는 코드도 그대로 보인다
       */
      code: string;
      /**
       * Message
       * @description 원인 문장
       */
      message: string;
    };
    /**
     * DocumentCandidateEvidenceRequest
     * @description 후보를 문서만으로 추가한다.
     */
    DocumentCandidateEvidenceRequest: {
      /**
       * @description discriminator enum property added by openapi-typescript
       * @enum {string}
       */
      kind: "document";
    };
    /** DocumentCountsResponse */
    DocumentCountsResponse: {
      /**
       * Total
       * @description 지워지지 않은 문서 모두
       */
      total: number;
      /**
       * Failed
       * @description 그 가운데 문서 상태가 `failed`인 문서
       */
      failed: number;
      /**
       * Skipped
       * @description 그 가운데 문서 상태가 `skipped`인 문서
       */
      skipped: number;
    };
    /**
     * DocumentEvidenceRequest
     * @description 문서만으로 정하는 기대 근거.
     */
    DocumentEvidenceRequest: {
      /**
       * @description discriminator enum property added by openapi-typescript
       * @enum {string}
       */
      kind: "document";
      /**
       * Source
       * @description 문서를 가진 원천의 이름
       */
      source: string;
      /**
       * Key
       * @description 그 원천 안의 문서 키
       */
      key: string;
    };
    /** DocumentListResponse */
    DocumentListResponse: {
      /** Documents */
      documents: components["schemas"]["DocumentResponse"][];
      /**
       * Total
       * @description 거른 조건에 맞는 문서의 전체 수. `limit`과 `after`는 보지 않는다
       */
      total: number;
    };
    /**
     * DocumentNotice
     * @description 문서 목록과 문서 화면이 상태 아래에 적는 한 줄의 갈래(명세 "문서의 상태와 한 줄"). 글은
     *     화면이 정한다. `not_searchable`은 실패한 문서가 든 지식베이스 가운데 조각이 없는 곳이 있거나 든
     *     지식베이스가 없는 것이고, `old_settings`는 옛 설정의 조각으로 검색되는 것이며,
     *     `still_searchable`은 실패했지만 검색은 그대로 되는 것이다. 모델이 바뀐 지식베이스에 기대서는
     *     뒤의 둘을 말하지 않는다. `waiting_*`는 '수집 중'인 문서가 검색 사본에 반영되기를 기다리는
     *     까닭이고 다른 갈래보다 앞이다. `waiting_refused`는 검색 저장소가 거절한 것(키가 다름, 그 밖의
     *     거절)이다. 한 줄이 없는 문서는 값이 없다.
     * @enum {string}
     */
    DocumentNotice:
      | "waiting_unreachable"
      | "waiting_no_space"
      | "waiting_refused"
      | "old_settings"
      | "still_searchable"
      | "not_searchable";
    /**
     * DocumentReingestedResponse
     * @description 문서 하나 다시 수집의 응답. 받은 상태로 돌린 뒤의 문서와, 새로 넣은 색인 작업의 식별자다
     *     (`GET /jobs/{id}`로 본다).
     */
    DocumentReingestedResponse: {
      document: components["schemas"]["DocumentResponse"];
      /**
       * Job Id
       * Format: uuid
       * @description 새로 넣은 색인 작업의 ID
       */
      job_id: string;
    };
    /** DocumentResponse */
    DocumentResponse: {
      /**
       * Id
       * Format: uuid
       */
      id: string;
      /** Key */
      key: string;
      /** Title */
      title: string;
      /** Source */
      source: string;
      /**
       * Group Id
       * Format: uuid
       * @description 문서가 속한 그룹의 UUID
       */
      group_id: string;
      /** Group */
      group: string;
      /** Mime */
      mime: string;
      /** Size Bytes */
      size_bytes: number;
      /** @description 지운 문서는 `deleted`다 */
      status: components["schemas"]["DocumentState"];
      /** @description `status`가 `failed`인 문서의 오류 코드. 파싱을 마친 뒤의 실패가 색인 상태에 적히면 `indexes[].error_code`에 남고, 화면 상태가 그 실패를 보이면 `overall_error_code`에도 나온다 */
      error_code: components["schemas"]["ErrorCode"] | null;
      /** @description 화면이 보일 문서 상태. 임시 삭제는 `deleted`, 색인 작업이 아직 실행 중이 아닌 대기는 `waiting`, 수집 중은 `ingesting`, 성공은 `indexed`, 파싱을 마쳤지만 그룹이 어느 지식베이스에도 들지 않아 검색에 나오지 않는 문서는 `no_knowledge_base`, 건너뜀은 `skipped`, 실패는 `failed`다. 색인이 성공했어도 조각이 바뀐 것이 검색 사본에 아직 반영되지 않았거나 저장소가 그 문서를 거절했으면 `ingesting`이다. 문서 상태와 색인 작업, 지식베이스마다 볼 버전의 색인 상태와 반영 대기 표시로 서버가 정한다. 재색인으로 만드는 중인 버전은 상태를 바꾸지 않는다 */
      overall_status: components["schemas"]["OverallStatus"];
      /** @description `overall_status`가 `failed`일 때 그 사유. 문서의 오류 코드이거나 실패한 버전의 오류 코드다 */
      overall_error_code: components["schemas"]["ErrorCode"] | null;
      /** @description 문서를 건너뛴 까닭(`encrypted`, `no_text`). 건너뛴 문서에만 있다. 건너뛴 문서를 지우면 상태가 `deleted`로 보여도 까닭은 남는다 */
      skip_reason: components["schemas"]["SkipReason"] | null;
      /** Metadata */
      metadata: {
        [key: string]: components["schemas"]["JsonValue"];
      };
      updated_at: components["schemas"]["UtcTime"];
      created_at: components["schemas"]["UtcTime"];
      deleted_at: components["schemas"]["UtcTime"] | null;
      /**
       * Indexes
       * @description 지식베이스 이름 순이고 한 지식베이스 안에서는 현재 버전이 먼저다. 지운 문서는 비어 있다
       */
      indexes: components["schemas"]["IndexStatusResponse"][];
      /** @description 화면이 문서 상태 아래에 적는 한 줄의 갈래. `waiting_unreachable`, `waiting_no_space`, `waiting_refused`는 `ingesting`인 문서가 검색 사본에 반영되기를 기다리는 까닭(닿지 못함, 디스크에 자리가 없음, 거절)이고 다른 갈래보다 앞이다. `not_searchable`은 실패했고 문서가 든 지식베이스 가운데 조각이 없는 곳이 있거나 든 지식베이스가 없는 것, `old_settings`는 옛 설정의 조각으로 검색되는 것(`not_searchable`이나 `waiting_*`가 아니면 상태와 상관없다), `still_searchable`은 실패했지만 검색은 그대로 되는 것이다. `indexes[].model_changed`인 지식베이스에 기대서는 뒤의 둘을 내지 않는다. 한 줄이 없으면 null이다. 글은 화면이 정한다 */
      notice: components["schemas"]["DocumentNotice"] | null;
    };
    /**
     * DocumentRestoredResponse
     * @description 문서 복구의 응답. 복구한 뒤의 문서와, 색인 작업을 넣었으면 그 작업의 식별자다
     *     (`GET /jobs/{id}`로 본다). 되돌릴 조각이 없는 버전이 있거나, 옛 설정의 조각이 돌아왔거나, 앞선
     *     색인이 실패한 문서면 작업을 넣는다.
     */
    DocumentRestoredResponse: {
      document: components["schemas"]["DocumentResponse"];
      /**
       * Job Id
       * @description 넣은 색인 작업의 ID. 넣지 않았으면 null
       */
      job_id: string | null;
    };
    /**
     * DocumentState
     * @description 관리 조회가 문서에 붙이는 상태 다섯(받음, 파싱됨, 실패, 건너뜀, 삭제됨). 지운 문서는 행의
     *     `status`와 상관없이 `deleted`다.
     * @enum {string}
     */
    DocumentState: "received" | "parsed" | "failed" | "skipped" | "deleted";
    /**
     * DocumentTotalsResponse
     * @description 임시 삭제하지 않은 문서를 화면의 문서 상태로 센 값. `total`은 여섯의 합이다.
     */
    DocumentTotalsResponse: {
      /** Total */
      total: number;
      /**
       * Waiting
       * @description 받았고 색인 작업이 돌고 있지 않은 문서
       */
      waiting: number;
      /**
       * Ingesting
       * @description 색인 작업이 돌고 있거나 볼 버전의 색인이 끝나지 않았거나, 색인은 성공했지만 검색 사본에 반영되기를 기다리는 문서
       */
      ingesting: number;
      /** Indexed */
      indexed: number;
      /**
       * No Knowledge Base
       * @description 파싱을 마쳤지만 그룹이 어느 지식베이스에도 들지 않아 검색에 나오지 않는 문서
       */
      no_knowledge_base: number;
      /** Skipped */
      skipped: number;
      /** Failed */
      failed: number;
    };
    DropThreshold: number;
    /**
     * ErrorCode
     * @enum {string}
     */
    ErrorCode:
      | "parse_timeout"
      | "parse_memory_exceeded"
      | "parse_failed"
      | "too_many_pages"
      | "document_too_large"
      | "compressed_too_large"
      | "encrypted_document"
      | "embedding_rejected"
      | "embedding_dimension_mismatch"
      | "embedding_unavailable"
      | "database_unavailable"
      | "blob_store_error"
      | "internal_error"
      | "worker_lost"
      | "index_version_changed"
      | "reranker_unavailable"
      | "reranker_rejected"
      | "search_copy_unavailable"
      | "unauthenticated"
      | "token_expired"
      | "forbidden"
      | "validation_error"
      | "document_not_found"
      | "knowledge_base_not_found"
      | "group_not_found"
      | "group_name_taken"
      | "group_not_empty"
      | "group_protected"
      | "knowledge_base_name_taken"
      | "min_score_requires_reranker"
      | "reranker_not_installed"
      | "knowledge_base_protected"
      | "job_not_found"
      | "token_not_found"
      | "upload_too_large"
      | "unsupported_media_type"
      | "reindex_in_progress"
      | "search_unavailable"
      | "invalid_argument"
      | "source_not_found"
      | "source_already_exists"
      | "wrong_source_kind"
      | "source_folder_overlap"
      | "sync_in_progress"
      | "sync_record_not_found"
      | "folder_not_found"
      | "sync_cancelled"
      | "sync_not_running"
      | "source_unreadable"
      | "source_changed"
      | "nothing_accepted"
      | "source_path_rejected"
      | "connector_unavailable"
      | "connector_error"
      | "source_deleted"
      | "source_protected"
      | "source_not_deleted"
      | "source_change_in_progress"
      | "source_retention_expired"
      | "document_not_deleted"
      | "document_not_retryable"
      | "original_changed"
      | "original_unavailable"
      | "account_not_found"
      | "account_already_exists"
      | "account_protected"
      | "account_disabled"
      | "account_locked"
      | "link_unusable"
      | "interrupted"
      | "database_unreachable"
      | "dump_failed"
      | "blob_copy_failed"
      | "no_space"
      | "write_failed"
      | "restore_cancelled"
      | "backup_not_found"
      | "backup_in_progress"
      | "backup_schedule_not_found"
      | "backup_schedule_name_taken"
      | "diagnostic_bundle_not_found"
      | "diagnostic_bundle_in_progress"
      | "diagnostic_folder_unavailable"
      | "diagnostic_bundle_write_failed"
      | "evaluation_set_not_found"
      | "evaluation_set_name_taken"
      | "evaluation_query_not_found"
      | "evaluation_candidate_not_found"
      | "evaluation_query_changed"
      | "too_many_evidence"
      | "evaluation_run_not_found"
      | "evaluation_set_empty"
      | "knowledge_base_not_indexed"
      | "evaluation_in_progress"
      | "evaluation_not_running"
      | "evaluation_not_completed"
      | "evaluation_cancelled"
      | "evaluation_settings_changed"
      | "evaluation_schedule_not_found"
      | "evaluation_schedule_exists"
      | "too_many_queries"
      | "evidence_document_not_found"
      | "passage_not_in_document"
      | "page_not_in_document"
      | "csv_invalid"
      | "csv_not_decodable"
      | "llm_export_not_allowed"
      | "judge_not_configured"
      | "judgment_in_progress"
      | "judgment_not_running"
      | "judge_unavailable"
      | "judge_rejected";
    /** EvaluatedKnowledgeBaseResponse */
    EvaluatedKnowledgeBaseResponse: {
      /**
       * Id
       * Format: uuid
       */
      id: string;
      /**
       * Name
       * @description 지식베이스의 이름
       */
      name: string;
    };
    /**
     * EvaluationAttentionKind
     * @enum {string}
     */
    EvaluationAttentionKind: "drop" | "failure";
    /** EvaluationAttentionListResponse */
    EvaluationAttentionListResponse: {
      /**
       * Evaluation Attention
       * @description 최근에 끝난 실행의 것부터. 없으면 빈 목록
       */
      evaluation_attention: components["schemas"]["EvaluationAttentionResponse"][];
    };
    /**
     * EvaluationAttentionResponse
     * @description "확인 필요" 한 줄. 일정으로 돈 평가가 떨어졌거나 실패했다. `kind`에 맞는 칸(`drop`이나
     *     `failure`) 하나만 값이 있다.
     */
    EvaluationAttentionResponse: {
      kind: components["schemas"]["EvaluationAttentionKind"];
      /**
       * Evaluation Set Id
       * Format: uuid
       */
      evaluation_set_id: string;
      /**
       * Evaluation Set Name
       * @description 지금의 평가 세트 이름
       */
      evaluation_set_name: string;
      /**
       * Knowledge Base Id
       * Format: uuid
       */
      knowledge_base_id: string;
      /**
       * Knowledge Base Name
       * @description 지금의 지식베이스 이름
       */
      knowledge_base_name: string;
      /**
       * Run Id
       * Format: uuid
       * @description 표시의 근거가 된 회차의 실행
       */
      run_id: string;
      /** @description 회차를 넣은 때(UTC) */
      requested_at: components["schemas"]["UtcTime"];
      /** @description 작업자가 돌기 시작한 때(UTC) */
      started_at: components["schemas"]["UtcTime"] | null;
      /** @description 끝난 때(UTC) */
      finished_at: components["schemas"]["UtcTime"];
      /** @description 떨어짐의 값. 실패면 null */
      drop: components["schemas"]["EvaluationDropResponse"] | null;
      /** @description 실패의 값. 떨어짐이면 null */
      failure: components["schemas"]["EvaluationFailureResponse"] | null;
    };
    /**
     * EvaluationAttentionValuesResponse
     * @description 지표 하나의 두 값. 두 실행에 함께 든 질의만으로 낸 것이다.
     */
    EvaluationAttentionValuesResponse: {
      /**
       * Baseline
       * @description 기준 실행의 값
       */
      baseline: number;
      /**
       * Current
       * @description 일정으로 돈 이번 실행의 값
       */
      current: number;
    };
    /**
     * EvaluationBlockerResponse
     * @description 삭제를 막는 실행 하나. 끝나거나 실패해야 삭제할 수 있다.
     */
    EvaluationBlockerResponse: {
      /**
       * Run Id
       * Format: uuid
       */
      run_id: string;
      kind: components["schemas"]["EvaluationRunKind"];
      /**
       * Evaluation Set Name
       * @description 시작할 때의 평가 세트 이름
       */
      evaluation_set_name: string | null;
      status: components["schemas"]["RunStatus"];
      started_at: components["schemas"]["UtcTime"] | null;
      progress: components["schemas"]["RunProgressResponse"];
    };
    /** EvaluationCandidateListResponse */
    EvaluationCandidateListResponse: {
      /** Evaluation Candidates */
      evaluation_candidates: components["schemas"]["EvaluationCandidateResponse"][];
    };
    /**
     * EvaluationCandidateResponse
     * @description 빠진 정답 후보 하나. 그때 검색한 조각의 글을 담는다.
     */
    EvaluationCandidateResponse: {
      /**
       * Id
       * Format: uuid
       * @description 후보의 UUID. 기대 근거에 추가할 때 쓴다
       */
      id: string;
      /**
       * Run Query Id
       * Format: uuid
       * @description 이 실행의 질의 UUID. 질의 하나를 읽을 때 쓴다
       */
      run_query_id: string;
      /**
       * Query
       * @description 시작할 때의 질의의 글
       */
      query: string;
      /** @description 문체 */
      style: components["schemas"]["QueryStyle"];
      /**
       * Tags
       * @description 꼬리표
       */
      tags: string[];
      /**
       * Stage
       * @description 순위를 낸 마지막 단계
       * @enum {string}
       */
      stage: "rerank" | "fused";
      /**
       * Rank
       * @description 그 단계의 순위. 1부터 센다
       */
      rank: number;
      /**
       * Source
       * @description 문서를 가진 원천의 이름
       */
      source: string;
      /**
       * Key
       * @description 그 원천 안의 문서 키
       */
      key: string;
      /**
       * Document Name
       * @description 평가할 때의 문서 이름
       */
      document_name: string;
      /**
       * Section
       * @description 절 경로의 제목 글을 바깥에서 안쪽 순으로. 문서를 완전히 삭제해 비웠으면 null
       */
      section: string[] | null;
      /**
       * Text
       * @description 그때의 조각 글. 문서를 완전히 삭제해 비웠으면 null이고 추가할 수 없다
       */
      text: string | null;
      /**
       * Document Id
       * @description 평가할 때의 그 문서가 지금도 있으면 그 UUID. 삭제됐거나 없으면 null
       */
      document_id: string | null;
      /**
       * Target Evidence
       * @description 지금 추가하면 기대 근거가 더해질 평가 세트 질의의 기대 근거. 그 질의를 찾지 못하거나 글이 바뀌었으면 null
       */
      target_evidence: components["schemas"]["CandidateEvidenceResponse"][] | null;
      /** @description 기대 근거에 추가한 기록. 추가한 적이 없으면 null */
      added: components["schemas"]["CandidateAdditionResponse"] | null;
    };
    /**
     * EvaluationComparisonResponse
     * @description 끝까지 돈 두 실행의 비교.
     */
    EvaluationComparisonResponse: {
      left: components["schemas"]["ComparedRunResponse"];
      right: components["schemas"]["ComparedRunResponse"];
      /**
       * Stage
       * @description 견준 단계
       */
      stage: string;
      /**
       * Comparable Stages
       * @description 두 실행이 모두 잰 단계
       */
      comparable_stages: string[];
      /**
       * Differences
       * @description 다른 조건의 줄
       */
      differences: components["schemas"]["ConditionDifferenceResponse"][];
      /**
       * Same Conditions
       * @description 두 실행이 같은 조건
       */
      same_conditions: components["schemas"]["Condition"][];
      query_counts: components["schemas"]["ComparedQueryCountsResponse"];
      /** @description 함께 든 질의가 없으면 null */
      metrics: components["schemas"]["MetricsComparisonResponse"] | null;
      /**
       * Styles
       * @description 오른쪽 실행의 문체마다의 지표
       */
      styles: {
        [key: string]: components["schemas"]["MetricsComparisonResponse"];
      };
      /**
       * Tags
       * @description 오른쪽 실행의 꼬리표마다의 지표. 꼬리표가 없는 질의는 들지 않는다
       */
      tags: {
        [key: string]: components["schemas"]["MetricsComparisonResponse"];
      };
      rank_changes: components["schemas"]["RankChangesResponse"];
    };
    /**
     * EvaluationDropResponse
     * @description 떨어짐의 값.
     */
    EvaluationDropResponse: {
      /**
       * Baseline Run Id
       * Format: uuid
       */
      baseline_run_id: string;
      /**
       * Stage
       * @description 견준 단계. 두 실행이 모두 리랭크까지 쟀으면 `rerank`, 아니면 `fused`
       */
      stage: string;
      hit_at_5: components["schemas"]["EvaluationAttentionValuesResponse"];
      mrr: components["schemas"]["EvaluationAttentionValuesResponse"];
      /**
       * Threshold
       * @description 그 일정의 알리는 하락 폭
       */
      threshold: number;
    };
    /**
     * EvaluationFailureResponse
     * @description 실패의 값.
     */
    EvaluationFailureResponse: {
      /** @description 실패한 까닭 */
      code: components["schemas"]["ErrorCode"];
      /** @description 몇 건에서 멈췄는지. 시작 확인에 걸린 회차는 둘 다 0이다 */
      progress: components["schemas"]["RunProgressResponse"];
    };
    /**
     * EvaluationInProgressProblem
     * @description 409 `evaluation_in_progress` 응답. 삭제를 막는 평가 실행의 UUID를 싣는다(eval-screen 명세
     *     "일이 겹칠 때").
     */
    EvaluationInProgressProblem: {
      /**
       * Type
       * @description 문제 유형. 지금은 늘 `about:blank`다.
       * @default about:blank
       */
      type?: string;
      /**
       * Title
       * @description 사람이 읽는 짧은 제목
       */
      title: string;
      /**
       * Status
       * @description HTTP 상태 코드
       */
      status: number;
      /** @description 기계가 읽는 오류 코드 */
      code: components["schemas"]["ErrorCode"];
      /**
       * Request Id
       * Format: uuid
       * @description 요청 ID(UUIDv7). 응답 헤더 `X-Request-Id`와 같다
       */
      request_id: string;
      /**
       * Detail
       * @description 자세한 설명(선택)
       */
      detail?: string | null;
      /**
       * Run Ids
       * @description 대기 중이거나 도는 평가 실행의 UUID
       */
      run_ids: string[];
    };
    /**
     * EvaluationOptionsResponse
     * @description 평가 화면이 미리 알아야 하는 것.
     */
    EvaluationOptionsResponse: {
      /**
       * Max Queries
       * @description 평가 세트 하나의 질의 수 상한
       */
      max_queries: number;
      /**
       * Retention Days
       * @description 평가 실행을 보관하는 날수
       */
      retention_days: number;
      /**
       * Reranker Installed
       * @description 설치에 리랭커 서버가 있는지
       */
      reranker_installed: boolean;
      /**
       * Running Evaluations
       * @description 설치 전체에서 지금 도는 평가와 판정의 수
       */
      running_evaluations: number;
      /**
       * Waiting Evaluations
       * @description 설치 전체에서 기다리는 평가와 판정의 수
       */
      waiting_evaluations: number;
      /**
       * Judge Configured
       * @description 관련성을 판정할 LLM이 설정됐는지. 주소와 모델과 키가 모두 있어야 참이다
       */
      judge_configured: boolean;
      /**
       * Judge Model
       * @description 관련성을 판정할 LLM의 모델 이름. 설정되지 않았으면 비운다
       */
      judge_model: string | null;
    };
    /**
     * EvaluationPairActiveRunResponse
     * @description 짝에서 지금 도는 평가. 도는 것이 없으면 가장 먼저 기다리는 평가다.
     */
    EvaluationPairActiveRunResponse: {
      /**
       * Run Id
       * Format: uuid
       */
      run_id: string;
      status: components["schemas"]["RunStatus"];
      progress: components["schemas"]["RunProgressResponse"];
    };
    /**
     * EvaluationPairLatestRunResponse
     * @description 짝에서 가장 최근에 끝까지 돈 실행. 지표는 그 실행의 마지막 단계의 것이다.
     */
    EvaluationPairLatestRunResponse: {
      /**
       * Run Id
       * Format: uuid
       */
      run_id: string;
      started_at: components["schemas"]["UtcTime"] | null;
      finished_at: components["schemas"]["UtcTime"] | null;
      /**
       * Stage
       * @description 마지막 단계. 리랭크까지 쟀으면 `rerank`, 아니면 `fused`
       */
      stage: string;
      /**
       * Hit At 5
       * @description 평가할 수 있는 질의가 없었으면 null
       */
      hit_at_5: number | null;
      /**
       * Mrr
       * @description 평가할 수 있는 질의가 없었으면 null
       */
      mrr: number | null;
      /** @description 기준 실행과 견준 것. 이 실행이 기준이거나 기준이 없으면 null */
      baseline_comparison: components["schemas"]["BaselineComparisonResponse"] | null;
    };
    /** EvaluationPairListResponse */
    EvaluationPairListResponse: {
      /** Evaluation Pairs */
      evaluation_pairs: components["schemas"]["EvaluationPairSummaryResponse"][];
    };
    /**
     * EvaluationPairResponse
     * @description 짝 하나. 실행이 없는 짝은 기준 실행, 도는 평가, 걸린 시간이 모두 비어 있고, 일정이 없는 짝은
     *     일정이 비어 있다.
     */
    EvaluationPairResponse: {
      /**
       * Evaluation Set Id
       * Format: uuid
       */
      evaluation_set_id: string;
      /**
       * Knowledge Base Id
       * Format: uuid
       */
      knowledge_base_id: string;
      /** @description 기준 실행. 정하지 않았으면 null */
      baseline: components["schemas"]["EvaluationRunResponse"] | null;
      /**
       * Active Runs
       * @description 대기 중이거나 도는 평가. 요청한 차례다
       */
      active_runs: components["schemas"]["EvaluationRunResponse"][];
      /**
       * Last Duration Seconds Without Rerank
       * @description 합친 뒤까지 잰 가장 최근의 끝난 실행이 걸린 시간(초)
       */
      last_duration_seconds_without_rerank: number | null;
      /**
       * Last Duration Seconds With Rerank
       * @description 리랭크까지 잰 가장 최근의 끝난 실행이 걸린 시간(초)
       */
      last_duration_seconds_with_rerank: number | null;
      /** @description 일정이 없으면 null */
      schedule: components["schemas"]["EvaluationScheduleResponse"] | null;
      /**
       * Recent Runs
       * @description 지표의 흐름 그래프에 드는 가장 최근의 끝난 실행 30건까지. 요청한 차례다(오래된 것이 앞)
       */
      recent_runs: components["schemas"]["EvaluationTrendRunResponse"][];
    };
    /**
     * EvaluationPairSummaryResponse
     * @description 짝 목록의 줄.
     */
    EvaluationPairSummaryResponse: {
      /**
       * Evaluation Set Id
       * Format: uuid
       */
      evaluation_set_id: string;
      /**
       * Evaluation Set Name
       * @description 지금의 평가 세트 이름
       */
      evaluation_set_name: string;
      /**
       * Query Count
       * @description 지금 평가 세트의 질의 수
       */
      query_count: number;
      /**
       * Knowledge Base Id
       * Format: uuid
       */
      knowledge_base_id: string;
      /**
       * Knowledge Base Name
       * @description 지금의 지식베이스 이름
       */
      knowledge_base_name: string;
      /**
       * Has Baseline
       * @description 기준 실행이 있는지
       */
      has_baseline: boolean;
      /** @description 끝까지 돈 실행이 없으면 null */
      latest_run: components["schemas"]["EvaluationPairLatestRunResponse"] | null;
      /** @description 대기 중이거나 도는 평가가 없으면 null */
      active_run: components["schemas"]["EvaluationPairActiveRunResponse"] | null;
      /** @description 일정이 없으면 null */
      schedule: components["schemas"]["EvaluationScheduleResponse"] | null;
      /**
       * Recent Runs
       * @description 첫 화면의 작은 그래프에 드는 가장 최근의 끝난 실행 12건까지. 요청한 차례다(오래된 것이 앞)
       */
      recent_runs: components["schemas"]["EvaluationTrendRunResponse"][];
      /**
       * Baseline Stages
       * @description 기준 실행의 단계별 지표. 기준이 없으면 null
       */
      baseline_stages: {
        [key: string]: components["schemas"]["StageMetricsResponse"];
      } | null;
    };
    /** EvaluationQueryListResponse */
    EvaluationQueryListResponse: {
      /** Evaluation Queries */
      evaluation_queries: components["schemas"]["EvaluationQueryResponse"][];
    };
    /**
     * EvaluationQueryRequest
     * @description 질의의 추가와 수정의 본문. 수정은 통째로 바꾸므로 적지 않은 칸은 비운 것이다.
     */
    EvaluationQueryRequest: {
      /**
       * Query
       * @description 질의의 글. 앞뒤 공백을 떼고 1자 이상 1,000자 이하다
       */
      query: string;
      /** @description 문체. 비우면 글에서 추정한다. 수정에서도 같아서, 추정한 값으로 두려면 응답의 style_auto가 true인 style을 되돌려 보내지 않는다 */
      style?: components["schemas"]["QueryStyle"] | null;
      /**
       * Tags
       * @description 꼬리표. 하나가 1자 이상 50자 이하이고 쉼표와 줄 바꿈이 없으며 20개까지다. 같은 것은 합친다
       */
      tags?: string[];
      /**
       * Evidence
       * @description 기대 근거. 1개 이상 20개 이하이고 같은 것은 합친다
       */
      evidence: components["schemas"]["EvidenceRequest"][];
    };
    /**
     * EvaluationQueryResponse
     * @description 평가 세트의 질의 하나.
     */
    EvaluationQueryResponse: {
      /**
       * Id
       * Format: uuid
       */
      id: string;
      /**
       * Query
       * @description 질의의 글
       */
      query: string;
      /** @description 문체 */
      style: components["schemas"]["QueryStyle"];
      /**
       * Style Auto
       * @description 문체를 글에서 추정했는지. 사람이 골랐으면 false
       */
      style_auto: boolean;
      /**
       * Tags
       * @description 꼬리표
       */
      tags: string[];
      /**
       * Evidence
       * @description 기대 근거
       */
      evidence: components["schemas"]["EvidenceResponse"][];
    };
    /** EvaluationRunDetailResponse */
    EvaluationRunDetailResponse: {
      /**
       * Id
       * Format: uuid
       */
      id: string;
      /**
       * Evaluation Set Id
       * Format: uuid
       */
      evaluation_set_id: string;
      /**
       * Evaluation Set Name
       * @description 시작할 때의 평가 세트 이름
       */
      evaluation_set_name: string | null;
      /**
       * Knowledge Base Id
       * Format: uuid
       */
      knowledge_base_id: string;
      /**
       * Knowledge Base Name
       * @description 시작할 때의 지식베이스 이름
       */
      knowledge_base_name: string | null;
      /** @description 실행의 상태. 뒤에 늘 수 있다 */
      status: components["schemas"]["RunStatus"];
      /**
       * Rerank
       * @description 리랭크 뒤까지 재는 실행인지
       */
      rerank: boolean;
      /**
       * Judge
       * @description 평가가 끝나면 LLM 관련성 판정까지 걸었는지
       */
      judge: boolean;
      progress: components["schemas"]["RunProgressResponse"];
      started_by: components["schemas"]["RunStarterResponse"];
      /** @description 시작을 요청한 때(UTC) */
      requested_at: components["schemas"]["UtcTime"];
      /** @description 작업자가 돌기 시작한 때(UTC) */
      started_at: components["schemas"]["UtcTime"] | null;
      /** @description 완료, 실패, 취소로 끝난 때. 일정의 회차가 시작하지 않은 실행은 기록한 때(UTC) */
      finished_at: components["schemas"]["UtcTime"] | null;
      /** @description 취소한 때(UTC) */
      cancelled_at: components["schemas"]["UtcTime"] | null;
      /** @description 취소한 사람. 취소하지 않았으면 null */
      cancelled_by: components["schemas"]["RunStarterResponse"] | null;
      /** @description 시작할 때 평가 세트의 수정한 때(UTC) */
      evaluation_set_modified_at: components["schemas"]["UtcTime"] | null;
      /**
       * Evaluation Set Fingerprint
       * @description 시작할 때의 질의와 기대 근거의 지문. 같으면 같은 질의를 잰 것이다. 문체와 꼬리표의 수정은 바꾸지 않는다
       */
      evaluation_set_fingerprint: string | null;
      /** @description 작업자가 돌기 전에는 null */
      settings: components["schemas"]["RunSettingsResponse"] | null;
      /**
       * Changed Index Version Number
       * @description 색인 버전이 바뀌어 실패한 실행의, 바뀐 뒤의 번호
       */
      changed_index_version_number: number | null;
      /** @description 실패한 실행의 까닭 */
      failure_code: components["schemas"]["ErrorCode"] | null;
      /** @description 일정의 회차가 시작하지 않은 실행에서, 앞 평가가 대기 중이었는지(`queued`) 돌고 있었는지(`running`). 그 밖에는 null */
      not_started_reason: components["schemas"]["NotStartedReason"] | null;
      /** @description 완료하기 전에는 null */
      metrics: components["schemas"]["RunMetricsResponse"] | null;
      /**
       * Is Baseline
       * @description 이 실행이 그 짝(평가 세트와 지식베이스)의 기준인지
       */
      is_baseline: boolean;
      /** @description 기준 실행과 견준 것. 완료하지 않은 실행, 기준 실행 자신, 기준이 없는 짝의 실행은 null */
      baseline_comparison: components["schemas"]["BaselineComparisonResponse"] | null;
      judgment: components["schemas"]["JudgmentResponse"];
      /** @description 대기 중인 실행이 아니면 null */
      queue: components["schemas"]["RunQueueResponse"] | null;
      /**
       * Has Document Only Evidence
       * @description 문서만 적은 기대 근거가 섞였는지. 그런 근거는 적중률이 후하게 나온다
       */
      has_document_only_evidence: boolean;
      /**
       * Query Tags
       * @description 질의 사본에 쓰인 꼬리표(겹침 없이 이름 순). 끝까지 돌지 않은 실행은 비어 있다
       */
      query_tags: string[];
      /**
       * Document Only Evidence Count
       * @description 문서만 적은 기대 근거의 수. 평가할 수 없는 질의의 것은 세지 않는다
       */
      document_only_evidence_count: number;
      /**
       * Missed By Cause
       * @description 놓친 질의의 수를 떨어진 곳(`no_matching_chunk`, `not_in_candidates`, `lost_in_fusion`, `lost_in_rerank`)마다 센 것. 놓친 질의가 없는 곳은 없다. 끝까지 돌지 않은 실행은 비어 있다
       */
      missed_by_cause: {
        [key: string]: number;
      };
      /**
       * Evaluation Set Changed
       * @description 지금 평가 세트의 지문이 시작할 때와 다른지. 문체와 꼬리표의 수정은 지문을 바꾸지 않는다. 지문을 적지 않은 실행은 null
       */
      evaluation_set_changed: boolean | null;
    };
    /**
     * EvaluationRunKind
     * @description 대기 중이거나 도는 것의 갈래.
     * @enum {string}
     */
    EvaluationRunKind: "evaluation" | "judgment";
    /** EvaluationRunListResponse */
    EvaluationRunListResponse: {
      /** Evaluation Runs */
      evaluation_runs: components["schemas"]["EvaluationRunResponse"][];
    };
    /** EvaluationRunQueryDetailResponse */
    EvaluationRunQueryDetailResponse: {
      /**
       * Id
       * Format: uuid
       * @description 이 실행의 질의 UUID. 질의 하나를 읽을 때 쓴다
       */
      id: string;
      /**
       * Evaluation Query Id
       * Format: uuid
       * @description 평가 세트의 질의 UUID. 그 뒤에 삭제됐을 수 있다
       */
      evaluation_query_id: string;
      /**
       * Query
       * @description 시작할 때의 질의의 글
       */
      query: string;
      /** @description 문체 */
      style: components["schemas"]["QueryStyle"];
      /**
       * Tags
       * @description 꼬리표
       */
      tags: string[];
      /** @description 찾았는지, 놓쳤는지, 평가할 수 없었는지 */
      outcome: components["schemas"]["RunOutcome"];
      /** @description 놓친 질의의 떨어진 곳. 그 밖에는 null */
      miss_cause: components["schemas"]["MissCause"] | null;
      /**
       * First Ranks
       * @description 단계(`vector`, `keyword`, `fused`, `rerank`)마다 위쪽 10개 안에서 기대 근거에 처음 닿은 순위. 10개 안에 없으면 null이다. 재지 않은 단계는 없고, 평가할 수 없는 질의는 비어 있다
       */
      first_ranks: {
        [key: string]: number | null;
      };
      /**
       * Evidence
       * @description 시작할 때의 기대 근거
       */
      evidence: components["schemas"]["RunEvidenceResponse"][];
      /**
       * Hits
       * @description 어느 단계의 위쪽 10개에 든 조각과, 놓친 질의의 기대 근거가 든 조각. 이 기능 전에 끝난 실행은 빈 목록이다
       */
      hits: components["schemas"]["RunHitResponse"][];
    };
    /** EvaluationRunQueryListResponse */
    EvaluationRunQueryListResponse: {
      /** Evaluation Run Queries */
      evaluation_run_queries: components["schemas"]["EvaluationRunQueryResponse"][];
    };
    /**
     * EvaluationRunQueryResponse
     * @description 끝난 실행의 질의 하나. 조각의 글은 싣지 않는다.
     */
    EvaluationRunQueryResponse: {
      /**
       * Id
       * Format: uuid
       * @description 이 실행의 질의 UUID. 질의 하나를 읽을 때 쓴다
       */
      id: string;
      /**
       * Evaluation Query Id
       * Format: uuid
       * @description 평가 세트의 질의 UUID. 그 뒤에 삭제됐을 수 있다
       */
      evaluation_query_id: string;
      /**
       * Query
       * @description 시작할 때의 질의의 글
       */
      query: string;
      /** @description 문체 */
      style: components["schemas"]["QueryStyle"];
      /**
       * Tags
       * @description 꼬리표
       */
      tags: string[];
      /** @description 찾았는지, 놓쳤는지, 평가할 수 없었는지 */
      outcome: components["schemas"]["RunOutcome"];
      /** @description 놓친 질의의 떨어진 곳. 그 밖에는 null */
      miss_cause: components["schemas"]["MissCause"] | null;
      /**
       * First Ranks
       * @description 단계(`vector`, `keyword`, `fused`, `rerank`)마다 위쪽 10개 안에서 기대 근거에 처음 닿은 순위. 10개 안에 없으면 null이다. 재지 않은 단계는 없고, 평가할 수 없는 질의는 비어 있다
       */
      first_ranks: {
        [key: string]: number | null;
      };
      /**
       * Evidence
       * @description 시작할 때의 기대 근거
       */
      evidence: components["schemas"]["RunEvidenceResponse"][];
    };
    /**
     * EvaluationRunResponse
     * @description 평가 실행 하나.
     */
    EvaluationRunResponse: {
      /**
       * Id
       * Format: uuid
       */
      id: string;
      /**
       * Evaluation Set Id
       * Format: uuid
       */
      evaluation_set_id: string;
      /**
       * Evaluation Set Name
       * @description 시작할 때의 평가 세트 이름
       */
      evaluation_set_name: string | null;
      /**
       * Knowledge Base Id
       * Format: uuid
       */
      knowledge_base_id: string;
      /**
       * Knowledge Base Name
       * @description 시작할 때의 지식베이스 이름
       */
      knowledge_base_name: string | null;
      /** @description 실행의 상태. 뒤에 늘 수 있다 */
      status: components["schemas"]["RunStatus"];
      /**
       * Rerank
       * @description 리랭크 뒤까지 재는 실행인지
       */
      rerank: boolean;
      /**
       * Judge
       * @description 평가가 끝나면 LLM 관련성 판정까지 걸었는지
       */
      judge: boolean;
      progress: components["schemas"]["RunProgressResponse"];
      started_by: components["schemas"]["RunStarterResponse"];
      /** @description 시작을 요청한 때(UTC) */
      requested_at: components["schemas"]["UtcTime"];
      /** @description 작업자가 돌기 시작한 때(UTC) */
      started_at: components["schemas"]["UtcTime"] | null;
      /** @description 완료, 실패, 취소로 끝난 때. 일정의 회차가 시작하지 않은 실행은 기록한 때(UTC) */
      finished_at: components["schemas"]["UtcTime"] | null;
      /** @description 취소한 때(UTC) */
      cancelled_at: components["schemas"]["UtcTime"] | null;
      /** @description 취소한 사람. 취소하지 않았으면 null */
      cancelled_by: components["schemas"]["RunStarterResponse"] | null;
      /** @description 시작할 때 평가 세트의 수정한 때(UTC) */
      evaluation_set_modified_at: components["schemas"]["UtcTime"] | null;
      /**
       * Evaluation Set Fingerprint
       * @description 시작할 때의 질의와 기대 근거의 지문. 같으면 같은 질의를 잰 것이다. 문체와 꼬리표의 수정은 바꾸지 않는다
       */
      evaluation_set_fingerprint: string | null;
      /** @description 작업자가 돌기 전에는 null */
      settings: components["schemas"]["RunSettingsResponse"] | null;
      /**
       * Changed Index Version Number
       * @description 색인 버전이 바뀌어 실패한 실행의, 바뀐 뒤의 번호
       */
      changed_index_version_number: number | null;
      /** @description 실패한 실행의 까닭 */
      failure_code: components["schemas"]["ErrorCode"] | null;
      /** @description 일정의 회차가 시작하지 않은 실행에서, 앞 평가가 대기 중이었는지(`queued`) 돌고 있었는지(`running`). 그 밖에는 null */
      not_started_reason: components["schemas"]["NotStartedReason"] | null;
      /** @description 완료하기 전에는 null */
      metrics: components["schemas"]["RunMetricsResponse"] | null;
      /**
       * Is Baseline
       * @description 이 실행이 그 짝(평가 세트와 지식베이스)의 기준인지
       */
      is_baseline: boolean;
      /** @description 기준 실행과 견준 것. 완료하지 않은 실행, 기준 실행 자신, 기준이 없는 짝의 실행은 null */
      baseline_comparison: components["schemas"]["BaselineComparisonResponse"] | null;
    };
    /**
     * EvaluationRunsToDeleteResponse
     * @description 함께 삭제되는 평가 실행.
     */
    EvaluationRunsToDeleteResponse: {
      /**
       * Count
       * @description 함께 삭제되는 평가 실행의 수
       */
      count: number;
      /**
       * Baseline Count
       * @description 그 가운데 기준 실행의 수
       */
      baseline_count: number;
      /** @description 기준 실행이 하나뿐일 때 그 실행을 시작한 때(UTC) */
      baseline_started_at: components["schemas"]["UtcTime"] | null;
    };
    /** EvaluationSchedulePreviewRequest */
    EvaluationSchedulePreviewRequest: {
      /**
       * Schedule
       * @description 일정. 분, 시, 일, 월, 요일 다섯 칸의 cron 표현식이다. 서버의 일정 시간대로 읽는다
       */
      schedule: string;
    };
    /** EvaluationSchedulePreviewResponse */
    EvaluationSchedulePreviewResponse: {
      /**
       * Next Runs
       * @description 지금보다 뒤의 실행 시각 셋(UTC)
       */
      next_runs: components["schemas"]["UtcTime"][];
      /**
       * Timezone
       * @description 일정을 읽는 시간대 이름
       */
      timezone: string;
    };
    /**
     * EvaluationScheduleResponse
     * @description 평가 일정 하나. `next_run_at`은 꺼져 있으면 `null`이다.
     */
    EvaluationScheduleResponse: {
      /**
       * Id
       * Format: uuid
       */
      id: string;
      /**
       * Evaluation Set Id
       * Format: uuid
       */
      evaluation_set_id: string;
      /**
       * Knowledge Base Id
       * Format: uuid
       */
      knowledge_base_id: string;
      /**
       * Schedule
       * @description 일정(cron 표현식)
       */
      schedule: string;
      /**
       * Rerank
       * @description 회차가 리랭크 뒤까지 잴지
       */
      rerank: boolean;
      /**
       * Judge
       * @description 회차의 평가가 끝나면 LLM으로 관련성을 판정할지
       */
      judge: boolean;
      /**
       * Enabled
       * @description 켜져 있는가
       */
      enabled: boolean;
      /** @description 다음 실행 시각(UTC). 꺼져 있으면 빈 값 */
      next_run_at: components["schemas"]["UtcTime"] | null;
      /**
       * Drop Threshold
       * @description 알리는 하락 폭
       */
      drop_threshold: number;
    };
    /**
     * EvaluationSchedulesToDeleteResponse
     * @description 함께 삭제되는 평가 일정.
     */
    EvaluationSchedulesToDeleteResponse: {
      /**
       * Count
       * @description 함께 삭제되는 일정의 수
       */
      count: number;
      /**
       * Schedule
       * @description 일정이 하나뿐일 때 그 cron 표현식
       */
      schedule: string | null;
    };
    /**
     * EvaluationSetChangeResponse
     * @description 두 실행의 평가 세트 지문이 다르다.
     */
    EvaluationSetChangeResponse: {
      /** @description 세트가 기준 실행 뒤에 수정됐으면 `baseline`, 보고 있는 실행이 기준보다 앞의 것이라 그 실행 뒤에 수정됐으면 `run` */
      since: components["schemas"]["ChangeSince"];
      /** @description 둘 가운데 뒤에 시작을 요청한 실행의 세트를 수정한 때(UTC) */
      modified_at: components["schemas"]["UtcTime"] | null;
    };
    /**
     * EvaluationSetDetailResponse
     * @description 평가 세트 하나와, 그 기대 근거를 지금 문서에 대어 본 결과.
     */
    EvaluationSetDetailResponse: {
      evaluation_runs_to_delete: components["schemas"]["EvaluationRunsToDeleteResponse"];
      evaluation_schedules_to_delete: components["schemas"]["EvaluationSchedulesToDeleteResponse"];
      /**
       * Evaluation Blockers
       * @description 삭제를 막는 실행. 있으면 삭제를 `evaluation_in_progress`(409)로 거절한다
       */
      evaluation_blockers: components["schemas"]["EvaluationBlockerResponse"][];
      /**
       * Id
       * Format: uuid
       */
      id: string;
      /**
       * Name
       * @description 평가 세트의 이름
       */
      name: string;
      /**
       * Description
       * @description 평가 세트의 설명
       */
      description: string;
      /**
       * Modified At
       * Format: date-time
       * @description 질의나 기대 근거가 마지막으로 바뀐 때(UTC). 이름과 설명의 수정은 세지 않는다
       */
      modified_at: string;
      /**
       * Created At
       * Format: date-time
       * @description 만든 때(UTC)
       */
      created_at: string;
      /**
       * Query Count
       * @description 세트의 질의 수
       */
      query_count: number;
      /**
       * Tags
       * @description 세트의 질의에 붙은 꼬리표. 한 번씩, 글자 순
       */
      tags: string[];
      /**
       * Document Count
       * @description 기대 근거가 가리키는 서로 다른 문서의 수. 없거나 삭제된 문서도 센다
       */
      document_count: number;
      needs_check: components["schemas"]["NeedsCheckResponse"];
      /**
       * Knowledge Bases
       * @description 설치의 모든 지식베이스
       */
      knowledge_bases: components["schemas"]["KnowledgeBaseCoverageResponse"][];
    };
    /**
     * EvaluationSetImportResponse
     * @description CSV를 올린 결과. 수는 모두 올린 파일의 것이다.
     */
    EvaluationSetImportResponse: {
      evaluation_set: components["schemas"]["EvaluationSetResponse"];
      /**
       * Received Line Count
       * @description 머리 줄과 빈 줄을 뺀 줄의 수
       */
      received_line_count: number;
      /**
       * Query Count
       * @description 저장한 질의의 수
       */
      query_count: number;
      /**
       * Evidence Count
       * @description 저장한 기대 근거의 수
       */
      evidence_count: number;
      /**
       * Document Only Evidence Count
       * @description 그 가운데 문서만 적은 것의 수
       */
      document_only_evidence_count: number;
      /**
       * Estimated Style Count
       * @description 문체를 비워 서버가 추정한 질의의 수
       */
      estimated_style_count: number;
      needs_check: components["schemas"]["NeedsCheckResponse"];
    };
    /** EvaluationSetListResponse */
    EvaluationSetListResponse: {
      /**
       * Total
       * @description 쪽과 무관한 평가 세트의 전체 수
       */
      total: number;
      /** Evaluation Sets */
      evaluation_sets: components["schemas"]["EvaluationSetSummaryResponse"][];
    };
    /**
     * EvaluationSetResponse
     * @description 평가 세트 하나.
     */
    EvaluationSetResponse: {
      /**
       * Id
       * Format: uuid
       */
      id: string;
      /**
       * Name
       * @description 평가 세트의 이름
       */
      name: string;
      /**
       * Description
       * @description 평가 세트의 설명
       */
      description: string;
      /**
       * Modified At
       * Format: date-time
       * @description 질의나 기대 근거가 마지막으로 바뀐 때(UTC). 이름과 설명의 수정은 세지 않는다
       */
      modified_at: string;
      /**
       * Created At
       * Format: date-time
       * @description 만든 때(UTC)
       */
      created_at: string;
    };
    /**
     * EvaluationSetSummaryResponse
     * @description 평가 세트 목록의 한 줄.
     */
    EvaluationSetSummaryResponse: {
      /**
       * Id
       * Format: uuid
       */
      id: string;
      /**
       * Name
       * @description 평가 세트의 이름
       */
      name: string;
      /**
       * Description
       * @description 평가 세트의 설명
       */
      description: string;
      /**
       * Modified At
       * Format: date-time
       * @description 질의나 기대 근거가 마지막으로 바뀐 때(UTC). 이름과 설명의 수정은 세지 않는다
       */
      modified_at: string;
      /**
       * Created At
       * Format: date-time
       * @description 만든 때(UTC)
       */
      created_at: string;
      /**
       * Query Count
       * @description 세트의 질의 수
       */
      query_count: number;
      /**
       * Evaluated Knowledge Bases
       * @description 이 세트의 평가가 대기 중이거나 한 번이라도 돌기 시작한 지식베이스. 이름순이고, 그런 지식베이스가 없으면 비어 있다
       */
      evaluated_knowledge_bases: components["schemas"]["EvaluatedKnowledgeBaseResponse"][];
      /**
       * Needs Check Count
       * @description 기대 근거가 지금 문서와 맞지 않아 확인이 필요한 질의의 수
       */
      needs_check_count: number;
    };
    /**
     * EvaluationTrendRunResponse
     * @description 지표의 흐름 그래프에 드는 실행 하나. 대기 중이거나 도는 실행은 들지 않는다.
     */
    EvaluationTrendRunResponse: {
      /**
       * Run Id
       * Format: uuid
       */
      run_id: string;
      status: components["schemas"]["RunStatus"];
      /**
       * Rerank
       * @description 리랭크까지 잰 실행인지
       */
      rerank: boolean;
      requested_at: components["schemas"]["UtcTime"];
      /** @description 시작하지 않았으면 null */
      started_at: components["schemas"]["UtcTime"] | null;
      /**
       * Stages
       * @description 끝까지 돈 실행의 단계별 지표. 그 밖의 상태거나 평가할 수 있는 질의가 없었으면 비어 있다
       */
      stages: {
        [key: string]: components["schemas"]["StageMetricsResponse"];
      };
    };
    /**
     * EvidenceKind
     * @description 기대 근거를 정하는 방식. 글귀, 쪽, 문서만이다.
     * @enum {string}
     */
    EvidenceKind: "passage" | "page" | "document";
    /**
     * EvidenceProblem
     * @description 기대 근거가 지금 문서와 맞지 않는 까닭. 여럿에 걸리면 먼저 선언한 것 하나를 낸다.
     *     지식베이스와 무관한 넷은 어느 지식베이스에 대든 세어야 하므로 지식베이스에 달린 까닭보다 앞에
     *     둔다.
     * @enum {string}
     */
    EvidenceProblem:
      | "document_not_found"
      | "document_deleted"
      | "passage_not_in_document"
      | "page_not_in_document"
      | "document_not_in_knowledge_base";
    /**
     * EvidenceRefusedProblem
     * @description 422 `evidence_document_not_found`, `passage_not_in_document`, `page_not_in_document` 응답.
     *     저장을 거절하게 한 기대 근거가 어느 것인지 싣는다(eval-screen 명세 "평가 세트").
     */
    EvidenceRefusedProblem: {
      /**
       * Type
       * @description 문제 유형. 지금은 늘 `about:blank`다.
       * @default about:blank
       */
      type?: string;
      /**
       * Title
       * @description 사람이 읽는 짧은 제목
       */
      title: string;
      /**
       * Status
       * @description HTTP 상태 코드
       */
      status: number;
      /** @description 기계가 읽는 오류 코드 */
      code: components["schemas"]["ErrorCode"];
      /**
       * Request Id
       * Format: uuid
       * @description 요청 ID(UUIDv7). 응답 헤더 `X-Request-Id`와 같다
       */
      request_id: string;
      /**
       * Detail
       * @description 자세한 설명(선택)
       */
      detail?: string | null;
      /**
       * Evidence Index
       * @description 저장을 거절하게 한 기대 근거의 자리. 요청에 적은 목록에서 0부터 센다. 새로 적은 기대 근거 가운데 지금 문서와 맞지 않는 첫째다
       */
      evidence_index: number;
    };
    EvidenceRequest:
      | components["schemas"]["PassageEvidenceRequest"]
      | components["schemas"]["PageEvidenceRequest"]
      | components["schemas"]["DocumentEvidenceRequest"];
    /**
     * EvidenceResponse
     * @description 기대 근거 하나.
     */
    EvidenceResponse: {
      /** @description 정하는 방식 */
      kind: components["schemas"]["EvidenceKind"];
      /**
       * Source
       * @description 문서를 가진 원천의 이름
       */
      source: string;
      /**
       * Key
       * @description 그 원천 안의 문서 키
       */
      key: string;
      /**
       * Passage
       * @description 글귀. 글귀 방식이 아니면 null
       */
      passage: string | null;
      /**
       * Page
       * @description 쪽. 쪽 방식이 아니면 null
       */
      page: number | null;
      /**
       * Document Id
       * @description 그 원천의 그 키의 문서가 지금 있으면 그 UUID. 원천이나 문서가 삭제됐거나 없으면 null
       */
      document_id: string | null;
      /** @description 지금 문서와 맞지 않는 까닭. 맞으면 null. 여럿에 걸리면 하나만 싣는다. `document_not_in_knowledge_base`는 이 평가 세트로 가장 최근에 평가를 시작한 지식베이스에 대어 보고, 평가를 돌린 적이 없으면 나오지 않는다. 까닭은 뒤에 늘 수 있다 */
      problem: components["schemas"]["EvidenceProblem"] | null;
    };
    /**
     * FailedDocumentsReingestedResponse
     * @description 실패한 문서를 한꺼번에 다시 수집한 응답. 다시 수집할 문서가 없으면 둘 다 0이다.
     */
    FailedDocumentsReingestedResponse: {
      /**
       * Reingested
       * @description 이 요청이 다시 수집을 건 문서 수
       */
      reingested: number;
      /**
       * Remaining
       * @description 요청의 시간 한도(20초)가 지나 손대지 못한 문서 수. 0보다 크면 같은 요청을 다시 보내면 남은 실패 문서부터 이어 간다
       */
      remaining: number;
    };
    /**
     * FailedDocumentsResponse
     * @description 화면의 문서 상태가 실패인 문서를 한 번씩 센 값. `searchable`과 `not_searchable`의 합이
     *     `documents.failed`다.
     */
    FailedDocumentsResponse: {
      /**
       * Searchable
       * @description 실패했지만 앞서 만든 조각으로 계속 검색되는 문서 수
       */
      searchable: number;
      /**
       * Not Searchable
       * @description 실패했고 한 지식베이스에서라도 검색되지 않는 문서 수. 어느 지식베이스에도 들지 않은 실패한 문서도 든다
       */
      not_searchable: number;
      /**
       * Not Searchable All By Model
       * @description 검색되지 않는 문서가 있고 모두 임베딩 모델을 바꾼 재색인이라 옛 설정의 조각을 쓸 수 없는 때
       */
      not_searchable_all_by_model: boolean;
      /**
       * Reasons
       * @description 까닭(문서 조회의 `overall_error_code`)마다의 문서 수. 많은 것부터 다섯까지
       */
      reasons: components["schemas"]["FailureReasonResponse"][];
      /**
       * Other Reason Count
       * @description `reasons`에 넣지 않은 까닭의 가짓수
       */
      other_reason_count: number;
      /**
       * Other Document Count
       * @description `reasons`에 넣지 않은 까닭의 문서 수
       */
      other_document_count: number;
    };
    /** FailureReasonResponse */
    FailureReasonResponse: {
      error_code: components["schemas"]["ErrorCode"];
      /** Documents */
      documents: number;
    };
    /**
     * GroupDetailResponse
     * @description 그룹 하나의 응답. 삭제 창이 쓰는 수를 더 싣는다.
     */
    GroupDetailResponse: {
      /**
       * Id
       * Format: uuid
       * @description 그룹의 UUID. 수집 API의 `group`, 문서 목록의 `group`, 원천 만들기의 `group`에 적는다
       */
      id: string;
      /**
       * Name
       * @description 그룹 이름
       */
      name: string;
      /**
       * Description
       * @description 그룹의 설명. 적지 않았으면 빈 글자
       */
      description: string;
      /**
       * Is Default
       * @description 기본 그룹인지. 그룹을 적지 않은 수집과 원천 만들기가 이 그룹을 쓴다
       */
      is_default: boolean;
      /**
       * Knowledge Bases
       * @description 이 그룹이 든 지식베이스(UUID와 이름). 이름 순이다. 어느 지식베이스에도 들지 않았으면 비어 있다
       */
      knowledge_bases: components["schemas"]["KnowledgeBaseRefResponse"][];
      /**
       * Document Count
       * @description 지워지지 않은 문서의 수
       */
      document_count: number;
      /**
       * Source Count
       * @description 지워지지 않은 가져오는 원천의 수. 밀어 넣는 원천은 세지 않는다
       */
      source_count: number;
      /**
       * Deleted Document Count
       * @description 임시 삭제했고 아직 완전히 지우지 않은 문서의 수
       */
      deleted_document_count: number;
      /**
       * Deleted Source Count
       * @description 지운 뒤 보관 중인 가져오는 원천의 수
       */
      deleted_source_count: number;
      /**
       * Retention Ends At
       * @description 보관 중인 문서와 원천이 가장 늦게 보관 기간을 마치는 때. 없으면 null
       */
      retention_ends_at: string | null;
    };
    /** GroupListResponse */
    GroupListResponse: {
      /** Groups */
      groups: components["schemas"]["GroupResponse"][];
    };
    /**
     * GroupNotEmptyProblem
     * @description 409 `group_not_empty` 응답. 삭제하려던 그룹에 남은 것의 수 넷과 보관 기간이 가장 늦게 끝나는
     *     때를 싣는다(group-kb 명세 "관리 API").
     */
    GroupNotEmptyProblem: {
      /**
       * Type
       * @description 문제 유형. 지금은 늘 `about:blank`다.
       * @default about:blank
       */
      type?: string;
      /**
       * Title
       * @description 사람이 읽는 짧은 제목
       */
      title: string;
      /**
       * Status
       * @description HTTP 상태 코드
       */
      status: number;
      /** @description 기계가 읽는 오류 코드 */
      code: components["schemas"]["ErrorCode"];
      /**
       * Request Id
       * Format: uuid
       * @description 요청 ID(UUIDv7). 응답 헤더 `X-Request-Id`와 같다
       */
      request_id: string;
      /**
       * Detail
       * @description 자세한 설명(선택)
       */
      detail?: string | null;
      /**
       * Document Count
       * @description 지워지지 않은 문서의 수
       */
      document_count: number;
      /**
       * Deleted Document Count
       * @description 임시 삭제했고 아직 완전히 지우지 않은 문서의 수
       */
      deleted_document_count: number;
      /**
       * Source Count
       * @description 지워지지 않은 가져오는 원천의 수
       */
      source_count: number;
      /**
       * Deleted Source Count
       * @description 지운 뒤 보관 중인 가져오는 원천의 수
       */
      deleted_source_count: number;
      /**
       * Retention Ends At
       * @description 그 문서와 원천 가운데 보관 기간이 가장 늦게 끝나는 때. 없으면 null
       */
      retention_ends_at: string | null;
    };
    /**
     * GroupResponse
     * @description 그룹 하나와 그 그룹에 걸린 수. 그룹 목록과 원천 만들기 창의 그룹 칸이 쓴다.
     */
    GroupResponse: {
      /**
       * Id
       * Format: uuid
       * @description 그룹의 UUID. 수집 API의 `group`, 문서 목록의 `group`, 원천 만들기의 `group`에 적는다
       */
      id: string;
      /**
       * Name
       * @description 그룹 이름
       */
      name: string;
      /**
       * Description
       * @description 그룹의 설명. 적지 않았으면 빈 글자
       */
      description: string;
      /**
       * Is Default
       * @description 기본 그룹인지. 그룹을 적지 않은 수집과 원천 만들기가 이 그룹을 쓴다
       */
      is_default: boolean;
      /**
       * Knowledge Bases
       * @description 이 그룹이 든 지식베이스(UUID와 이름). 이름 순이다. 어느 지식베이스에도 들지 않았으면 비어 있다
       */
      knowledge_bases: components["schemas"]["KnowledgeBaseRefResponse"][];
      /**
       * Document Count
       * @description 지워지지 않은 문서의 수
       */
      document_count: number;
      /**
       * Source Count
       * @description 지워지지 않은 가져오는 원천의 수. 밀어 넣는 원천은 세지 않는다
       */
      source_count: number;
    };
    /**
     * ImportMode
     * @description 있는 세트에 올리는 방식. 지금 질의를 모두 삭제하고 넣거나 뒤에 더한다.
     * @enum {string}
     */
    ImportMode: "replace" | "append";
    /**
     * IndexStateStatus
     * @enum {string}
     */
    IndexStateStatus: "pending" | "indexed" | "failed";
    /**
     * IndexStatusResponse
     * @description 문서가 지식베이스 하나의 살아 있는 버전 하나에 반영된 모양.
     */
    IndexStatusResponse: {
      /**
       * Knowledge Base Id
       * Format: uuid
       * @description 지식베이스의 UUID
       */
      knowledge_base_id: string;
      /**
       * Knowledge Base
       * @description 지식베이스 이름
       */
      knowledge_base: string;
      /** @description `current`(현재 버전)나 `building`(만드는 중인 버전) */
      index_version: components["schemas"]["IndexVersionStatus"];
      /** @description 그 버전에 색인 상태 행이 없으면 null */
      status: components["schemas"]["IndexStateStatus"] | null;
      /**
       * Chunk Count
       * @description 그 버전에 든 그 문서의 조각 수
       */
      chunk_count: number;
      /** @description 색인이 실패했을 때의 오류 코드 */
      error_code: components["schemas"]["ErrorCode"] | null;
      /**
       * Old Settings
       * @description 그 버전의 그 문서 조각에 옛 설정으로 만든 것(새 설정의 조각을 만들지 못해 옮겨 담은 것)이 있는지. 검색이 보는 버전에 있으면 옛 설정의 조각으로 검색된다
       */
      old_settings: boolean;
      /**
       * Missing By Model
       * @description 그 버전에 그 문서의 조각이 없는 것이 임베딩 모델을 바꾼 재색인 때문인지. 그 뒤로 문서의 내용이 바뀌었으면 거짓이다
       */
      missing_by_model: boolean;
      /**
       * Model Changed
       * @description 현재 버전을 만든 임베딩 모델이나 차원이 지금 설치의 것과 다른지. 참이면 새 색인으로 바뀔 때까지 그 지식베이스의 검색이 오류로 답할 수 있다. 만드는 중인 버전에서는 거짓이다
       */
      model_changed: boolean;
      /** @description 그 버전의 그 문서 조각이 검색 사본(Qdrant)에 반영되기를 기다리면 그 까닭. `queued`는 까닭이 적히지 않은 것, `unreachable`은 저장소에 닿지 못한 것, `bad_key`는 비밀 키가 다른 것, `no_space`는 저장소의 디스크에 자리가 없는 것, `rejected`는 그 밖의 거절이다. 기다리는 것이 없으면 null이다. 조각은 바뀌지 않고 사본만 다시 채우는 중이면 문서가 거절당했거나 문서가 `ingesting`이고 까닭이 있을 때만 낸다 */
      copy_waiting: components["schemas"]["CopyWaiting"] | null;
    };
    /**
     * IndexVersionResponse
     * @description 색인 버전. 요소 넷은 스키마 버전, 임베딩 모델과 차원, 청킹 설정 해시, 토크나이저 버전이다.
     */
    IndexVersionResponse: {
      /**
       * Id
       * Format: uuid
       */
      id: string;
      /**
       * Number
       * @description 그 지식베이스에서 버전을 만든 시각의 차례(1부터). 화면의 '색인 버전 3'의 번호다
       */
      number: number;
      status: components["schemas"]["IndexVersionStatus"];
      /** Schema Version */
      schema_version: number;
      /** Embedding Endpoint */
      embedding_endpoint: string;
      /** Embedding Model */
      embedding_model: string;
      /** Embedding Dimensions */
      embedding_dimensions: number;
      chunking: components["schemas"]["ChunkingResponse"];
      /** Chunking Hash */
      chunking_hash: string;
      /** Tokenizer Version */
      tokenizer_version: string;
      created_at: components["schemas"]["UtcTime"];
      retired_at: components["schemas"]["UtcTime"] | null;
      /**
       * Reindex Reasons
       * @description 재색인을 시작한 까닭의 코드 목록. 까닭 없이 직접 시작했으면 빈 목록이고, 첫 색인과 기록이 생기기 전의 버전은 null
       */
      reindex_reasons: components["schemas"]["ReindexReason"][] | null;
      /**
       * Changed Chunking
       * @description 재색인을 시작할 때 현재 버전과 달랐던 청킹 설정의 칸. 첫 색인과 기록이 생기기 전의 버전은 null
       */
      changed_chunking: components["schemas"]["ChunkingField"][] | null;
      /** @description 재색인이 끝난 때. 기록이 없으면 null */
      finished_at: components["schemas"]["UtcTime"] | null;
      /** @description 재색인의 결과. `switched`는 이 버전으로 바꾼 것이고 `kept`는 옛 버전을 그대로 둔 것이다. 기록이 없으면 null */
      outcome: components["schemas"]["ReindexOutcome"] | null;
      /**
       * Failed Searchable
       * @description 끝났을 때 새 조각을 만들지 못했지만 옛 설정의 조각으로 검색되는 문서 수
       */
      failed_searchable: number | null;
      /**
       * Failed Missing
       * @description 끝났을 때 새 조각을 만들지 못했고 검색에서 빠진 문서 수
       */
      failed_missing: number | null;
      /** @description 실패한 문서에 가장 많은 오류 코드. 실패가 없거나 기록이 없으면 null */
      top_failure_code: components["schemas"]["ErrorCode"] | null;
    };
    /**
     * IndexVersionStatus
     * @description 색인 버전의 상태. 현재 버전과 만드는 중인 버전을 합쳐 살아 있는 버전이라
     *     부른다(GLOSSARY.md).
     * @enum {string}
     */
    IndexVersionStatus: "building" | "current" | "retired";
    /**
     * IngestAction
     * @description 수집이 문서에 한 일. `unchanged`만 200이고 나머지 넷은 202다.
     * @enum {string}
     */
    IngestAction: "created" | "updated" | "unchanged" | "restored" | "requeued";
    /**
     * IngestResponse
     * @description 수집 응답. `job_id`는 작업이 없으면 null이다.
     *
     *     작업이 없는 경우는 `unchanged`와, 보관 조각이 대상 버전을 모두 채운 `restored`와, 조각이 없는
     *     건너뜀 문서의 `restored`다. 다만 모두 채웠어도 옛 설정의 조각이 돌아왔거나 앞선 색인이 실패한
     *     문서면 작업이 있다.
     */
    IngestResponse: {
      /** @description 수집이 문서에 한 일 */
      action: components["schemas"]["IngestAction"];
      /**
       * Document Id
       * Format: uuid
       * @description 문서의 식별자(UUIDv7)
       */
      document_id: string;
      /**
       * Job Id
       * @description 넣은 작업의 식별자. 작업이 없으면 null
       */
      job_id: string | null;
    };
    /**
     * InstallationResponse
     * @description 설치가 정하는 값. 화면의 "설치가 정하는 것" 절과 지식베이스 생성 창이 쓴다.
     */
    InstallationResponse: {
      /** Embedding Model */
      embedding_model: string;
      /** Embedding Dimensions */
      embedding_dimensions: number;
      /**
       * Reranker Installed
       * @description 설치에 리랭커 서버가 있는지
       */
      reranker_installed: boolean;
      /**
       * Reranker Model
       * @description 리랭커 서버의 모델. 서버가 없으면 null
       */
      reranker_model: string | null;
      /** @description 생성 창이 처음 채울 청킹 값 */
      default_chunking: components["schemas"]["ChunkingResponse"];
      /**
       * Chunking Strategies
       * @description 고를 수 있는 청킹 전략
       */
      chunking_strategies: string[];
    };
    /** IssueTokenRequest */
    IssueTokenRequest: {
      /**
       * Name
       * @description 토큰의 이름
       */
      name: string;
      /** @description `admin`은 REST와 MCP 전부, `reader`는 MCP만 */
      role: components["schemas"]["TokenRole"];
      /**
       * Knowledge Bases
       * @description `reader`가 볼 지식베이스의 UUID. 비면 전부. `admin`에는 줄 수 없다
       */
      knowledge_bases?: string[];
      /**
       * Expires At
       * @description 만료 시각(오프셋이 붙은 ISO 8601). 지난 시각이면 422
       */
      expires_at?: string | null;
    };
    /** IssuedTokenResponse */
    IssuedTokenResponse: {
      /**
       * Id
       * Format: uuid
       */
      id: string;
      /** Name */
      name: string;
      role: components["schemas"]["TokenRole"];
      /**
       * Knowledge Bases
       * @description 토큰이 닿는 지식베이스. 비면 전부에 닿는다
       */
      knowledge_bases: components["schemas"]["ScopedKnowledgeBaseResponse"][];
      /** Expires At */
      expires_at: string | null;
      /**
       * Revoked At
       * @description 회수한 시각. 회수하지 않았으면 null. 회수한 토큰도 목록에 남는다
       */
      revoked_at: string | null;
      /**
       * Created At
       * Format: date-time
       */
      created_at: string;
      /**
       * Token
       * @description 토큰 원문. 이 응답에만 나오고 다시 볼 수 없다
       */
      token: string;
    };
    /**
     * JobDetailResponse
     * @description 작업 행과 그 문서의 결과. 수집이 끝났는지는 작업의 상태가 아니라 문서의 상태와 색인 상태,
     *     그리고 `active_jobs_remain`으로 본다. 넣은 문서를 찾을 수 있는지는 작업이 아니라 문서의
     *     상태(`indexed`)로 본다.
     */
    JobDetailResponse: {
      job: components["schemas"]["JobResponse"];
      document: components["schemas"]["DocumentResponse"] | null;
      /**
       * Active Jobs Remain
       * @description 같은 문서에 대기·실행 중인 작업이 남았는지(이 작업 자신이 그렇다면 참). 작업이 없어도 검색 사본에 반영되기 전이면 넣은 문서를 아직 찾을 수 없다. 찾을 수 있는지는 작업이 아니라 문서의 상태로 본다
       */
      active_jobs_remain: boolean;
    };
    /**
     * JobKind
     * @description 작업의 종류 열. 색인 작업(`index_document`)만 문서를 가리키고 원천 단위 작업(`sync_source`,
     *     `delete_source`, `restore_source`, `move_source_group`)은 원천을 가리킨다. 정리 작업(`cleanup`),
     *     백업 작업(`backup`), 맞추기 작업(`reconcile_knowledge_base`)은 둘 다 가리키지 않는다. 맞추기
     *     작업은 지식베이스의 UUID를 옵션에 담는다(주인 없는 버전을 비우는 작업은 그 값을 비운다).
     *     평가 작업(`run_evaluation`)과 판정 작업(`judge_evaluation`)도 문서와 원천을 가리키지 않고 평가
     *     실행의 UUID를 옵션의 `run_id`에 담는다. 작업자가 색인 작업보다 먼저 꺼내는 아홉은
     *     `NON_INDEX_JOB_KINDS`다.
     * @enum {string}
     */
    JobKind:
      | "index_document"
      | "sync_source"
      | "delete_source"
      | "restore_source"
      | "move_source_group"
      | "cleanup"
      | "backup"
      | "reconcile_knowledge_base"
      | "run_evaluation"
      | "judge_evaluation";
    /** JobListResponse */
    JobListResponse: {
      /** Jobs */
      jobs: components["schemas"]["JobResponse"][];
    };
    /** JobResponse */
    JobResponse: {
      /**
       * Id
       * Format: uuid
       */
      id: string;
      kind: components["schemas"]["JobKind"];
      /**
       * Document Id
       * @description 색인 작업만 문서를 가리킨다
       */
      document_id: string | null;
      /**
       * Source
       * @description 원천 단위 작업이 가리키는 원천의 이름. 그 밖에는 null
       */
      source: string | null;
      /** @description 그 작업이 끝난 모양이다. 문서의 결과가 아니다 */
      status: components["schemas"]["JobStatus"];
      /** Attempts */
      attempts: number;
      run_after: components["schemas"]["UtcTime"];
      leased_until: components["schemas"]["UtcTime"] | null;
      /** Worker Id */
      worker_id: string | null;
      last_error_code: components["schemas"]["ErrorCode"] | null;
      /**
       * Request Id
       * Format: uuid
       */
      request_id: string;
      created_at: components["schemas"]["UtcTime"];
      started_at: components["schemas"]["UtcTime"] | null;
      finished_at: components["schemas"]["UtcTime"] | null;
    };
    /**
     * JobStatus
     * @enum {string}
     */
    JobStatus: "queued" | "running" | "succeeded" | "failed";
    JsonValue: unknown;
    /**
     * JudgeFailureCategory
     * @description 판정기가 실패한 갈래. 실행에 코드와 함께 적는다(eval-screen 명세 "LLM 관련성 판정"). LLM이
     *     돌려준 글은 싣지 않는다.
     * @enum {string}
     */
    JudgeFailureCategory: "no_response" | "authentication" | "usage_limit" | "other_rejection";
    /**
     * JudgmentResponse
     * @description 실행의 LLM 관련성 판정. 지표는 판정으로 바뀌지 않는다.
     */
    JudgmentResponse: {
      /** @description 판정의 상태. `stopped`는 도는 동안 지식베이스의 허용이 꺼져 멈춘 것이다 */
      status: components["schemas"]["JudgmentStatus"];
      /** @description 판정값이 선 조각의 수(`measured`)와 판정할 조각의 수(`total`) */
      progress: components["schemas"]["RunProgressResponse"];
      /** @description 건너뜀, 실패, 멈춤의 까닭. 그 밖에는 null */
      reason: components["schemas"]["ErrorCode"] | null;
      /** @description 판정기 때문에 실패했을 때의 갈래 */
      failure_category: components["schemas"]["JudgeFailureCategory"] | null;
      /**
       * Model
       * @description 판정을 건 LLM의 모델 이름. 건 적이 없으면 null
       */
      model: string | null;
      /** @description 판정이 끝남, 실패, 멈춤, 취소로 닫힌 때(UTC). 그 밖에는 null */
      finished_at: components["schemas"]["UtcTime"] | null;
      /**
       * Relevant Rate
       * @description 판정한 조각 가운데 LLM이 관련 있다고 본 비율. 판정이 끝남이 아니거나 판정한 조각이 없으면 null
       */
      relevant_rate: number | null;
      /**
       * Agreement Rate
       * @description 기대 근거에 닿은 조각 가운데 LLM도 관련 있다고 본 비율. 판정이 끝남이 아니거나 닿은 조각이 없으면 null
       */
      agreement_rate: number | null;
      /**
       * Candidate Count
       * @description 빠진 정답 후보(기대 근거에는 없는데 LLM이 관련 있다고 본 조각)의 수. 판정이 끝남이 아니면 null
       */
      candidate_count: number | null;
    };
    /**
     * JudgmentStatus
     * @description 실행의 판정 상태 여덟. `stopped`는 도는 동안 허용이 꺼져 멈춘 것이다.
     * @enum {string}
     */
    JudgmentStatus:
      "none" | "queued" | "running" | "completed" | "failed" | "skipped" | "stopped" | "cancelled";
    /**
     * KnowledgeBaseCoverageResponse
     * @description 지식베이스 하나에 세트의 문서가 몇 건 들어 있는지.
     */
    KnowledgeBaseCoverageResponse: {
      /**
       * Id
       * Format: uuid
       */
      id: string;
      /**
       * Name
       * @description 지식베이스의 이름
       */
      name: string;
      /**
       * Current Version Number
       * @description 현재 색인 버전의 번호. 현재 버전이 없으면 null
       */
      current_version_number: number | null;
      /**
       * Reranker Enabled
       * @description 이 지식베이스가 리랭커를 쓰는지
       */
      reranker_enabled: boolean;
      /**
       * Reindexing
       * @description 재색인 중인지
       */
      reindexing: boolean;
      /**
       * Document Count
       * @description 세트의 문서 가운데 지금 있고 삭제되지 않았으며 이 지식베이스에 드는 문서의 수
       */
      document_count: number;
    };
    /** KnowledgeBaseDetailResponse */
    KnowledgeBaseDetailResponse: {
      evaluation_runs_to_delete: components["schemas"]["EvaluationRunsToDeleteResponse"];
      evaluation_schedules_to_delete: components["schemas"]["EvaluationSchedulesToDeleteResponse"];
      /**
       * Evaluation Blockers
       * @description 삭제를 막는 실행. 있으면 삭제를 `evaluation_in_progress`(409)로 거절한다
       */
      evaluation_blockers: components["schemas"]["EvaluationBlockerResponse"][];
      /**
       * Id
       * Format: uuid
       * @description 지식베이스의 UUID. 지식베이스를 가리키는 모든 요청이 이 값을 쓴다
       */
      id: string;
      /** Name */
      name: string;
      /** Description */
      description: string;
      /**
       * Is Default
       * @description 기본 지식베이스인지. 지식베이스를 적지 않은 호출이 쓴다
       */
      is_default: boolean;
      /**
       * Document Count
       * @description 그룹 집합에 드는 그룹의, 지워지지 않은 문서 수
       */
      document_count: number;
      /**
       * Chunk Count
       * @description 현재 색인 버전에서 그 지식베이스에 든 그룹의 문서가 가진 조각 수의 합(색인 상태에 적힌 수). 현재 버전이 없으면 0
       */
      chunk_count: number;
      /** @description 현재 색인 버전. 아직 없으면 null */
      current_index_version: components["schemas"]["IndexVersionResponse"] | null;
      /**
       * Reindex Needed
       * @description 지식베이스의 지금 설정에서 계산한 버전 요소가 현재 버전과 다르면 참
       */
      reindex_needed: boolean;
      /**
       * Reindex Reasons
       * @description 다시 색인해야 하는 까닭의 코드 목록. 필요 없으면 빈 목록이다. 현재 버전이 없고 문서도 없으면 `reindex_needed`는 참이어도 빈 목록이다
       */
      reindex_reasons: components["schemas"]["ReindexReason"][];
      /** @description 만드는 중인 버전의 진행. 재색인 중이 아니면 null */
      building: components["schemas"]["BuildProgressResponse"] | null;
      /** @description 마지막으로 끝난 재색인. 재색인한 적이 없으면 null */
      last_reindex: components["schemas"]["LastReindexResponse"] | null;
      /**
       * Groups
       * @description 든 그룹. 이름 순
       */
      groups: components["schemas"]["KnowledgeBaseGroupResponse"][];
      /**
       * Search Blocked
       * @description 최소 점수 기본값이 있는데 쓸 리랭커가 없어 검색이 `search_unavailable`로 거부되는 상태면 참
       */
      search_blocked: boolean;
      /**
       * Llm Export Allowed
       * @description LLM으로 내보내기 허용. 참이면 검색 평가의 LLM 판정이 이 지식베이스의 질의와 조각의 글을 설치 밖의 LLM으로 보낼 수 있다
       */
      llm_export_allowed: boolean;
      settings: components["schemas"]["KnowledgeBaseSettingsResponse"];
      reindex_misses: components["schemas"]["ReindexMissesResponse"];
      /** @description 현재 색인 버전의 검색 사본. 현재 버전이 없으면 null */
      search_copy: components["schemas"]["SearchCopyProgressResponse"] | null;
      /**
       * Index Versions
       * @description 물러난 버전까지 모든 색인 버전. 최근 순
       */
      index_versions: components["schemas"]["IndexVersionResponse"][];
      installation: components["schemas"]["InstallationResponse"];
      /**
       * Reader Token Count
       * @description 이 지식베이스를 범위에 적은, 회수되지 않은 읽기 토큰의 수. 범위를 적지 않은 토큰은 세지 않는다
       */
      reader_token_count: number;
    };
    /**
     * KnowledgeBaseGroupResponse
     * @description 지식베이스에 든 그룹 하나. 문서와 조각의 수는 그 그룹만의 수다.
     */
    KnowledgeBaseGroupResponse: {
      /**
       * Id
       * Format: uuid
       */
      id: string;
      /** Name */
      name: string;
      /** Is Default */
      is_default: boolean;
      /**
       * Document Count
       * @description 그 그룹의 지워지지 않은 문서 수
       */
      document_count: number;
      /**
       * Chunk Count
       * @description 그 그룹의 문서가 현재 색인 버전에 가진 조각 수. 색인 상태에 적힌 수의 합이다
       */
      chunk_count: number;
    };
    /** KnowledgeBaseListResponse */
    KnowledgeBaseListResponse: {
      /** Knowledge Bases */
      knowledge_bases: components["schemas"]["KnowledgeBaseResponse"][];
      installation: components["schemas"]["InstallationResponse"];
    };
    /**
     * KnowledgeBaseRefResponse
     * @description 지식베이스 하나를 가리키는 짧은 값.
     */
    KnowledgeBaseRefResponse: {
      /**
       * Id
       * Format: uuid
       * @description 지식베이스의 UUID
       */
      id: string;
      /**
       * Name
       * @description 지식베이스 이름
       */
      name: string;
    };
    /** KnowledgeBaseResponse */
    KnowledgeBaseResponse: {
      /**
       * Id
       * Format: uuid
       * @description 지식베이스의 UUID. 지식베이스를 가리키는 모든 요청이 이 값을 쓴다
       */
      id: string;
      /** Name */
      name: string;
      /** Description */
      description: string;
      /**
       * Is Default
       * @description 기본 지식베이스인지. 지식베이스를 적지 않은 호출이 쓴다
       */
      is_default: boolean;
      /**
       * Document Count
       * @description 그룹 집합에 드는 그룹의, 지워지지 않은 문서 수
       */
      document_count: number;
      /**
       * Chunk Count
       * @description 현재 색인 버전에서 그 지식베이스에 든 그룹의 문서가 가진 조각 수의 합(색인 상태에 적힌 수). 현재 버전이 없으면 0
       */
      chunk_count: number;
      /** @description 현재 색인 버전. 아직 없으면 null */
      current_index_version: components["schemas"]["IndexVersionResponse"] | null;
      /**
       * Reindex Needed
       * @description 지식베이스의 지금 설정에서 계산한 버전 요소가 현재 버전과 다르면 참
       */
      reindex_needed: boolean;
      /**
       * Reindex Reasons
       * @description 다시 색인해야 하는 까닭의 코드 목록. 필요 없으면 빈 목록이다. 현재 버전이 없고 문서도 없으면 `reindex_needed`는 참이어도 빈 목록이다
       */
      reindex_reasons: components["schemas"]["ReindexReason"][];
      /** @description 만드는 중인 버전의 진행. 재색인 중이 아니면 null */
      building: components["schemas"]["BuildProgressResponse"] | null;
      /** @description 마지막으로 끝난 재색인. 재색인한 적이 없으면 null */
      last_reindex: components["schemas"]["LastReindexResponse"] | null;
      /**
       * Groups
       * @description 든 그룹. 이름 순
       */
      groups: components["schemas"]["KnowledgeBaseGroupResponse"][];
      /**
       * Search Blocked
       * @description 최소 점수 기본값이 있는데 쓸 리랭커가 없어 검색이 `search_unavailable`로 거부되는 상태면 참
       */
      search_blocked: boolean;
      /**
       * Llm Export Allowed
       * @description LLM으로 내보내기 허용. 참이면 검색 평가의 LLM 판정이 이 지식베이스의 질의와 조각의 글을 설치 밖의 LLM으로 보낼 수 있다
       */
      llm_export_allowed: boolean;
    };
    /**
     * KnowledgeBaseSettingsResponse
     * @description 지식베이스의 지금 설정. 다음 재색인이 새 버전에 적는 값이다.
     */
    KnowledgeBaseSettingsResponse: {
      /** Embedding Endpoint */
      embedding_endpoint: string;
      /** Embedding Model */
      embedding_model: string;
      /** Embedding Dimensions */
      embedding_dimensions: number;
      /** Reranker Endpoint */
      reranker_endpoint: string | null;
      /** Reranker Model */
      reranker_model: string | null;
      chunking: components["schemas"]["ChunkingResponse"];
      /**
       * Reranker Enabled
       * @description 리랭커 사용. 설치에서 리랭커를 뺐다가 다시 넣어도 이 선택은 남는다
       */
      reranker_enabled: boolean;
      /**
       * Min Score
       * @description 검색의 최소 점수 기본값. 비어 있으면 거르지 않는다(null)
       */
      min_score: number | null;
    };
    /**
     * LastBackupResponse
     * @description 그 예약의 가장 최근 기록. 다 된 백업이나 실패 기록이다.
     */
    LastBackupResponse: {
      /**
       * Started At
       * Format: date-time
       * @description 그 백업을 시작한 때(UTC)
       */
      started_at: string;
      /** @description 다 됨이나 실패 */
      status: components["schemas"]["BackupOutcome"];
    };
    /**
     * LastReindexResponse
     * @description 마지막으로 끝난 재색인. 만드는 중인 재색인은 `building`이 낸다. 이 기록이 생기기 전에 끝난
     *     재색인은 번호와 시작한 때만 있고 나머지는 null이다.
     */
    LastReindexResponse: {
      /**
       * Number
       * @description 그 재색인이 만든 색인 버전의 번호
       */
      number: number;
      started_at: components["schemas"]["UtcTime"];
      finished_at: components["schemas"]["UtcTime"] | null;
      outcome: components["schemas"]["ReindexOutcome"] | null;
      /** Failed Searchable */
      failed_searchable: number | null;
      /** Failed Missing */
      failed_missing: number | null;
      top_failure_code: components["schemas"]["ErrorCode"] | null;
    };
    /**
     * LatestDiagnosticBundleResponse
     * @description 가장 최근 묶음의 점검 결과. 묶음을 읽지 못하면 `checks`만 `null`이다.
     */
    LatestDiagnosticBundleResponse: {
      /**
       * Name
       * @description 묶음 파일의 이름
       */
      name: string;
      /**
       * Created At
       * Format: date-time
       * @description 만든 때(UTC)
       */
      created_at: string;
      /**
       * Checks
       * @description 점검마다의 결과. 묶음 파일을 읽지 못하면 `null`
       */
      checks: components["schemas"]["DiagnosticCheckResponse"][] | null;
    };
    /** LoginRequest */
    LoginRequest: {
      /**
       * Name
       * @description 계정 이름. 영문 대문자는 소문자로 본다
       */
      name: string;
      /**
       * Password
       * @description 비밀번호
       */
      password: string;
    };
    /** MeResponse */
    MeResponse: {
      /**
       * Name
       * @description 로그인한 계정의 이름
       */
      name: string;
      /** @description 계정의 단계 */
      tier: components["schemas"]["OperatorTier"];
      /**
       * Token Minutes
       * @description 짧은 JWT의 수명(분). 화면이 끊김 안내에 쓴다
       */
      token_minutes: number;
      /**
       * Max Upload Mb
       * @description 올릴 수 있는 파일의 크기 상한(MiB)
       */
      max_upload_mb: number;
    };
    /**
     * MetricsComparisonResponse
     * @description 함께 든 질의만으로 다시 계산한 지표. 차이는 오른쪽에서 왼쪽을 뺀 것이다.
     */
    MetricsComparisonResponse: {
      left: components["schemas"]["StageMetricsResponse"];
      right: components["schemas"]["StageMetricsResponse"];
      difference: components["schemas"]["StageDeltaResponse"];
    };
    /**
     * MissCause
     * @description 놓친 질의가 검색 흐름의 어디에서 떨어졌는지(탈락 지점).
     * @enum {string}
     */
    MissCause: "no_matching_chunk" | "not_in_candidates" | "lost_in_fusion" | "lost_in_rerank";
    /** NeedsCheckKnowledgeBase */
    NeedsCheckKnowledgeBase: {
      /**
       * Id
       * Format: uuid
       */
      id: string;
      /**
       * Name
       * @description 지식베이스의 이름
       */
      name: string;
    };
    /**
     * NeedsCheckProblem
     * @description 확인이 필요한 까닭 하나.
     */
    NeedsCheckProblem: {
      /** @description 기대 근거가 지금 문서와 맞지 않는 까닭. 뒤에 늘 수 있다 */
      problem: components["schemas"]["EvidenceProblem"];
      /**
       * Query Count
       * @description 이 까닭의 기대 근거가 하나라도 있는 질의의 수
       */
      query_count: number;
    };
    /**
     * NeedsCheckResponse
     * @description 기대 근거가 지금 문서와 맞지 않는 질의.
     */
    NeedsCheckResponse: {
      /**
       * Query Count
       * @description 확인이 필요한 질의의 수
       */
      query_count: number;
      /**
       * Problems
       * @description 까닭마다의 수. 없는 까닭은 싣지 않는다. 한 질의에 까닭이 여럿일 수 있어 더한 값이 `query_count`보다 클 수 있다
       */
      problems: components["schemas"]["NeedsCheckProblem"][];
      /** @description `document_not_in_knowledge_base`를 가릴 때 댄 지식베이스. 이 세트로 가장 최근에 평가를 시작한 것이고, 평가를 돌린 적이 없으면 null이며 그 까닭을 세지 않는다 */
      knowledge_base: components["schemas"]["NeedsCheckKnowledgeBase"] | null;
    };
    /**
     * NotStartedReason
     * @description 일정의 회차가 시작하지 않은 까닭. 앞 평가가 대기 중이었는지 돌고 있었는지다.
     * @enum {string}
     */
    NotStartedReason: "queued" | "running";
    /**
     * OperatorTier
     * @description 계정의 단계. 시스템 관리자는 하나뿐이고 지울 수 없다. 인증 토큰의 역할 `admin`과 글자가
     *     같지만 칸이 다르다(계정은 `tier`, 토큰은 `role`).
     * @enum {string}
     */
    OperatorTier: "system_admin" | "admin";
    /**
     * OverallStatus
     * @description 화면이 보이는 문서 상태 일곱(대기, 수집 중, 성공, 지식베이스 없음, 건너뜀, 실패, 삭제됨).
     *     문서 상태와 색인 작업, 지식베이스마다 볼 버전의 색인 상태를 합쳐 서버가 정한다(명세 "화면이 쓰는
     *     조회"). 지식베이스 없음은 파싱을 마쳤지만 볼 버전이 하나도 없어 검색에 나오지 않는 문서다.
     * @enum {string}
     */
    OverallStatus:
      "waiting" | "ingesting" | "indexed" | "no_knowledge_base" | "skipped" | "failed" | "deleted";
    /**
     * PageEvidenceRequest
     * @description 쪽으로 정하는 기대 근거.
     */
    PageEvidenceRequest: {
      /**
       * @description discriminator enum property added by openapi-typescript
       * @enum {string}
       */
      kind: "page";
      /**
       * Source
       * @description 문서를 가진 원천의 이름
       */
      source: string;
      /**
       * Key
       * @description 그 원천 안의 문서 키
       */
      key: string;
      /**
       * Page
       * @description 문서의 쪽. 1 이상의 정수다
       */
      page: number;
    };
    /**
     * PassageCandidateEvidenceRequest
     * @description 후보를 글귀로 추가한다.
     */
    PassageCandidateEvidenceRequest: {
      /**
       * @description discriminator enum property added by openapi-typescript
       * @enum {string}
       */
      kind: "passage";
      /**
       * Passage
       * @description 그 조각의 글과 지금의 문서에 모두 있어야 하는 글귀. 앞뒤 공백을 떼고 1자 이상 2,000자 이하다
       */
      passage: string;
    };
    /**
     * PassageEvidenceRequest
     * @description 글귀로 정하는 기대 근거.
     */
    PassageEvidenceRequest: {
      /**
       * @description discriminator enum property added by openapi-typescript
       * @enum {string}
       */
      kind: "passage";
      /**
       * Source
       * @description 문서를 가진 원천의 이름
       */
      source: string;
      /**
       * Key
       * @description 그 원천 안의 문서 키
       */
      key: string;
      /**
       * Passage
       * @description 문서에 있어야 하는 글귀. 앞뒤 공백을 떼고 1자 이상 2,000자 이하다
       */
      passage: string;
    };
    /** PasswordLinkResponse */
    PasswordLinkResponse: {
      /** Name */
      name: string;
      /**
       * Link Token
       * @description 비밀번호 링크의 토큰. 이 응답에만 나오고 다시 볼 수 없다. 서버에는 해시만 둔다
       */
      link_token: string;
      /**
       * Link Expires At
       * Format: date-time
       * @description 링크를 쓸 수 없게 되는 때(이 시각부터 못 쓴다). 만든 때부터 24시간 뒤
       */
      link_expires_at: string;
    };
    /** PreparingKnowledgeBaseResponse */
    PreparingKnowledgeBaseResponse: {
      /** @description `ready` 쓸 수 있음, `filling` 채우는 중, `waiting` 시작을 기다림 */
      state: components["schemas"]["CopyReadiness"];
      /**
       * Total Chunks
       * @description 그 색인 버전의 조각 수
       */
      total_chunks: number;
      /**
       * Filled Chunks
       * @description 사본에 채운 조각 수
       */
      filled_chunks: number;
      /**
       * Id
       * Format: uuid
       */
      id: string;
      /** Name */
      name: string;
    };
    /**
     * ProblemDetails
     * @description REST 오류 응답의 본문. `detail`은 선택이고 질의나 문서 내용을 담지 않는다.
     */
    ProblemDetails: {
      /**
       * Type
       * @description 문제 유형. 지금은 늘 `about:blank`다.
       * @default about:blank
       */
      type?: string;
      /**
       * Title
       * @description 사람이 읽는 짧은 제목
       */
      title: string;
      /**
       * Status
       * @description HTTP 상태 코드
       */
      status: number;
      /** @description 기계가 읽는 오류 코드 */
      code: components["schemas"]["ErrorCode"];
      /**
       * Request Id
       * Format: uuid
       * @description 요청 ID(UUIDv7). 응답 헤더 `X-Request-Id`와 같다
       */
      request_id: string;
      /**
       * Detail
       * @description 자세한 설명(선택)
       */
      detail?: string | null;
    };
    /**
     * QdrantStatus
     * @description 대시보드가 보는 Qdrant의 상태. `ok`가 아니면 검색 사본이 막힌 까닭이다. `worker_bad_key`는
     *     서버의 키는 받아들여지는데 작업자에 적은 키가 거절당한 것이다.
     * @enum {string}
     */
    QdrantStatus: "ok" | "unreachable" | "bad_key" | "worker_bad_key" | "no_space" | "rejected";
    /**
     * QueryStyle
     * @description 질의의 문체.
     * @enum {string}
     */
    QueryStyle: "sentence" | "keyword";
    /**
     * QueryStylePreviewRequest
     * @description 문체 추정해 보기의 본문.
     */
    QueryStylePreviewRequest: {
      /**
       * Query
       * @description 질의의 글. 앞뒤 공백을 떼고 1자 이상 1,000자 이하다
       */
      query: string;
    };
    /** QueryStylePreviewResponse */
    QueryStylePreviewResponse: {
      /** @description 추정한 문체 */
      style: components["schemas"]["QueryStyle"];
    };
    /**
     * RankChangeGroupResponse
     * @description 순위가 바뀐 갈래 하나.
     */
    RankChangeGroupResponse: {
      /**
       * Total
       * @description 이 갈래의 전체 질의 수
       */
      total: number;
      /**
       * Queries
       * @description 오른쪽 세트의 차례로 처음 50건
       */
      queries: components["schemas"]["RankedQueryResponse"][];
    };
    /**
     * RankChangesResponse
     * @description 고른 단계에서 처음 닿은 순위로 가른 다섯 갈래.
     */
    RankChangesResponse: {
      /** @description 왼쪽은 10위 안, 오른쪽은 밖 */
      newly_missed: components["schemas"]["RankChangeGroupResponse"];
      /** @description 왼쪽은 10위 밖, 오른쪽은 안 */
      newly_found: components["schemas"]["RankChangeGroupResponse"];
      moved_down: components["schemas"]["RankChangeGroupResponse"];
      moved_up: components["schemas"]["RankChangeGroupResponse"];
      unchanged: components["schemas"]["RankChangeGroupResponse"];
    };
    /**
     * RankedQueryResponse
     * @description 함께 든 질의 하나의 두 순위. 글, 문체, 꼬리표는 오른쪽 실행의 것이다.
     */
    RankedQueryResponse: {
      /** Query */
      query: string;
      style: components["schemas"]["QueryStyle"];
      /** Tags */
      tags: string[];
      /**
       * Left Run Query Id
       * Format: uuid
       */
      left_run_query_id: string;
      /**
       * Right Run Query Id
       * Format: uuid
       */
      right_run_query_id: string;
      /**
       * Left Rank
       * @description 처음 닿은 순위. 위쪽 10개 안에 없으면 null
       */
      left_rank: number | null;
      /**
       * Right Rank
       * @description 처음 닿은 순위. 위쪽 10개 안에 없으면 null
       */
      right_rank: number | null;
    };
    /**
     * ReindexMissesResponse
     * @description 지금 색인 버전을 만든 재색인에서 새 조각을 만들지 못해 지금도 실패인 문서의 수다. 재색인이
     *     끝난 뒤에 새로 실패한 문서는 세지 않는다.
     */
    ReindexMissesResponse: {
      /**
       * Searchable
       * @description 옛 설정의 조각으로 계속 검색되는 문서 수
       */
      searchable: number;
      /**
       * Missing
       * @description 조각이 없어 검색되지 않는 문서 수
       */
      missing: number;
      /**
       * Missing By Model
       * @description 검색되지 않는 문서 가운데, 임베딩 모델을 바꾼 재색인이라 옛 설정의 조각을 쓰지 못한 문서 수. 재색인 뒤에 내용이 바뀐 문서는 세지 않는다
       */
      missing_by_model: number;
    };
    /**
     * ReindexOutcome
     * @description 끝난 재색인의 결과. `switched`는 새 색인으로 바뀐 것이고, `kept`는 새 설정의 조각을 만든
     *     문서가 하나도 없어 옛 색인을 그대로 둔 것이다(qdrant-search 명세 "데이터 모델과
     *     마이그레이션").
     * @enum {string}
     */
    ReindexOutcome: "switched" | "kept";
    /**
     * ReindexReason
     * @description 지식베이스를 다시 색인해야 하는 까닭(backup-upgrade 명세 "업그레이드와 재색인 알림").
     *
     *     선언 순서가 화면의 까닭 문장과 `migrate`의 한 줄이 잇는 차례다. `embedding_changed`와
     *     `chunking_settings_changed`는 운영자가 바꾼 설정이고, 그 뒤 셋은 새 릴리스가 바꾼 것이다.
     *     `no_current_version`은 아직 색인한 적이 없다는 뜻이다.
     * @enum {string}
     */
    ReindexReason:
      | "embedding_changed"
      | "chunking_settings_changed"
      | "chunker_changed"
      | "tokenizer_changed"
      | "schema_changed"
      | "no_current_version";
    /** ReindexResponse */
    ReindexResponse: {
      /**
       * Index Version Id
       * Format: uuid
       * @description 새로 만든 색인 버전(만드는 중이다)의 ID
       */
      index_version_id: string;
      /**
       * Jobs Enqueued
       * @description 새로 넣은 작업 수. 대기 작업이 이미 있던 문서는 그 작업이 맡아 세지 않는다
       */
      jobs_enqueued: number;
    };
    /** ReleaseInfoResponse */
    ReleaseInfoResponse: {
      /**
       * Release
       * @description 릴리스 번호의 글
       */
      release: string;
      /**
       * Contracts
       * @description 계약마다의 이름과 버전. `rag-engine --version`이 찍는 차례와 같다
       */
      contracts: components["schemas"]["ContractVersionResponse"][];
    };
    /**
     * RunEvidenceResponse
     * @description 실행을 시작할 때 뜬 기대 근거 하나.
     */
    RunEvidenceResponse: {
      /** @description 정하는 방식. `document`는 적중률이 후하게 나온다 */
      kind: components["schemas"]["EvidenceKind"];
      /**
       * Source
       * @description 문서를 가진 원천의 이름
       */
      source: string;
      /**
       * Key
       * @description 그 원천 안의 문서 키
       */
      key: string;
      /**
       * Passage
       * @description 글귀. 글귀 방식이 아니면 null
       */
      passage: string | null;
      /**
       * Page
       * @description 쪽. 쪽 방식이 아니면 null
       */
      page: number | null;
      /**
       * Document Id
       * @description 그 원천의 그 키의 문서가 지금 있으면 그 UUID. 원천이나 문서가 삭제됐거나 없으면 null
       */
      document_id: string | null;
      /** @description 평가할 때 문서와 맞지 않아 이 질의를 평가할 수 없게 한 까닭. 맞았으면 null */
      problem: components["schemas"]["EvidenceProblem"] | null;
    };
    /**
     * RunHitResponse
     * @description 질의의 결과에 든 조각 하나. 그때 검색한 글을 담는다.
     */
    RunHitResponse: {
      /**
       * Source
       * @description 문서를 가진 원천의 이름
       */
      source: string;
      /**
       * Key
       * @description 그 원천 안의 문서 키
       */
      key: string;
      /**
       * Document Name
       * @description 평가할 때의 문서 이름
       */
      document_name: string;
      /**
       * Section
       * @description 절 경로의 제목 글을 바깥에서 안쪽 순으로. 문서를 완전히 삭제해 비웠으면 null
       */
      section: string[] | null;
      /**
       * Text
       * @description 그때의 조각 글. 문서를 완전히 삭제해 비웠으면 null
       */
      text: string | null;
      /**
       * Document Id
       * @description 평가할 때의 그 문서가 지금도 있으면 그 UUID. 삭제됐거나 없으면 null
       */
      document_id: string | null;
      /**
       * Stages
       * @description 단계(`vector`, `keyword`, `fused`, `rerank`)마다의 자리. 그 단계의 후보에 들지 못한 단계는 없다
       */
      stages: {
        [key: string]: components["schemas"]["StagePlaceResponse"];
      };
      /**
       * Matched Evidence
       * @description 이 조각이 닿은 기대 근거의 자리(0부터). `evidence`의 순서다
       */
      matched_evidence: number[];
    };
    /**
     * RunMetricsResponse
     * @description 지표의 요약. 단계의 이름은 `vector`, `keyword`, `fused`, `rerank`이고 리랭크를 재지 않은
     *     실행에는 `rerank`가 없다. 리랭크까지 잰 실행에 최소 점수가 있었으면 리랭크 뒤의 위쪽 10개를 그
     *     점수로 거른 참고 값 `min_score`가 더 있다. 조각의 줄을 저장하기 전의 판에서 끝난 실행에는
     *     `min_score`가 없다.
     */
    RunMetricsResponse: {
      /**
       * Stages
       * @description 전체 질의의 단계별 지표
       */
      stages: {
        [key: string]: components["schemas"]["StageMetricsResponse"];
      };
      /**
       * Styles
       * @description 문체마다의 단계별 지표
       */
      styles: {
        [key: string]: {
          [key: string]: components["schemas"]["StageMetricsResponse"];
        };
      };
      /**
       * Tags
       * @description 꼬리표마다의 단계별 지표
       */
      tags: {
        [key: string]: {
          [key: string]: components["schemas"]["StageMetricsResponse"];
        };
      };
      /**
       * Untagged
       * @description 꼬리표가 없는 질의의 단계별 지표. 그런 질의가 없거나 이 칸이 생기기 전에 끝난 실행은 비어 있다
       */
      untagged: {
        [key: string]: components["schemas"]["StageMetricsResponse"];
      };
    };
    /**
     * RunOutcome
     * @enum {string}
     */
    RunOutcome: "found" | "missed" | "unevaluable";
    /** RunProgressResponse */
    RunProgressResponse: {
      /**
       * Measured
       * @description 결과를 저장한 질의의 수. 판정이면 판정값이 선 조각의 수
       */
      measured: number;
      /**
       * Total
       * @description 실행이 잴 질의의 수. 판정이면 판정할 조각의 수
       */
      total: number;
    };
    /**
     * RunQueueResponse
     * @description 대기 중인 실행이 기다리는 것.
     */
    RunQueueResponse: {
      /**
       * Waiting Ahead
       * @description 앞에서 기다리는 평가의 수
       */
      waiting_ahead: number;
      /**
       * Running
       * @description 지금 도는 평가
       */
      running: components["schemas"]["RunningEvaluationResponse"][];
    };
    /**
     * RunSettingsResponse
     * @description 작업자가 돌기 시작할 때의 색인 버전과 지식베이스 설정.
     */
    RunSettingsResponse: {
      /**
       * Index Version Id
       * Format: uuid
       * @description 잰 색인 버전의 UUID
       */
      index_version_id: string;
      /**
       * Index Version Number
       * @description 잰 색인 버전의 번호
       */
      index_version_number: number;
      /** @description 그 색인 버전의 청킹 설정 */
      chunking: components["schemas"]["ChunkingResponse"];
      /**
       * Embedding Model
       * @description 임베딩 모델
       */
      embedding_model: string;
      /**
       * Reranker Enabled
       * @description 지식베이스가 리랭커를 쓰고 있었는지
       */
      reranker_enabled: boolean;
      /**
       * Reranker Model
       * @description 리랭커 모델. 리랭크를 재지 않고 지식베이스도 리랭커를 쓰지 않으면 null
       */
      reranker_model: string | null;
      /**
       * Min Score
       * @description 지식베이스의 최소 점수. 없으면 null
       */
      min_score: number | null;
      /**
       * Candidates
       * @description 검색 후보 수
       */
      candidates: number;
    };
    /**
     * RunStarterResponse
     * @description 누가 시작했거나 취소했는지. 계정이나 토큰을 삭제해도 이름이 남는다.
     */
    RunStarterResponse: {
      /** @description 계정, 관리 토큰, 일정 가운데 무엇인지 */
      kind: components["schemas"]["StarterKind"];
      /**
       * Name
       * @description 계정의 이름이나 토큰의 이름. 일정이면 cron 표현식
       */
      name: string;
    };
    /**
     * RunStatus
     * @description 실행의 상태 여섯. `not_started`는 일정의 회차가 시작하지 못한 기록이다.
     * @enum {string}
     */
    RunStatus: "queued" | "running" | "completed" | "failed" | "cancelled" | "not_started";
    /**
     * RunningEvaluationResponse
     * @description 지금 도는 평가 하나.
     */
    RunningEvaluationResponse: {
      /**
       * Run Id
       * Format: uuid
       */
      run_id: string;
      kind: components["schemas"]["EvaluationRunKind"];
      /** Evaluation Set Name */
      evaluation_set_name: string | null;
      /** Knowledge Base Name */
      knowledge_base_name: string | null;
      progress: components["schemas"]["RunProgressResponse"];
    };
    /**
     * ScopedKnowledgeBaseResponse
     * @description 토큰 범위의 지식베이스 하나.
     */
    ScopedKnowledgeBaseResponse: {
      /**
       * Id
       * Format: uuid
       * @description 지식베이스의 UUID
       */
      id: string;
      /**
       * Name
       * @description 지식베이스의 이름. 그 지식베이스를 지웠으면 null이다(범위의 UUID는 남는다)
       */
      name: string | null;
    };
    /**
     * SearchCopyProgressResponse
     * @description 색인 버전 하나의 검색 사본의 진행. 검색 사본은 검색이 읽는 Qdrant의 사본이다.
     */
    SearchCopyProgressResponse: {
      /** @description `ready` 쓸 수 있음, `filling` 채우는 중, `waiting` 시작을 기다림 */
      state: components["schemas"]["CopyReadiness"];
      /**
       * Total Chunks
       * @description 그 색인 버전의 조각 수
       */
      total_chunks: number;
      /**
       * Filled Chunks
       * @description 사본에 채운 조각 수
       */
      filled_chunks: number;
    };
    /**
     * SearchLatencyResponse
     * @description 최근 `window_hours`시간의 검색 건수와 전체 시간(ms)의 가운데값과 느린 쪽의 값. 한 건도 없으면
     *     `count`가 0이고 둘은 null이다.
     */
    SearchLatencyResponse: {
      /** Window Hours */
      window_hours: number;
      /** Count */
      count: number;
      /**
       * P50 Ms
       * @description 전체 시간의 가운데값(ms)
       */
      p50_ms: number | null;
      /**
       * P95 Ms
       * @description 전체 시간의 느린 쪽의 값(ms). 95번째 백분위
       */
      p95_ms: number | null;
    };
    /**
     * SearchLocation
     * @description 조각의 근거 위치. 조각이 덮는 블록들에서 만든다.
     */
    SearchLocation: {
      /**
       * Page
       * @description 첫 블록의 쪽 번호(1부터). 쪽이 없는 형식이면 null
       */
      page: number | null;
      /**
       * Section
       * @description 절 경로의 제목 글을 바깥에서 안쪽 순으로 담는다. 절이 없으면 빈 배열
       */
      section: string[];
      /** @description 첫 블록의 종류. 낱말이 늘 수 있으니 모르는 낱말은 오류로 다루지 말고 넘긴다 */
      block_kind: components["schemas"]["BlockKind"];
      /**
       * Block Range
       * @description 조각이 덮은 블록 순번의 [처음, 끝]. 0부터이고 양 끝을 포함한다
       */
      block_range: [number, number];
    };
    /**
     * SearchTestRequest
     * @description 검색 시험의 본문. 칸의 뜻과 값의 범위 판정은 MCP `search` 도구의 입력을 따르지만 입력의
     *     모양은 같지 않다. 거르는 조건이 `filter` 객체가 아니라 평평한 칸이고(그룹은 `groups`),
     *     `knowledge_base`는 비울 수 없고, 시각 칸이 받는 글의 꼴이 MCP 도구와 달라 오프셋이 붙은
     *     시각으로 보낸다. 결과 수 `top_k`를 비우면 서버의 기본값을 쓴다. `min_score`를 비우면
     *     지식베이스의 기본값을 따른다.
     */
    SearchTestRequest: {
      /**
       * Query
       * @description 찾을 질문. 저장하지도 로그에 남기지도 않는다
       */
      query: string;
      /**
       * Knowledge Base
       * Format: uuid
       * @description 찾을 지식베이스의 UUID
       */
      knowledge_base: string;
      /**
       * Groups
       * @description 이 그룹의 문서에서만 찾는다. 그룹의 UUID는 지식베이스 목록의 groups에서 얻는다. 비우거나 주지 않으면 그 지식베이스의 모든 그룹에서 찾는다. 없는 그룹의 UUID는 오류 없이 어느 문서에도 맞지 않는다(없는 UUID만 주면 빈 결과다). 뜻은 MCP 검색 도구의 filter.groups와 같다
       */
      groups?: string[] | null;
      /**
       * Top K
       * @description 결과 수의 상한. 비우면 서버의 기본값
       */
      top_k?: number | null;
      /**
       * Min Score
       * @description 이 값보다 리랭크 점수가 낮은 결과를 뺀다(0 이상 1 이하). 비우면 기본값
       */
      min_score?: number | null;
      /**
       * Updated After
       * @description 문서의 갱신일이 이 시각 이후(포함)인 결과만. 오프셋이 붙은 시각
       */
      updated_after?: string | null;
      /**
       * Updated Before
       * @description 문서의 갱신일이 이 시각 이전(제외)인 결과만. 오프셋이 붙은 시각
       */
      updated_before?: string | null;
    };
    /** SearchTestResponse */
    SearchTestResponse: {
      /**
       * Knowledge Base Id
       * Format: uuid
       * @description 검색에 쓴 지식베이스의 UUID
       */
      knowledge_base_id: string;
      /**
       * Knowledge Base
       * @description 검색에 쓴 지식베이스의 이름
       */
      knowledge_base: string;
      /**
       * Results
       * @description 점수 순의 결과. MCP 검색 도구의 결과 항목의 칸에 그룹(group_id, group)을 더한 모델이다. 현재 색인 버전이 없으면 빈 배열이다
       */
      results: components["schemas"]["SearchTestResult"][];
      /**
       * Took Ms
       * @description 서버가 잰 검색 전체 시간(ms)
       */
      took_ms: number;
    };
    /**
     * SearchTestResult
     * @description 검색 시험의 결과 항목. MCP 검색 도구의 결과 항목에 조각이 속한 그룹을 더한 것이다.
     */
    SearchTestResult: {
      /**
       * Chunk Id
       * Format: uuid
       * @description 조각의 식별자
       */
      chunk_id: string;
      /**
       * Document Id
       * Format: uuid
       * @description 문서의 식별자
       */
      document_id: string;
      /**
       * Source
       * @description 원천의 이름
       */
      source: string;
      /**
       * Key
       * @description 원천 안의 문서 키
       */
      key: string;
      /**
       * Title
       * @description 문서의 제목
       */
      title: string;
      /**
       * Text
       * @description 조각 글. 절 경로는 포함하지 않고 `location.section`에 싣는다
       */
      text: string;
      /** @description 근거 위치 */
      location: components["schemas"]["SearchLocation"];
      /** @description 문서의 갱신일(UTC) */
      updated_at: components["schemas"]["UtcDatetime"];
      /**
       * Effective Date
       * @description 시행일. 지금은 늘 null이다
       */
      effective_date: string | null;
      /**
       * Access Groups
       * @description 접근 그룹. 지금은 늘 빈 배열이다
       */
      access_groups: string[];
      /**
       * Metadata
       * @description 문서의 메타데이터
       */
      metadata: {
        [key: string]: components["schemas"]["JsonValue"];
      };
      /**
       * Score
       * @description 리랭커가 있으면 리랭크 점수, 없으면 RRF 점수
       */
      score: number;
      /**
       * Rank
       * @description 순위. 1부터
       */
      rank: number;
      /**
       * Group Id
       * Format: uuid
       * @description 조각이 속한 그룹의 UUID
       */
      group_id: string;
      /**
       * Group
       * @description 조각이 속한 그룹의 이름
       */
      group: string;
    };
    /**
     * SearchUnavailableCause
     * @description 검색 시험의 503 `search_unavailable`을 화면이 가르는 까닭(qdrant-search 명세 "관리 API").
     *     `qdrant_refused`는 비밀 키가 다름, 자리가 없음, 그 밖의 거절을 묶는다. 그 밖의 까닭은 이 목록에
     *     넣지 않는다.
     * @enum {string}
     */
    SearchUnavailableCause:
      "qdrant_unreachable" | "qdrant_refused" | "search_copy_filling" | "embedding_model_changed";
    /**
     * SearchUnavailableProblem
     * @description 검색 시험의 503 `search_unavailable` 응답. 까닭을 가를 수 있으면 `cause`를 싣고, 그 밖의
     *     까닭(시간 제한, 데이터베이스에 닿지 못함, 색인 버전이 바뀌는 중, 리랭커의 실패, 리랭커가 없는데
     *     최소 점수가 있음, 그 밖의 임베딩 실패)이면 칸이 없다(qdrant-search 명세 "관리 API").
     */
    SearchUnavailableProblem: {
      /**
       * Type
       * @description 문제 유형. 지금은 늘 `about:blank`다.
       * @default about:blank
       */
      type?: string;
      /**
       * Title
       * @description 사람이 읽는 짧은 제목
       */
      title: string;
      /**
       * Status
       * @description HTTP 상태 코드
       */
      status: number;
      /** @description 기계가 읽는 오류 코드 */
      code: components["schemas"]["ErrorCode"];
      /**
       * Request Id
       * Format: uuid
       * @description 요청 ID(UUIDv7). 응답 헤더 `X-Request-Id`와 같다
       */
      request_id: string;
      /**
       * Detail
       * @description 자세한 설명(선택)
       */
      detail?: string | null;
      /** @description 검색하지 못한 까닭. `qdrant_unreachable`(Qdrant에 닿지 못함), `qdrant_refused`(Qdrant가 거절함), `search_copy_filling`(검색 사본을 채우는 중), `embedding_model_changed`(임베딩 모델이 바뀜). 그 밖의 까닭이면 칸이 없다 */
      cause?: components["schemas"]["SearchUnavailableCause"] | null;
    };
    /** SetAccountActiveRequest */
    SetAccountActiveRequest: {
      /**
       * Active
       * @description 참이면 활성으로 되돌리고 거짓이면 비활성으로 바꾼다
       */
      active: boolean;
    };
    /** SetPasswordRequest */
    SetPasswordRequest: {
      /**
       * Token
       * @description 비밀번호 링크의 토큰(주소의 `#` 뒤)
       */
      token: string;
      /**
       * Password
       * @description 정할 비밀번호
       */
      password: string;
    };
    /** SetupResponse */
    SetupResponse: {
      /**
       * Needs First Account
       * @description 운영자 계정이 하나도 없으면 참
       */
      needs_first_account: boolean;
    };
    /**
     * SkipReason
     * @description 문서를 건너뛴 까닭. 건너뛴 문서에 붙고, 그 문서를 지워도 남는다(명세 "건너뜀").
     * @enum {string}
     */
    SkipReason: "encrypted" | "no_text";
    /**
     * SourceChangeResponse
     * @description 원천을 지우거나 복구하거나 새 그룹으로 옮기는 작업이 대기 중이거나 도는 동안의 진행.
     *     시작할 때의 전체 수는 어디에도 적어 두지 않으므로 아직 옮기지 않은 문서의 수만 낸다.
     */
    SourceChangeResponse: {
      /**
       * Kind
       * @description 지우는 중이면 `delete`, 복구하는 중이면 `restore`, 문서를 새 그룹으로 옮기는 중이면 `move_group`
       * @enum {string}
       */
      kind: "delete" | "restore" | "move_group";
      /**
       * Job Id
       * Format: uuid
       * @description 그 작업의 식별자
       */
      job_id: string;
      /**
       * Status
       * @description 작업이 대기 중인지 도는 중인지
       * @enum {string}
       */
      status: "queued" | "running";
      /**
       * Remaining Documents
       * @description 아직 옮기지 않은 문서의 수
       */
      remaining_documents: number;
    };
    /**
     * SourceDeletionResponse
     * @description 원천 삭제 요청의 응답(202). 문서를 옮기는 일은 뒤에서 이 작업이 한다.
     */
    SourceDeletionResponse: {
      /**
       * Job Id
       * Format: uuid
       * @description 대기열에 넣은 원천 삭제 작업의 식별자
       */
      job_id: string;
    };
    /**
     * SourceFolderListResponse
     * @description 폴더 하나 아래의 하위 폴더를 이름순으로 낸 한 단계의 목록.
     */
    SourceFolderListResponse: {
      /**
       * Path
       * @description 목록을 낸 폴더의 경로. 부모 폴더 자신은 빈 글자
       */
      path: string;
      /** Folders */
      folders: components["schemas"]["SourceFolderResponse"][];
      /**
       * Truncated
       * @description 폴더가 1000개를 넘어 앞의 1000개만 냈는가
       */
      truncated: boolean;
    };
    /**
     * SourceFolderResponse
     * @description 폴더 목록의 폴더 하나. `used_by`가 있는 폴더는 눌러 내려갈 수 없고, `contains_used`만 참인
     *     폴더는 고를 수 없지만 눌러 내려갈 수 있다.
     */
    SourceFolderResponse: {
      /**
       * Name
       * @description 폴더 이름
       */
      name: string;
      /**
       * Path
       * @description 부모 폴더 기준의 상대 경로. 이 폴더 아래를 보려면 `path` 질의에 그대로 적는다
       */
      path: string;
      /**
       * Selectable
       * @description 원천 폴더로 고를 수 있는가. 쓰는 원천도 품은 쓰임도 없을 때 참
       */
      selectable: boolean;
      /**
       * Used By
       * @description 이 폴더나 그 위의 폴더를 원천 폴더로 쓰는 원천의 이름. 없으면 null
       */
      used_by: string | null;
      /**
       * Contains Used
       * @description 이 폴더 아래 어딘가를 다른 원천이 쓰는가
       */
      contains_used: boolean;
    };
    /**
     * SourceKind
     * @description 원천의 종류. 밀어 넣는 원천(`push`)은 클라이언트가 수집 API로 넣고, 가져오는 원천(`pull`)은
     *     서버가 커넥터로 읽어 온다.
     * @enum {string}
     */
    SourceKind: "push" | "pull";
    /** SourceListResponse */
    SourceListResponse: {
      /** Sources */
      sources: components["schemas"]["SourceResponse"][];
    };
    /** @description 원천 이름. 1~63자이고 영문 소문자, 숫자, `-`, `_`만 쓰며 영문 소문자나 숫자로 시작한다 */
    SourceName: string;
    /** SourceResponse */
    SourceResponse: {
      /** Name */
      name: string;
      kind: components["schemas"]["SourceKind"];
      /**
       * Connector
       * @description 가져오는 원천의 커넥터 이름
       */
      connector: string | null;
      /**
       * Config
       * @description 가져오는 원천의 커넥터 설정
       */
      config: {
        [key: string]: components["schemas"]["JsonValue"];
      } | null;
      /**
       * Group Id
       * @description 가져오는 원천의 문서가 드는 그룹의 UUID
       */
      group_id: string | null;
      /**
       * Group
       * @description 가져오는 원천의 문서가 드는 그룹 이름
       */
      group: string | null;
      /**
       * Schedule
       * @description 가져오는 원천의 일정 표현식. 일정이 없으면 null
       */
      schedule: string | null;
      /** @description 다음 동기화 시각 */
      next_run_at: components["schemas"]["UtcTime"] | null;
      /**
       * Paused
       * @description 가져오는 원천의 일시 중지 여부
       */
      paused: boolean | null;
      /**
       * Exclude Patterns
       * @description 가져오는 원천의 제외 패턴
       */
      exclude_patterns: string[] | null;
      created_at: components["schemas"]["UtcTime"];
      /** @description 지운 원천이 아니면 null */
      deleted_at: components["schemas"]["UtcTime"] | null;
      documents: components["schemas"]["DocumentCountsResponse"];
      /** @description 가장 최근 동기화 기록. 동기화 기록이 없으면 null */
      last_sync: components["schemas"]["SyncRecordResponse"] | null;
      /** @description 원천 삭제, 복구, 그룹 옮기기 작업이 대기 중이거나 도는 동안의 진행. 그 밖에는 null이고, 작업이 다시 시도를 다 쓰고 멈춘 동안에도 null이다 */
      change: components["schemas"]["SourceChangeResponse"] | null;
    };
    /**
     * SourceRestorationResponse
     * @description 원천 복구 요청의 응답(202). 문서를 복구하는 일은 뒤에서 이 작업이 한다.
     */
    SourceRestorationResponse: {
      /**
       * Job Id
       * Format: uuid
       * @description 대기열에 넣은 원천 복구 작업의 식별자
       */
      job_id: string;
      /** @description 가져오는 원천은 복구한 직후의 연결 확인. 밀어 넣는 원천은 null */
      connection_check: components["schemas"]["ConnectionCheckResponse"] | null;
    };
    /**
     * StageDeltaResponse
     * @description 한 단계의 지표의 차이(새 값에서 앞의 값을 뺀 것). 두 실행에 함께 든 질의만으로 다시 계산한
     *     값의 차이라, 실행의 지표 요약끼리 뺀 값과 조금 다를 수 있다.
     */
    StageDeltaResponse: {
      /** Hit At 1 */
      hit_at_1: number;
      /** Hit At 3 */
      hit_at_3: number;
      /** Hit At 5 */
      hit_at_5: number;
      /** Hit At 10 */
      hit_at_10: number;
      /** Mrr */
      mrr: number;
      /** Recall */
      recall: number;
      /** Ndcg At 10 */
      ndcg_at_10: number;
      /** Expected Document Ratio At 10 */
      expected_document_ratio_at_10: number;
    };
    /**
     * StageMetricsResponse
     * @description 한 단계의 지표. 비율은 0과 1 사이다.
     */
    StageMetricsResponse: {
      /**
       * Queries
       * @description 지표를 낸 질의의 수. 평가할 수 없는 질의는 세지 않는다
       */
      queries: number;
      /**
       * Hit At 1
       * @description 상위 1개에 정답이 든 질의의 비율
       */
      hit_at_1: number;
      /**
       * Hit At 3
       * @description 상위 3개에 정답이 든 질의의 비율
       */
      hit_at_3: number;
      /**
       * Hit At 5
       * @description 상위 5개에 정답이 든 질의의 비율
       */
      hit_at_5: number;
      /**
       * Hit At 10
       * @description 상위 10개에 정답이 든 질의의 비율
       */
      hit_at_10: number;
      /**
       * Mrr
       * @description 첫 정답 순위의 역수의 평균
       */
      mrr: number;
      /**
       * Recall
       * @description 상위 10개가 닿은 기대 근거의 비율의 평균
       */
      recall: number;
      /**
       * Ndcg At 10
       * @description nDCG@10의 평균
       */
      ndcg_at_10: number;
      /**
       * Ndcg Truncated
       * @description nDCG의 이상 순위를 상위 10개로 자른 질의의 수
       */
      ndcg_truncated: number;
      /**
       * Expected Document Ratio At 10
       * @description 상위 10개 가운데 기대 근거의 문서에서 나온 조각의 비율의 평균
       */
      expected_document_ratio_at_10: number;
    };
    /**
     * StagePlaceResponse
     * @description 조각이 한 단계의 순위에서 놓인 자리.
     */
    StagePlaceResponse: {
      /**
       * Rank
       * @description 1부터 세는 순위. 위쪽 10개 밖이어도 후보 안의 실제 순위다
       */
      rank: number;
      /**
       * Score
       * @description 그 단계의 점수. 단계마다 뜻이 다르다
       */
      score: number;
    };
    /**
     * StartEvaluationRequest
     * @description 평가 시작의 본문.
     */
    StartEvaluationRequest: {
      /**
       * Evaluation Set Id
       * Format: uuid
       * @description 잴 평가 세트
       */
      evaluation_set_id: string;
      /**
       * Knowledge Base Id
       * Format: uuid
       * @description 잴 지식베이스
       */
      knowledge_base_id: string;
      /**
       * Rerank
       * @description 리랭크 뒤까지 잴지. 적지 않으면 지식베이스의 리랭커 사용 설정을 따른다
       */
      rerank?: boolean | null;
      /**
       * Judge
       * @description 평가가 끝나면 LLM으로 관련성을 판정할지
       * @default false
       */
      judge?: boolean;
    };
    /**
     * StarterKind
     * @enum {string}
     */
    StarterKind: "account" | "token" | "schedule";
    /** SyncRecordListResponse */
    SyncRecordListResponse: {
      /** Sync Records */
      sync_records: components["schemas"]["SyncRecordResponse"][];
    };
    /** SyncRecordResponse */
    SyncRecordResponse: {
      /**
       * Id
       * Format: uuid
       */
      id: string;
      /**
       * Source
       * @description 동기화한 원천의 이름
       */
      source: string;
      /**
       * Job Id
       * @description 동기화 작업. 작업을 넣지 않은 회차는 null
       */
      job_id: string | null;
      /** @description 시작시킨 것. `schedule`이나 `manual` */
      trigger: components["schemas"]["SyncTrigger"];
      /**
       * Options
       * @description 켠 옵션(`apply_empty`, `reread`)
       */
      options: {
        [key: string]: components["schemas"]["JsonValue"];
      };
      status: components["schemas"]["SyncRecordStatus"];
      /**
       * Failure Code
       * @description 실패 사유의 닫힌 코드. 실패가 아니면 null
       */
      failure_code: string | null;
      created_at: components["schemas"]["UtcTime"];
      started_at: components["schemas"]["UtcTime"] | null;
      finished_at: components["schemas"]["UtcTime"] | null;
      /**
       * Listed
       * @description 받은 목록의 건수. 목록을 받지 못했으면 null
       */
      listed: number | null;
      /**
       * Processed
       * @description 목록 가운데 처리를 마친 파일의 수. 성공하면 `listed`와 같고 취소하거나 실패하면 그때까지의 수다. 이 칸이 생기기 전의 기록은 null
       */
      processed: number | null;
      /** @description 운영자가 취소를 요청한 시각. 요청하지 않았거나 이 칸이 생기기 전의 기록은 null */
      cancel_requested_at: components["schemas"]["UtcTime"] | null;
      /**
       * Added
       * @description 새 문서로 넣은 파일(복구한 것 포함)
       */
      added: number;
      /**
       * Updated
       * @description 내용이 바뀌어 다시 넣은 파일
       */
      updated: number;
      /**
       * Deleted
       * @description 삭제 반영으로 임시 삭제한 문서
       */
      deleted: number;
      /**
       * Unchanged
       * @description 내용이 그대로인 파일
       */
      unchanged: number;
      /**
       * Skipped
       * @description 건너뜀 문서의 사유별 개수
       */
      skipped: {
        [key: string]: number;
      };
      /**
       * Not Accepted
       * @description 수집 정책에 걸린 파일의 사유별 개수
       */
      not_accepted: {
        [key: string]: number;
      };
      /**
       * Failed
       * @description 실패한 파일이나 문서의 오류 코드별 개수
       */
      failed: {
        [key: string]: number;
      };
    };
    /**
     * SyncRecordStatus
     * @description 동기화 기록의 상태. `not_started`는 앞 동기화가 돌고 있어 시작하지 않은 일정 회차다.
     * @enum {string}
     */
    SyncRecordStatus: "queued" | "running" | "succeeded" | "failed" | "not_started";
    /**
     * SyncRequest
     * @description 지금 동기화의 본문. 두 옵션 모두 고르지 않으면 거짓이다. 본문을 통째로 비워도 된다.
     */
    SyncRequest: {
      /**
       * Apply Empty
       * @description 빈 목록도 반영한다(문서가 될 파일이 하나도 없어도 삭제를 반영)
       * @default false
       */
      apply_empty?: boolean;
      /**
       * Reread
       * @description 모두 다시 읽는다(변경 확인값이 같아도 파일을 읽어 내용을 견준다)
       * @default false
       */
      reread?: boolean;
    };
    /** SyncRequestedResponse */
    SyncRequestedResponse: {
      /**
       * Sync Record Id
       * Format: uuid
       * @description 동기화 기록의 식별자
       */
      sync_record_id: string;
      /**
       * Job Id
       * Format: uuid
       * @description 대기열에 넣은 동기화 작업의 식별자
       */
      job_id: string;
    };
    /**
     * SyncTrigger
     * @description 동기화를 시작시킨 것. 일정 확인이거나 운영자의 "지금 동기화"다.
     * @enum {string}
     */
    SyncTrigger: "schedule" | "manual";
    /** TokenListResponse */
    TokenListResponse: {
      /** Tokens */
      tokens: components["schemas"]["TokenSummary"][];
    };
    /**
     * TokenRole
     * @enum {string}
     */
    TokenRole: "admin" | "reader";
    /** TokenSummary */
    TokenSummary: {
      /**
       * Id
       * Format: uuid
       */
      id: string;
      /** Name */
      name: string;
      role: components["schemas"]["TokenRole"];
      /**
       * Knowledge Bases
       * @description 토큰이 닿는 지식베이스. 비면 전부에 닿는다
       */
      knowledge_bases: components["schemas"]["ScopedKnowledgeBaseResponse"][];
      /** Expires At */
      expires_at: string | null;
      /**
       * Revoked At
       * @description 회수한 시각. 회수하지 않았으면 null. 회수한 토큰도 목록에 남는다
       */
      revoked_at: string | null;
      /**
       * Created At
       * Format: date-time
       */
      created_at: string;
    };
    /**
     * TooManyQueriesProblem
     * @description 422 `too_many_queries` 응답. 추가를 거절한 평가 세트의 질의 수 상한과, 추가했다면 상한을
     *     넘었을 수를 싣는다(eval-screen 명세 "관리 API").
     */
    TooManyQueriesProblem: {
      /**
       * Type
       * @description 문제 유형. 지금은 늘 `about:blank`다.
       * @default about:blank
       */
      type?: string;
      /**
       * Title
       * @description 사람이 읽는 짧은 제목
       */
      title: string;
      /**
       * Status
       * @description HTTP 상태 코드
       */
      status: number;
      /** @description 기계가 읽는 오류 코드 */
      code: components["schemas"]["ErrorCode"];
      /**
       * Request Id
       * Format: uuid
       * @description 요청 ID(UUIDv7). 응답 헤더 `X-Request-Id`와 같다
       */
      request_id: string;
      /**
       * Detail
       * @description 자세한 설명(선택)
       */
      detail?: string | null;
      /**
       * Max Queries
       * @description 평가 세트 하나의 질의 수 상한
       */
      max_queries: number;
      /**
       * Excess
       * @description 추가했다면 상한을 넘었을 질의의 수
       */
      excess: number;
    };
    /**
     * UpdateBackupScheduleRequest
     * @description 예약을 고치는 본문. 보낸 칸만 고친다. 이름은 받지 않는다.
     */
    UpdateBackupScheduleRequest: {
      /**
       * Schedule
       * @description 일정. 분, 시, 일, 월, 요일 다섯 칸의 cron 표현식이다. 서버의 일정 시간대로 읽는다
       */
      schedule?: string | null;
      /**
       * Retention
       * @description 보관 개수
       */
      retention?: number | null;
    };
    /**
     * UpdateEvaluationScheduleRequest
     * @description 일정을 고치는 본문. 보낸 칸만 고친다. 평가 세트와 지식베이스는 받지 않는다.
     */
    UpdateEvaluationScheduleRequest: {
      /**
       * Schedule
       * @description 일정. 분, 시, 일, 월, 요일 다섯 칸의 cron 표현식이다. 서버의 일정 시간대로 읽는다
       */
      schedule?: string | null;
      /**
       * Rerank
       * @description 회차가 리랭크 뒤까지 잴지
       */
      rerank?: boolean | null;
      /** @description 알리는 하락 폭. 적중률@5나 MRR이 기준 실행보다 얼마나 내려간 것을 떨어짐으로 볼지다. 0보다 크고 1 이하이며 소수 셋째 자리까지다 */
      drop_threshold?: components["schemas"]["DropThreshold"] | null;
      /**
       * Enabled
       * @description 켜거나 끈다. 끄면 다음 실행 시각이 빈다
       */
      enabled?: boolean | null;
      /**
       * Judge
       * @description 회차의 평가가 끝나면 LLM으로 관련성을 판정할지
       */
      judge?: boolean | null;
    };
    /**
     * UpdateEvaluationSetRequest
     * @description 평가 세트 수정의 본문. 보낸 칸만 고친다.
     */
    UpdateEvaluationSetRequest: {
      /**
       * Name
       * @description 새 이름. 규칙은 생성과 같다. 적지 않으면 그대로 둔다
       */
      name?: string | null;
      /**
       * Description
       * @description 새 설명. 빈 글자는 설명을 비운다. 적지 않으면 그대로 둔다
       */
      description?: string | null;
    };
    /**
     * UpdateGroupRequest
     * @description 그룹 수정의 본문. 보낸 칸만 고친다.
     */
    UpdateGroupRequest: {
      /**
       * Name
       * @description 새 이름. 규칙은 생성과 같다. 적지 않으면 그대로 둔다
       */
      name?: string | null;
      /**
       * Description
       * @description 새 설명. 빈 글자는 설명을 비운다. 적지 않으면 그대로 둔다
       */
      description?: string | null;
    };
    /**
     * UpdateKnowledgeBaseRequest
     * @description 지식베이스 수정의 본문. 보낸 칸만 고치고 보내지 않은 칸은 그대로 둔다. `min_score`에 `null`을
     *     보내면 비운다. 그룹은 넣기와 빼기로만 바꾼다. 임베딩 서버와 모델, 리랭커 서버는 고르지 않는다
     *     (ADR 0029).
     */
    UpdateKnowledgeBaseRequest: {
      /**
       * Name
       * @description 지식베이스 이름. 생성의 이름 규칙과 같다. 같은 이름이 있으면 409다. UUID와 화면의 주소는 그대로다. 보내지 않으면(또는 null이면) 그대로 둔다
       */
      name?: string | null;
      /**
       * Description
       * @description 설명. 500자 이하이고 비어도 된다. 보내지 않으면 그대로 둔다
       */
      description?: string | null;
      /** @description 청킹. 세 값을 한 묶음으로 바꾸고, 바꾸면 재색인이 필요해진다. 보내지 않으면 그대로 둔다 */
      chunking?: components["schemas"]["ChunkingRequest"] | null;
      /**
       * Reranker Enabled
       * @description 리랭커 사용. 켜면 서버가 자기 설정의 리랭커 주소와 모델을 적고 끄면 비운다. 보내지 않으면 그대로 둔다
       */
      reranker_enabled?: boolean | null;
      /**
       * Min Score
       * @description 검색의 최소 점수 기본값. 0 이상 1 이하. 보내지 않으면 그대로 두고 null을 보내면 비운다
       */
      min_score?: number | null;
      /**
       * Llm Export Allowed
       * @description LLM으로 내보내기 허용. 켜면 검색 평가의 LLM 판정이 이 지식베이스의 질의와 조각의 글을 설치 밖의 LLM으로 보낼 수 있다. 재색인은 필요하지 않다. 보내지 않으면 그대로 둔다
       */
      llm_export_allowed?: boolean | null;
    };
    /**
     * UpdateSourceRequest
     * @description 가져오는 원천을 고치는 본문. 적은 칸만 고친다. 이름, 갈래, 커넥터는 받지 않는다.
     *     `schedule`은 적지 않으면 그대로 두고, `null`로 적으면 일정을 없앤다(`schedule_given`).
     */
    UpdateSourceRequest: {
      /**
       * Config
       * @description 새 커넥터 설정. 만들 때와 같은 확인을 다시 한다
       */
      config?: {
        [key: string]: components["schemas"]["JsonValue"];
      } | null;
      /**
       * Exclude Patterns
       * @description 새 제외 패턴 목록
       */
      exclude_patterns?: string[] | null;
      /**
       * Group
       * @description 새 그룹의 UUID. 적지 않거나 `null`이면 그대로다. 지금 그룹과 다르면 원천의 문서를 새 그룹으로 옮기는 작업을 넣는다
       */
      group?: string | null;
      /**
       * Schedule
       * @description 일정. 분, 시, 일, 월, 요일 다섯 칸의 cron 표현식(예: `0 2 * * *`). 시각은 서버 설정의 시간대(`RAG_SCHEDULE_TIMEZONE`)로 읽는다 `null`로 적으면 일정을 없앤다. 적지 않으면 그대로다.
       */
      schedule?: string | null;
    };
    /** Format: date-time */
    UtcDatetime: string;
    /** Format: date-time */
    UtcTime: string;
    /**
     * ValidationIssue
     * @description 입력 검증 오류 하나. 입력 값(`input`)과 `ctx`는 싣지 않는다.
     */
    ValidationIssue: {
      /**
       * Loc
       * @description 오류가 난 입력의 위치
       */
      loc: (string | number)[];
      /**
       * Type
       * @description 오류 유형
       */
      type: string;
      /**
       * Msg
       * @description 오류 메시지
       */
      msg: string;
    };
    /**
     * ValidationProblem
     * @description 422 응답. `code`는 `validation_error`이고 `errors`가 더 붙는다.
     */
    ValidationProblem: {
      /**
       * Type
       * @description 문제 유형. 지금은 늘 `about:blank`다.
       * @default about:blank
       */
      type?: string;
      /**
       * Title
       * @description 사람이 읽는 짧은 제목
       */
      title: string;
      /**
       * Status
       * @description HTTP 상태 코드
       */
      status: number;
      /** @description 기계가 읽는 오류 코드 */
      code: components["schemas"]["ErrorCode"];
      /**
       * Request Id
       * Format: uuid
       * @description 요청 ID(UUIDv7). 응답 헤더 `X-Request-Id`와 같다
       */
      request_id: string;
      /**
       * Detail
       * @description 자세한 설명(선택)
       */
      detail?: string | null;
      /**
       * Errors
       * @description 검증 오류 목록
       */
      errors: components["schemas"]["ValidationIssue"][];
    };
    /**
     * WarningKind
     * @description 경고의 종류 셋. 낼 때의 차례도 이 차례다.
     * @enum {string}
     */
    WarningKind: "latest_failed" | "missed" | "none_enabled";
  };
  responses: never;
  parameters: never;
  requestBodies: never;
  headers: never;
  pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
  get_health: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": {
            [key: string]: string;
          };
        };
      };
    };
  };
  list_tokens: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["TokenListResponse"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  create_token: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody: {
      content: {
        "application/json": components["schemas"]["IssueTokenRequest"];
      };
    };
    responses: {
      /** @description Successful Response */
      201: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["IssuedTokenResponse"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  delete_token: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        token_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      204: {
        headers: {
          [name: string]: unknown;
        };
        content?: never;
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  log_in: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody: {
      content: {
        "application/json": components["schemas"]["LoginRequest"];
      };
    };
    responses: {
      /** @description Successful Response */
      204: {
        headers: {
          [name: string]: unknown;
        };
        content?: never;
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  refresh_login: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      204: {
        headers: {
          [name: string]: unknown;
        };
        content?: never;
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  log_out: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      204: {
        headers: {
          [name: string]: unknown;
        };
        content?: never;
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  set_password_by_link: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody: {
      content: {
        "application/json": components["schemas"]["SetPasswordRequest"];
      };
    };
    responses: {
      /** @description Successful Response */
      204: {
        headers: {
          [name: string]: unknown;
        };
        content?: never;
      };
      /** @description 링크가 없거나 이미 쓰였거나 기한이 지났거나 못 쓰게 한 것이다(`link_unusable`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  change_my_password: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody: {
      content: {
        "application/json": components["schemas"]["ChangePasswordRequest"];
      };
    };
    responses: {
      /** @description Successful Response */
      204: {
        headers: {
          [name: string]: unknown;
        };
        content?: never;
      };
      /** @description 계정이 잠겨 있다(`account_locked`) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  get_me: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["MeResponse"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  get_setup: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["SetupResponse"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  list_accounts: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["AccountListResponse"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  create_account: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody: {
      content: {
        "application/json": components["schemas"]["CreateAccountRequest"];
      };
    };
    responses: {
      /** @description Successful Response */
      201: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["PasswordLinkResponse"];
        };
      };
      /** @description 같은 이름의 계정이 이미 있다(`account_already_exists`) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  create_password_link: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        /** @description 계정 이름. 영문 소문자, 숫자, `.`, `_`, `-`로 3~32자이고 영문자나 숫자로 시작 */
        name: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      201: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["PasswordLinkResponse"];
        };
      };
      /** @description 그 이름의 계정이 없다(`account_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 시스템 관리자의 계정이다(`account_protected`)거나 비활성 계정이다(`account_disabled`) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  set_account_active: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        /** @description 계정 이름. 영문 소문자, 숫자, `.`, `_`, `-`로 3~32자이고 영문자나 숫자로 시작 */
        name: string;
      };
      cookie?: never;
    };
    requestBody: {
      content: {
        "application/json": components["schemas"]["SetAccountActiveRequest"];
      };
    };
    responses: {
      /** @description Successful Response */
      204: {
        headers: {
          [name: string]: unknown;
        };
        content?: never;
      };
      /** @description 그 이름의 계정이 없다(`account_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 시스템 관리자의 계정이다(`account_protected`) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  unlock_account: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        /** @description 계정 이름. 영문 소문자, 숫자, `.`, `_`, `-`로 3~32자이고 영문자나 숫자로 시작 */
        name: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      204: {
        headers: {
          [name: string]: unknown;
        };
        content?: never;
      };
      /** @description 그 이름의 계정이 없다(`account_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  get_job: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        job_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["JobDetailResponse"];
        };
      };
      /** @description 그 ID의 작업이 없다(`job_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  list_jobs: {
    parameters: {
      query?: {
        /** @description 이 상태의 작업만 */
        status?: components["schemas"]["JobStatus"] | null;
        /** @description 한 번에 낼 개수(기본 50) */
        limit?: number;
        /** @description 마지막으로 본 항목의 ID. 그 다음부터 낸다 */
        after?: string | null;
      };
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["JobListResponse"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  get_document: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        document_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["DocumentResponse"];
        };
      };
      /** @description 그 ID의 문서가 없다(`document_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  list_documents: {
    parameters: {
      query?: {
        /** @description 이 상태의 문서만 */
        status?: components["schemas"]["DocumentState"] | null;
        /** @description 이 그룹 UUID의 문서만 */
        group?: string | null;
        /** @description 이 원천 이름의 문서만 */
        source?: string | null;
        /** @description 그 키의 문서를 찾는다. `source`가 없으면 모든 원천에서 찾는다 */
        key?: string | null;
        /** @description 화면의 문서 상태가 이 가운데 하나인 문서만. 여러 번 적을 수 있다. `status`와 함께 적으면 둘 다 맞는 문서만 낸다 */
        overall_status?: components["schemas"]["OverallStatus"][] | null;
        /** @description 제목이나 키에 이 글이 든 문서만(대소문자를 가르지 않는다) */
        q?: string | null;
        /** @description 한 번에 낼 개수(기본 50) */
        limit?: number;
        /** @description 마지막으로 본 항목의 ID. 그 다음부터 낸다 */
        after?: string | null;
      };
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["DocumentListResponse"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  list_groups: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["GroupListResponse"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  create_group: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody: {
      content: {
        "application/json": components["schemas"]["CreateGroupRequest"];
      };
    };
    responses: {
      /** @description Successful Response */
      201: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["GroupDetailResponse"];
        };
      };
      /** @description 같은 이름의 그룹이 이미 있다(`group_name_taken`) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 이름이 1자 이상 50자 이하가 아니거나 줄 바꿈이나 UUID 모양의 글자를 담았다. 설명이 500자를 넘었다(`validation_error`) */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  get_group: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        group_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["GroupDetailResponse"];
        };
      };
      /** @description 그 UUID의 그룹이 없다(`group_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  delete_group: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        group_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      204: {
        headers: {
          [name: string]: unknown;
        };
        content?: never;
      };
      /** @description 그 UUID의 그룹이 없다(`group_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 기본 그룹은 지울 수 없다(`group_protected`, 본문은 `ProblemDetails`). 문서(임시 삭제해 보관 중인 것 포함)나 가져오는 원천(지운 뒤 보관 중인 것 포함)이 남았다(`group_not_empty`, 본문은 `GroupNotEmptyProblem`이라 남은 것의 수 넷과 보관 기간이 끝나는 때를 싣는다) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json":
            components["schemas"]["GroupNotEmptyProblem"] | components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  update_group: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        group_id: string;
      };
      cookie?: never;
    };
    requestBody: {
      content: {
        "application/json": components["schemas"]["UpdateGroupRequest"];
      };
    };
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["GroupDetailResponse"];
        };
      };
      /** @description 그 UUID의 그룹이 없다(`group_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 같은 이름의 그룹이 이미 있다(`group_name_taken`) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 이름이 1자 이상 50자 이하가 아니거나 줄 바꿈이나 UUID 모양의 글자를 담았다. 설명이 500자를 넘었다(`validation_error`) */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  get_dashboard: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["DashboardResponse"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  list_backups: {
    parameters: {
      query?: {
        /** @description 한 번에 낼 개수(기본 50) */
        limit?: number;
        /** @description 마지막으로 본 줄의 이름. 그 다음부터 낸다. 다 된 백업의 이름 꼴이어야 한다 */
        after?: string | null;
      };
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["BackupListResponse"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  create_backup: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      202: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["BackupRequestedResponse"];
        };
      };
      /** @description 대기 중이거나 도는 백업이 이미 있다(`backup_in_progress`) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  get_backup_status: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["BackupStatusResponse"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  delete_backup: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        /** @description 지울 백업의 이름. 다 된 백업의 이름 꼴(`<줄기>.backup`)이어야 한다 */
        name: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      204: {
        headers: {
          [name: string]: unknown;
        };
        content?: never;
      };
      /** @description 그 이름의 다 된 백업이나 실패 기록이 없다(`backup_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 만드는 중인 백업이다(`backup_in_progress`) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  list_backup_schedules: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["BackupScheduleListResponse"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  create_backup_schedule: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody: {
      content: {
        "application/json": components["schemas"]["CreateBackupScheduleRequest"];
      };
    };
    responses: {
      /** @description Successful Response */
      201: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["BackupScheduleResponse"];
        };
      };
      /** @description 같은 이름의 백업 예약이 이미 있다(`backup_schedule_name_taken`) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  delete_backup_schedule: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        /** @description 예약의 이름. 영문 소문자와 숫자와 `-`이고 첫 글자는 소문자나 숫자이며 1자에서 32자다 */
        name: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      204: {
        headers: {
          [name: string]: unknown;
        };
        content?: never;
      };
      /** @description 그 이름의 백업 예약이 없다(`backup_schedule_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  update_backup_schedule: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        /** @description 예약의 이름. 영문 소문자와 숫자와 `-`이고 첫 글자는 소문자나 숫자이며 1자에서 32자다 */
        name: string;
      };
      cookie?: never;
    };
    requestBody: {
      content: {
        "application/json": components["schemas"]["UpdateBackupScheduleRequest"];
      };
    };
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["BackupScheduleResponse"];
        };
      };
      /** @description 그 이름의 백업 예약이 없다(`backup_schedule_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  enable_backup_schedule: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        /** @description 예약의 이름. 영문 소문자와 숫자와 `-`이고 첫 글자는 소문자나 숫자이며 1자에서 32자다 */
        name: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["BackupScheduleResponse"];
        };
      };
      /** @description 그 이름의 백업 예약이 없다(`backup_schedule_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  disable_backup_schedule: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        /** @description 예약의 이름. 영문 소문자와 숫자와 `-`이고 첫 글자는 소문자나 숫자이며 1자에서 32자다 */
        name: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["BackupScheduleResponse"];
        };
      };
      /** @description 그 이름의 백업 예약이 없다(`backup_schedule_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  preview_backup_schedule: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody: {
      content: {
        "application/json": components["schemas"]["BackupSchedulePreviewRequest"];
      };
    };
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["BackupSchedulePreviewResponse"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  list_evaluation_sets: {
    parameters: {
      query?: {
        /** @description 한 번에 낼 개수(기본 50) */
        limit?: number;
        /** @description 마지막으로 본 항목의 ID. 그 다음부터 낸다 */
        after?: string | null;
      };
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["EvaluationSetListResponse"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  create_evaluation_set: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody: {
      content: {
        "application/json": components["schemas"]["CreateEvaluationSetRequest"];
      };
    };
    responses: {
      /** @description Successful Response */
      201: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["EvaluationSetResponse"];
        };
      };
      /** @description 같은 이름의 평가 세트가 이미 있다(`evaluation_set_name_taken`) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  get_evaluation_set: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        set_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["EvaluationSetDetailResponse"];
        };
      };
      /** @description 그런 평가 세트가 없다(`evaluation_set_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  delete_evaluation_set: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        set_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      204: {
        headers: {
          [name: string]: unknown;
        };
        content?: never;
      };
      /** @description 그런 평가 세트가 없다(`evaluation_set_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 대기 중이거나 도는 평가가 있다(`evaluation_in_progress`) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["EvaluationInProgressProblem"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  update_evaluation_set: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        set_id: string;
      };
      cookie?: never;
    };
    requestBody: {
      content: {
        "application/json": components["schemas"]["UpdateEvaluationSetRequest"];
      };
    };
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["EvaluationSetResponse"];
        };
      };
      /** @description 그런 평가 세트가 없다(`evaluation_set_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 같은 이름의 평가 세트가 이미 있다(`evaluation_set_name_taken`) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  import_evaluation_set: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody: {
      content: {
        "multipart/form-data": components["schemas"]["Body_import_evaluation_set"];
      };
    };
    responses: {
      /** @description Successful Response */
      201: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["EvaluationSetImportResponse"];
        };
      };
      /** @description 같은 이름의 평가 세트가 이미 있다(`evaluation_set_name_taken`) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 파일이 10MiB를 넘는다(`upload_too_large`) */
      413: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 틀린 줄이 있거나(`csv_invalid`, 본문은 `CsvInvalidProblem`) 글자를 읽지 못했거나(`csv_not_decodable`) 저장하면 질의 수의 상한을 넘거나(`too_many_queries`) 입력이 틀렸다(`validation_error`). 어느 때든 아무것도 저장하지 않는다 */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json":
            | components["schemas"]["CsvInvalidProblem"]
            | components["schemas"]["TooManyQueriesProblem"]
            | components["schemas"]["ValidationProblem"]
            | components["schemas"]["ProblemDetails"];
        };
      };
    };
  };
  import_evaluation_queries: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        set_id: string;
      };
      cookie?: never;
    };
    requestBody: {
      content: {
        "multipart/form-data": components["schemas"]["Body_import_evaluation_queries"];
      };
    };
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["EvaluationSetImportResponse"];
        };
      };
      /** @description 그런 평가 세트가 없다(`evaluation_set_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 파일이 10MiB를 넘는다(`upload_too_large`) */
      413: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 틀린 줄이 있거나(`csv_invalid`, 본문은 `CsvInvalidProblem`) 글자를 읽지 못했거나(`csv_not_decodable`) 저장하면 질의 수의 상한을 넘거나(`too_many_queries`) 입력이 틀렸다(`validation_error`). 어느 때든 아무것도 저장하지 않는다 */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json":
            | components["schemas"]["CsvInvalidProblem"]
            | components["schemas"]["TooManyQueriesProblem"]
            | components["schemas"]["ValidationProblem"]
            | components["schemas"]["ProblemDetails"];
        };
      };
    };
  };
  export_evaluation_set: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        set_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description BOM이 붙은 UTF-8, CRLF의 CSV. 올리는 파일과 같은 여덟 칸이다 */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "text/csv": string;
        };
      };
      /** @description 그런 평가 세트가 없다(`evaluation_set_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  list_evaluation_queries: {
    parameters: {
      query?: {
        /** @description 이 문체의 질의만 */
        style?: components["schemas"]["QueryStyle"] | null;
        /** @description 이 꼬리표가 붙은 질의만 */
        tag?: string | null;
        /** @description 꼬리표가 없는 질의만 */
        untagged?: boolean;
        /** @description 이 방식의 기대 근거가 하나라도 있는 질의만 */
        evidence_kind?: components["schemas"]["EvidenceKind"] | null;
        /** @description 지금 문서와 맞지 않는 기대 근거가 하나라도 있는 질의만 */
        needs_check?: boolean;
        /** @description 한 번에 낼 개수(기본 50) */
        limit?: number;
        /** @description 마지막으로 본 항목의 ID. 그 다음부터 낸다 */
        after?: string | null;
      };
      header?: never;
      path: {
        set_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["EvaluationQueryListResponse"];
        };
      };
      /** @description 그런 평가 세트가 없다(`evaluation_set_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  create_evaluation_query: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        set_id: string;
      };
      cookie?: never;
    };
    requestBody: {
      content: {
        "application/json": components["schemas"]["EvaluationQueryRequest"];
      };
    };
    responses: {
      /** @description Successful Response */
      201: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["EvaluationQueryResponse"];
        };
      };
      /** @description 그런 평가 세트가 없다(`evaluation_set_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 추가하면 질의 수의 상한을 넘거나(`too_many_queries`, 본문은 `TooManyQueriesProblem`이라 상한과 넘은 수를 싣는다) 새로 적은 기대 근거가 지금 문서와 맞지 않거나(문서가 없거나 삭제됐으면 `evidence_document_not_found`, 글귀가 문서에 없으면 `passage_not_in_document`, 쪽이 문서에 없으면 `page_not_in_document`. 본문은 `EvidenceRefusedProblem`이라 어느 기대 근거인지 싣는다) 입력이 올바르지 않다(`validation_error`) */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json":
            | components["schemas"]["TooManyQueriesProblem"]
            | components["schemas"]["EvidenceRefusedProblem"]
            | components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  get_evaluation_query: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        set_id: string;
        query_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["EvaluationQueryResponse"];
        };
      };
      /** @description 그런 평가 세트가 없거나(`evaluation_set_not_found`) 그 세트에 그런 질의가 없다(`evaluation_query_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  update_evaluation_query: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        set_id: string;
        query_id: string;
      };
      cookie?: never;
    };
    requestBody: {
      content: {
        "application/json": components["schemas"]["EvaluationQueryRequest"];
      };
    };
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["EvaluationQueryResponse"];
        };
      };
      /** @description 그런 평가 세트가 없거나(`evaluation_set_not_found`) 그 세트에 그런 질의가 없다(`evaluation_query_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 새로 적은 기대 근거가 지금 문서와 맞지 않거나(문서가 없거나 삭제됐으면 `evidence_document_not_found`, 글귀가 문서에 없으면 `passage_not_in_document`, 쪽이 문서에 없으면 `page_not_in_document`. 본문은 `EvidenceRefusedProblem`이라 어느 기대 근거인지 싣는다) 입력이 올바르지 않다(`validation_error`). 저장돼 있던 그대로인 기대 근거는 문서와 맞지 않아도 거절하지 않는다 */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json":
            | components["schemas"]["EvidenceRefusedProblem"]
            | components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  delete_evaluation_query: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        set_id: string;
        query_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      204: {
        headers: {
          [name: string]: unknown;
        };
        content?: never;
      };
      /** @description 그런 평가 세트가 없거나(`evaluation_set_not_found`) 그 세트에 그런 질의가 없다(`evaluation_query_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  preview_evaluation_query_style: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody: {
      content: {
        "application/json": components["schemas"]["QueryStylePreviewRequest"];
      };
    };
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["QueryStylePreviewResponse"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  get_evaluation_options: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["EvaluationOptionsResponse"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  list_evaluation_runs: {
    parameters: {
      query?: {
        /** @description 이 평가 세트의 실행만 */
        evaluation_set_id?: string | null;
        /** @description 이 지식베이스의 실행만 */
        knowledge_base_id?: string | null;
        /** @description 이 상태의 실행만 */
        status?: components["schemas"]["RunStatus"] | null;
        /** @description 한 번에 낼 개수(기본 50) */
        limit?: number;
        /** @description 마지막으로 본 항목의 ID. 그 다음부터 낸다 */
        after?: string | null;
      };
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["EvaluationRunListResponse"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  start_evaluation: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody: {
      content: {
        "application/json": components["schemas"]["StartEvaluationRequest"];
      };
    };
    responses: {
      /** @description Successful Response */
      202: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["EvaluationRunDetailResponse"];
        };
      };
      /** @description 그런 평가 세트(`evaluation_set_not_found`)나 지식베이스(`knowledge_base_not_found`)가 없다 */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 평가 세트에 질의가 없거나(`evaluation_set_empty`) 지식베이스에 현재 색인 버전이 없다(`knowledge_base_not_indexed`). 판정까지 걸 때는 지식베이스가 LLM으로 내보내기를 허용하지 않거나(`llm_export_not_allowed`) 판정기가 설정되어 있지 않다(`judge_not_configured`) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 리랭크를 재려는데 설치에 리랭커 서버가 없거나(`reranker_not_installed`) 입력이 올바르지 않다(`validation_error`) */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json":
            components["schemas"]["ValidationProblem"] | components["schemas"]["ProblemDetails"];
        };
      };
    };
  };
  get_evaluation_run: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        run_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["EvaluationRunDetailResponse"];
        };
      };
      /** @description 그런 평가 실행이 없다(`evaluation_run_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  delete_evaluation_run: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        run_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      204: {
        headers: {
          [name: string]: unknown;
        };
        content?: never;
      };
      /** @description 그런 평가 실행이 없다(`evaluation_run_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 대기 중이거나 도는 평가다(`evaluation_in_progress`) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["EvaluationInProgressProblem"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  list_evaluation_run_queries: {
    parameters: {
      query?: {
        /** @description 이 결과의 질의만 */
        outcome?: components["schemas"]["RunOutcome"] | null;
        /** @description 이 문체의 질의만 */
        style?: components["schemas"]["QueryStyle"] | null;
        /** @description 이 꼬리표가 붙은 질의만 */
        tag?: string | null;
        /** @description 꼬리표가 없는 질의만 */
        untagged?: boolean;
        /** @description 이 떨어진 곳의 놓친 질의만 */
        miss_cause?: components["schemas"]["MissCause"] | null;
        /** @description 한 번에 낼 개수(기본 50) */
        limit?: number;
        /** @description 마지막으로 본 항목의 ID. 그 다음부터 낸다 */
        after?: string | null;
      };
      header?: never;
      path: {
        run_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["EvaluationRunQueryListResponse"];
        };
      };
      /** @description 그런 평가 실행이 없다(`evaluation_run_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 끝까지 돌지 않은 평가다(`evaluation_not_completed`) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  get_evaluation_run_query: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        run_id: string;
        run_query_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["EvaluationRunQueryDetailResponse"];
        };
      };
      /** @description 그런 평가 실행이 없거나(`evaluation_run_not_found`) 그 실행에 그런 질의가 없다(`evaluation_query_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 끝까지 돌지 않은 평가다(`evaluation_not_completed`) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  list_evaluation_candidates: {
    parameters: {
      query?: {
        /** @description 이 문체의 질의에서 나온 것만 */
        style?: components["schemas"]["QueryStyle"] | null;
        /** @description 이 꼬리표가 붙은 질의에서 나온 것만 */
        tag?: string | null;
        /** @description 꼬리표가 없는 질의에서 나온 것만 */
        untagged?: boolean;
        /** @description 한 번에 낼 개수(기본 50) */
        limit?: number;
        /** @description 마지막으로 본 항목의 ID. 그 다음부터 낸다 */
        after?: string | null;
      };
      header?: never;
      path: {
        run_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["EvaluationCandidateListResponse"];
        };
      };
      /** @description 그런 평가 실행이 없다(`evaluation_run_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 끝까지 돌지 않은 평가다(`evaluation_not_completed`) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  add_evaluation_candidate_evidence: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        run_id: string;
        hit_id: string;
      };
      cookie?: never;
    };
    requestBody: {
      content: {
        "application/json":
          | components["schemas"]["PassageCandidateEvidenceRequest"]
          | components["schemas"]["DocumentCandidateEvidenceRequest"];
      };
    };
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["EvaluationCandidateResponse"];
        };
      };
      /** @description 그런 평가 실행이 없거나(`evaluation_run_not_found`) 그 실행에 그런 빠진 정답 후보가 없다(`evaluation_candidate_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 끝까지 돌지 않은 평가이거나(`evaluation_not_completed`) 추가할 질의를 평가 세트에서 찾지 못했거나 그 글이 바뀌었다(`evaluation_query_changed`) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 문서가 없거나 삭제됐거나(`evidence_document_not_found`) 글귀가 지금의 문서에 없거나(`passage_not_in_document`) 질의의 기대 근거가 상한을 넘거나(`too_many_evidence`) 글귀가 비었거나 조각의 글에 없다(`validation_error`) */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json":
            | components["schemas"]["EvidenceRefusedProblem"]
            | components["schemas"]["ValidationProblem"]
            | components["schemas"]["ProblemDetails"];
        };
      };
    };
  };
  cancel_evaluation: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        run_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["EvaluationRunDetailResponse"];
        };
      };
      /** @description 그런 평가 실행이 없다(`evaluation_run_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 끝났거나 이미 취소한 평가다(`evaluation_not_running`) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  start_evaluation_judgment: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        run_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      202: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["EvaluationRunDetailResponse"];
        };
      };
      /** @description 그런 평가 실행이 없다(`evaluation_run_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 끝까지 돌지 않은 평가이거나(`evaluation_not_completed`), 지식베이스가 LLM으로 내보내기를 허용하지 않거나(`llm_export_not_allowed`), 판정기가 설정되어 있지 않거나(`judge_not_configured`), 대기 중이거나 도는 판정이 있다(`judgment_in_progress`) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  cancel_evaluation_judgment: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        run_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["EvaluationRunDetailResponse"];
        };
      };
      /** @description 그런 평가 실행이 없다(`evaluation_run_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 대기 중이거나 도는 판정이 아니다(`judgment_not_running`) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  set_evaluation_baseline: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        run_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["EvaluationRunDetailResponse"];
        };
      };
      /** @description 그런 평가 실행이 없다(`evaluation_run_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 끝까지 돌지 않은 평가다(`evaluation_not_completed`) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  list_evaluation_pairs: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["EvaluationPairListResponse"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  get_evaluation_pair: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        set_id: string;
        knowledge_base_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["EvaluationPairResponse"];
        };
      };
      /** @description 그런 평가 세트(`evaluation_set_not_found`)나 지식베이스(`knowledge_base_not_found`)가 없다 */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  compare_evaluations: {
    parameters: {
      query: {
        /** @description 왼쪽 실행(흔히 앞의 것) */
        left_run_id: string;
        /** @description 오른쪽 실행 */
        right_run_id: string;
        /** @description 견줄 단계. 적지 않으면 두 실행이 모두 잰 단계 가운데 참고 단계(`min_score`)를 뺀 가장 뒤의 것 */
        stage?: ("vector" | "keyword" | "fused" | "rerank" | "min_score") | null;
      };
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["EvaluationComparisonResponse"];
        };
      };
      /** @description 그런 평가 실행이 없다(`evaluation_run_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 끝까지 돌지 않은 평가다(`evaluation_not_completed`) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 두 실행이 모두 잰 단계가 아니거나 입력이 올바르지 않다(`validation_error`) */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  create_evaluation_schedule: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody: {
      content: {
        "application/json": components["schemas"]["CreateEvaluationScheduleRequest"];
      };
    };
    responses: {
      /** @description Successful Response */
      201: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["EvaluationScheduleResponse"];
        };
      };
      /** @description 그런 평가 세트(`evaluation_set_not_found`)나 지식베이스(`knowledge_base_not_found`)가 없다 */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 그 평가 세트와 지식베이스에 일정이 이미 있다(`evaluation_schedule_exists`). 판정을 켤 때는 지식베이스가 LLM으로 내보내기를 허용하지 않거나(`llm_export_not_allowed`) 판정기가 설정되어 있지 않다(`judge_not_configured`) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  delete_evaluation_schedule: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        schedule_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      204: {
        headers: {
          [name: string]: unknown;
        };
        content?: never;
      };
      /** @description 그런 평가 일정이 없다(`evaluation_schedule_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  update_evaluation_schedule: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        schedule_id: string;
      };
      cookie?: never;
    };
    requestBody: {
      content: {
        "application/json": components["schemas"]["UpdateEvaluationScheduleRequest"];
      };
    };
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["EvaluationScheduleResponse"];
        };
      };
      /** @description 그런 평가 일정이 없다(`evaluation_schedule_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 판정을 새로 켜는데 지식베이스가 LLM으로 내보내기를 허용하지 않거나(`llm_export_not_allowed`) 판정기가 설정되어 있지 않다(`judge_not_configured`) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  preview_evaluation_schedule: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody: {
      content: {
        "application/json": components["schemas"]["EvaluationSchedulePreviewRequest"];
      };
    };
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["EvaluationSchedulePreviewResponse"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  list_evaluation_attention: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["EvaluationAttentionListResponse"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  get_release_info: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["ReleaseInfoResponse"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  list_diagnostic_bundles: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["DiagnosticBundleListResponse"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
      /** @description 묶음 폴더가 없거나 쓸 수 없다(`diagnostic_folder_unavailable`) */
      503: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
    };
  };
  create_diagnostic_bundle: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      201: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["DiagnosticBundleCreatedResponse"];
        };
      };
      /** @description 앞선 생성이 이 서버 프로세스 안에서 아직 돈다(`diagnostic_bundle_in_progress`) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
      /** @description 묶음 폴더가 없거나 쓸 수 없다(`diagnostic_folder_unavailable`)거나 폴더를 확인한 뒤 묶음을 쓰지 못했다(`diagnostic_bundle_write_failed`) */
      503: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
    };
  };
  download_diagnostic_bundle: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        /** @description 진단 묶음 파일의 이름. `rag-engine-diag-<YYYYMMDDTHHMMSSZ>-<screen|command>.json` 꼴이어야 한다 */
        name: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description 묶음 파일의 바이트 그대로다. `attachment`이고 `nosniff`이며 캐시하지 않는다 */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": Blob;
        };
      };
      /** @description 그 이름의 묶음이 없다(`diagnostic_bundle_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
      /** @description 묶음 폴더가 없거나 쓸 수 없다(`diagnostic_folder_unavailable`) */
      503: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
    };
  };
  delete_diagnostic_bundle: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        /** @description 진단 묶음 파일의 이름. `rag-engine-diag-<YYYYMMDDTHHMMSSZ>-<screen|command>.json` 꼴이어야 한다 */
        name: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      204: {
        headers: {
          [name: string]: unknown;
        };
        content?: never;
      };
      /** @description 그 이름의 묶음이 없다(`diagnostic_bundle_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
      /** @description 묶음 폴더가 없거나 쓸 수 없다(`diagnostic_folder_unavailable`) */
      503: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
    };
  };
  search_documents: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody: {
      content: {
        "application/json": components["schemas"]["SearchTestRequest"];
      };
    };
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["SearchTestResponse"];
        };
      };
      /** @description 그 UUID의 지식베이스가 없다(`knowledge_base_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
      /** @description 지금은 검색을 마치지 못했다(`search_unavailable`). 임베딩 서버, 리랭커, 데이터베이스, Qdrant를 쓸 수 없거나 검색 시간 한도를 넘긴 때 따위다. 까닭을 가를 수 있으면 `cause`를 싣는다 */
      503: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["SearchUnavailableProblem"];
        };
      };
    };
  };
  get_document_original: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        document_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description 원본 파일 그대로다. 형식과 상관없이 `attachment`이고 `nosniff`이며 캐시하지 않는다. PDF만 `application/pdf`이고 그 밖은 `application/octet-stream`이다 */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/pdf": Blob;
          "application/octet-stream": Blob;
        };
      };
      /** @description 그 ID의 문서가 없다(`document_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 지운 원천의 문서다(`source_deleted`). 가져온 문서의 파일이 마지막 동기화 뒤에 바뀌었거나 사라졌거나 링크나 보통 파일이 아닌 것으로 바뀌었다(`original_changed`). 임시 삭제한 가져온 문서다(`original_unavailable`) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
      /** @description 가져오는 원천을 읽지 못하거나 20초 안에 돌아오지 않았다. 한도를 넘기고 돌아오지 않은 읽기가 남은 원천은 기다리지 않고 바로 같은 응답이다(`source_unreadable`) */
      503: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
    };
  };
  restore_document: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        document_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["DocumentRestoredResponse"];
        };
      };
      /** @description 그 ID의 문서가 없다(`document_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 지워지지 않은 문서다(`document_not_deleted`)거나 가져오는 원천의 문서다(`wrong_source_kind`)거나 지운 원천의 문서다(`source_deleted`) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  reingest_document: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        document_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      202: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["DocumentReingestedResponse"];
        };
      };
      /** @description 그 ID의 문서가 없다(`document_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 화면의 문서 상태가 실패나 건너뜀이 아닌 문서다(`document_not_retryable`)거나 지운 원천의 문서다(`source_deleted`) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  reingest_failed_documents: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      202: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["FailedDocumentsReingestedResponse"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  list_document_chunks: {
    parameters: {
      query?: {
        /** @description 이 지식베이스(UUID)의 조각을 읽는다. 비우면 그 문서의 그룹이 든 지식베이스 가운데 이름순으로 첫째다 */
        knowledge_base?: string | null;
        /** @description 한 번에 낼 개수(기본 50) */
        limit?: number;
        /** @description 마지막으로 본 조각의 차례 번호. 그 다음부터 낸다 */
        after?: number | null;
      };
      header?: never;
      path: {
        document_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["ChunkListResponse"];
        };
      };
      /** @description 그 ID의 문서가 없다(`document_not_found`)거나 `knowledge_base`가 없는 지식베이스의 UUID이거나 그 문서의 그룹이 들지 않은 지식베이스다(`knowledge_base_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  get_document_content: {
    parameters: {
      query?: {
        /** @description 이 순번의 블록부터 낸다(0부터. 기본 0) */
        start?: number;
        /** @description 한 번에 낼 블록 수(기본 200) */
        limit?: number;
      };
      header?: never;
      path: {
        document_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["ContentResponse"];
        };
      };
      /** @description 그 ID의 문서가 없다(`document_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  list_source_folders: {
    parameters: {
      query?: {
        /** @description 목록을 낼 폴더. 부모 폴더 기준의 상대 경로이고 비우면 부모 폴더 자신이다 */
        path?: string;
        /** @description 이 이름의 원천은 쓰는 것으로 세지 않는다. 그 원천의 폴더를 고칠 때 적는다 */
        for_source?: string | null;
      };
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["SourceFolderListResponse"];
        };
      };
      /** @description 가는 길의 토막이 없거나 폴더가 아니거나 링크다(`folder_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
      /** @description 부모 폴더를 읽지 못하거나 10초 안에 돌아오지 않았다. 한도를 넘기고 돌아오지 않은 호출이 남은 폴더는 기다리지 않고 바로 같은 응답이다(`source_unreadable`) */
      503: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
    };
  };
  list_sources: {
    parameters: {
      query?: {
        include_deleted?: boolean;
      };
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["SourceListResponse"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  create_source: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody: {
      content: {
        "application/json":
          | components["schemas"]["CreatePushSourceRequest"]
          | components["schemas"]["CreatePullSourceRequest"];
      };
    };
    responses: {
      /** @description Successful Response */
      201: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["SourceResponse"];
        };
      };
      /** @description 그 UUID의 그룹이 없다(`group_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 같은 이름의 원천이 이미 있다(`source_already_exists`)거나 다른 원천의 폴더와 겹친다(`source_folder_overlap`) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  get_source: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        name: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["SourceResponse"];
        };
      };
      /** @description 그 이름의 원천이 없다(`source_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  delete_source: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        name: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      202: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["SourceDeletionResponse"];
        };
      };
      /** @description 그 이름의 원천이 없다(`source_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description `default`와 `upload`는 지울 수 없다(`source_protected`). 이미 지운 원천이다(`source_deleted`). 원천을 지우거나 복구하거나 옮기는 작업이 아직 끝나지 않았다(`source_change_in_progress`) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  update_source: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        name: string;
      };
      cookie?: never;
    };
    requestBody: {
      content: {
        "application/json": components["schemas"]["UpdateSourceRequest"];
      };
    };
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["SourceResponse"];
        };
      };
      /** @description 그 이름의 원천이 없다(`source_not_found`)거나 그 UUID의 그룹이 없다(`group_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 밀어 넣는 원천이다(`wrong_source_kind`)거나 지운 원천이다(`source_deleted`)거나 다른 원천의 폴더와 겹친다(`source_folder_overlap`). 그룹을 바꿀 때 원천의 문서를 옮기는 작업이나 원천을 지우거나 복구하는 작업이 아직 끝나지 않았다(`source_change_in_progress`) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  restore_source: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        name: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      202: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["SourceRestorationResponse"];
        };
      };
      /** @description 그 이름의 원천이 없다(`source_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 지운 원천이 아니다(`source_not_deleted`)거나 보관 기간이 지났다(`source_retention_expired`)거나 원천을 지우거나 복구하거나 옮기는 작업이 아직 끝나지 않았다(`source_change_in_progress`)거나 폴더가 다른 원천과 겹친다(`source_folder_overlap`) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  check_source: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        name: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["ConnectionCheckResponse"];
        };
      };
      /** @description 그 이름의 원천이 없다(`source_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 밀어 넣는 원천이다(`wrong_source_kind`)거나 지운 원천이다(`source_deleted`). 설정을 고칠 때는 다른 원천의 폴더와 겹치는 것(`source_folder_overlap`)도 409다 */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  sync_source: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        name: string;
      };
      cookie?: never;
    };
    requestBody?: {
      content: {
        "application/json": components["schemas"]["SyncRequest"] | null;
      };
    };
    responses: {
      /** @description Successful Response */
      202: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["SyncRequestedResponse"];
        };
      };
      /** @description 그 이름의 원천이 없다(`source_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 밀어 넣는 원천이다(`wrong_source_kind`)거나 지운 원천이다(`source_deleted`)거나 그 원천의 동기화가 대기 중이거나 실행 중이다(`sync_in_progress`) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  list_sync_records: {
    parameters: {
      query?: {
        /** @description 한 번에 낼 개수(기본 50) */
        limit?: number;
        /** @description 마지막으로 본 항목의 ID. 그 다음부터 낸다 */
        after?: string | null;
      };
      header?: never;
      path: {
        name: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["SyncRecordListResponse"];
        };
      };
      /** @description 그 이름의 원천이 없다(`source_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  get_sync_record: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        name: string;
        record_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["SyncRecordResponse"];
        };
      };
      /** @description 그 이름의 원천이 없거나(`source_not_found`) 그 원천에 그 식별자의 동기화 기록이 없다(`sync_record_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  cancel_sync: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        name: string;
        record_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["SyncRecordResponse"];
        };
      };
      /** @description 그 이름의 원천이 없거나(`source_not_found`) 그 원천에 그 식별자의 동기화 기록이 없다(`sync_record_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 밀어 넣는 원천이다(`wrong_source_kind`)거나 지운 원천이다(`source_deleted`)거나 그 동기화가 이미 끝났거나 시작하지 못했다(`sync_not_running`) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  pause_source: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        name: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["SourceResponse"];
        };
      };
      /** @description 그 이름의 원천이 없다(`source_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 밀어 넣는 원천이다(`wrong_source_kind`)거나 지운 원천이다(`source_deleted`). 설정을 고칠 때는 다른 원천의 폴더와 겹치는 것(`source_folder_overlap`)도 409다 */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  resume_source: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        name: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["SourceResponse"];
        };
      };
      /** @description 그 이름의 원천이 없다(`source_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 밀어 넣는 원천이다(`wrong_source_kind`)거나 지운 원천이다(`source_deleted`). 설정을 고칠 때는 다른 원천의 폴더와 겹치는 것(`source_folder_overlap`)도 409다 */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  list_knowledge_bases: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["KnowledgeBaseListResponse"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  create_knowledge_base: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody: {
      content: {
        "application/json": components["schemas"]["CreateKnowledgeBaseRequest"];
      };
    };
    responses: {
      /** @description Successful Response */
      201: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["KnowledgeBaseDetailResponse"];
        };
      };
      /** @description 적은 그룹 가운데 없는 것이 있다(`group_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 같은 이름의 지식베이스가 이미 있다(`knowledge_base_name_taken`) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 이름이나 설명이 규칙에 어긋나거나 청킹과 최소 점수가 범위를 벗어났다(`validation_error`). 최소 점수 기본값이 있는데 리랭커를 껐다(`min_score_requires_reranker`). 리랭커 서버가 없는 설치에서 리랭커를 켜거나 최소 점수 기본값을 적었다(`reranker_not_installed`) */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json":
            components["schemas"]["ValidationProblem"] | components["schemas"]["ProblemDetails"];
        };
      };
    };
  };
  get_knowledge_base: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        knowledge_base_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["KnowledgeBaseDetailResponse"];
        };
      };
      /** @description 그 UUID의 지식베이스가 없다(`knowledge_base_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  delete_knowledge_base: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        knowledge_base_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      204: {
        headers: {
          [name: string]: unknown;
        };
        content?: never;
      };
      /** @description 그 UUID의 지식베이스가 없다(`knowledge_base_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 기본 지식베이스이거나(`knowledge_base_protected`) 대기 중이거나 도는 평가가 있다(`evaluation_in_progress`, 본문은 `EvaluationInProgressProblem`이라 실행의 UUID를 싣는다) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json":
            | components["schemas"]["ProblemDetails"]
            | components["schemas"]["EvaluationInProgressProblem"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  update_knowledge_base: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        knowledge_base_id: string;
      };
      cookie?: never;
    };
    requestBody: {
      content: {
        "application/json": components["schemas"]["UpdateKnowledgeBaseRequest"];
      };
    };
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["KnowledgeBaseDetailResponse"];
        };
      };
      /** @description 그 UUID의 지식베이스가 없다(`knowledge_base_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 같은 이름의 지식베이스가 이미 있다(`knowledge_base_name_taken`) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 이름이나 설명이 규칙에 어긋나거나 청킹과 최소 점수가 범위를 벗어났다(`validation_error`). 최소 점수 기본값이 있는데 리랭커를 껐다(`min_score_requires_reranker`). 리랭커 서버가 없는 설치에서 리랭커를 켜거나 최소 점수 기본값을 적었다(`reranker_not_installed`) */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json":
            components["schemas"]["ValidationProblem"] | components["schemas"]["ProblemDetails"];
        };
      };
    };
  };
  add_knowledge_base_group: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        knowledge_base_id: string;
        group_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      204: {
        headers: {
          [name: string]: unknown;
        };
        content?: never;
      };
      /** @description 그 UUID의 지식베이스가 없다(`knowledge_base_not_found`)거나 그 UUID의 그룹이 없다(`group_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  remove_knowledge_base_group: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        knowledge_base_id: string;
        group_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      204: {
        headers: {
          [name: string]: unknown;
        };
        content?: never;
      };
      /** @description 그 UUID의 지식베이스가 없다(`knowledge_base_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  reindex_knowledge_base: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        knowledge_base_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      202: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["ReindexResponse"];
        };
      };
      /** @description 그 UUID의 지식베이스가 없다(`knowledge_base_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 만드는 중인 색인 버전이 이미 있다(`reindex_in_progress`) */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  ingest_document: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody: {
      content: {
        "multipart/form-data": components["schemas"]["Body_ingest_document"];
      };
    };
    responses: {
      /** @description 같은 본문이라 바뀐 것이 없다(`unchanged`). 받은 문서는 202다 */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["IngestResponse"];
        };
      };
      /** @description Successful Response */
      202: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/json": components["schemas"]["IngestResponse"];
        };
      };
      /** @description 그룹이나 원천이 없다(`group_not_found`, `source_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 가져오는 원천의 이름이다(`wrong_source_kind`). 밀어 넣는 원천에만 넣는다 */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 업로드가 크기 상한을 넘었다 */
      413: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description PDF, DOCX, HWPX가 아니다 */
      415: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
  delete_ingested_document: {
    parameters: {
      query: {
        /** @description 지울 문서의 키. URL 인코딩한 쿼리 매개변수다 */
        key: string;
        /** @description 문서가 든 밀어 넣는 원천의 이름. 없으면 `default`다 */
        source?: components["schemas"]["SourceName"] | null;
      };
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      204: {
        headers: {
          [name: string]: unknown;
        };
        content?: never;
      };
      /** @description 그 키의 문서나 그 이름의 원천이 없다(`document_not_found`, `source_not_found`) */
      404: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description 가져오는 원천의 이름이다(`wrong_source_kind`). 밀어 넣는 원천에서만 지운다 */
      409: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ProblemDetails"];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          "application/problem+json": components["schemas"]["ValidationProblem"];
        };
      };
    };
  };
}
