이 릴리스부터 관리 API로 검색 품질 평가를 시작, 조회, 취소하고 평가 실행을 삭제할 수 있습니다(`POST /api/v1/admin/evaluation-runs`, `GET /api/v1/admin/evaluation-runs`, `GET /api/v1/admin/evaluation-runs/{run_id}`, `POST /api/v1/admin/evaluation-runs/{run_id}/cancel`, `DELETE /api/v1/admin/evaluation-runs/{run_id}`). 평가는 작업자가 돌리고, 작업자 프로세스 하나가 동시에 돌리는 평가는 하나입니다.

올릴 때 바뀌는 것은 넷입니다.

- 대기 중이거나 도는 평가가 있는 지식베이스와 평가 세트는 삭제를 409 `evaluation_in_progress`로 거절합니다. 응답 본문의 `run_ids`가 삭제를 막는 평가 실행의 UUID입니다. 지식베이스나 평가 세트를 삭제하는 스크립트가 있으면 평가가 끝난 뒤에 삭제하거나 평가를 취소한 뒤에 삭제하게 고칩니다. 삭제하면 끝난 평가 실행도 함께 삭제됩니다.
- 지식베이스 하나의 응답과 평가 세트 하나의 응답에 삭제 확인에 쓰는 칸 셋(`evaluation_runs_to_delete`, `evaluation_schedules_to_delete`, `evaluation_blockers`)이 더해지고, 평가 설정 응답(`GET /api/v1/admin/evaluation-options`)에 `running_evaluations`와 `waiting_evaluations`가 더해집니다. 칸과 경로를 더한 것이라 계약 버전은 그대로입니다.
- 오류 코드 열(`evaluation_run_not_found`, `evaluation_set_empty`, `knowledge_base_not_indexed`, `evaluation_in_progress`, `evaluation_not_running`, `index_version_changed`, `reranker_unavailable`, `reranker_rejected`, `evaluation_cancelled`, `evaluation_settings_changed`)이 더해집니다.
- 작업자를 멈추면(업그레이드하며 `docker compose up -d`를 치는 것도 포함합니다) 작업자는 도는 평가를 바로 멈추고 그 작업을 대기 중으로 되돌립니다. 평가는 "평가 중"으로 남고, 새 작업자가 이미 잰 질의를 건너뛰고 이어서 돌립니다. 이렇게 되돌린 시도는 시도 횟수에 세지 않습니다. 작업자가 강제로 종료되면 새 작업자는 작업의 기한(`RAG_JOB_LEASE_SECONDS`, 기본 600초)이 지난 뒤에 넘겨받고, 이 넘겨받기는 시도 횟수에 세어 `RAG_JOB_MAX_ATTEMPTS`(기본 6)를 넘으면 `worker_lost`로 실패합니다. 어느 쪽이든 이어 돌 때의 리랭커 모델이나 검색 후보 수가 처음 돌 때 적은 값과 다르면 `evaluation_settings_changed`로 실패하므로, 평가가 끝나기 전에는 지식베이스의 리랭커 설정과 `RAG_DEFAULT_RERANKER_MODEL`, `RAG_SEARCH_CANDIDATES`를 바꾸지 마세요. 백업을 복원하면 백업을 만들 때 대기 중이거나 돌던 평가는 이어서 돌지 않고 `restore_cancelled`로 실패합니다.

마이그레이션은 더하지 않았고 색인을 다시 만들 필요도 없습니다.

평가 실행 하나의 응답(`GET /api/v1/admin/evaluation-runs/{run_id}`)의 `has_document_only_evidence`는 평가할 수 없는 질의의 문서만 적은 근거를 이제 세지 않습니다. 그런 질의는 지표에 들지 않기 때문입니다. `0.1.0-rc.7`까지는 세었으므로 같은 실행의 값이 `true`에서 `false`로 바뀔 수 있습니다. 계약 버전은 그대로이고 손댈 것은 없습니다.
