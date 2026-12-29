이 릴리스부터 관리 API로 검색 품질 평가를 시작하고 평가 실행을 조회할 수 있습니다(`POST /api/v1/admin/evaluation-runs`, `GET /api/v1/admin/evaluation-runs`, `GET /api/v1/admin/evaluation-runs/{run_id}`). 평가는 작업자가 돌리고, 작업자 프로세스 하나가 동시에 돌리는 평가는 하나입니다.

올릴 때 바뀌는 것은 넷입니다.

- 대기 중이거나 도는 평가가 있는 지식베이스와 평가 세트는 삭제를 409 `evaluation_in_progress`로 거절합니다. 응답 본문의 `run_ids`가 삭제를 막는 평가 실행의 UUID입니다. 지식베이스나 평가 세트를 삭제하는 스크립트가 있으면 평가가 끝난 뒤에 삭제하게 고칩니다. 삭제하면 끝난 평가 실행도 함께 삭제됩니다.
- 지식베이스 하나의 응답과 평가 세트 하나의 응답에 삭제 확인에 쓰는 칸 셋(`evaluation_runs_to_delete`, `evaluation_schedules_to_delete`, `evaluation_blockers`)이 더해지고, 평가 설정 응답(`GET /api/v1/admin/evaluation-options`)에 `running_evaluations`와 `waiting_evaluations`가 더해집니다. 칸과 경로를 더한 것이라 계약 버전은 그대로입니다.
- 오류 코드 일곱(`evaluation_run_not_found`, `evaluation_set_empty`, `knowledge_base_not_indexed`, `evaluation_in_progress`, `index_version_changed`, `reranker_unavailable`, `reranker_rejected`)이 더해집니다.
- 이 릴리스에는 평가를 취소하는 기능이 없습니다. 평가가 도는 동안 작업자를 멈추면(업그레이드하며 `docker compose up -d`를 치는 것도 포함합니다) 작업자는 평가가 끝나기를 기다리다가 Docker의 유예 시간(기본 10초)이 지나면 강제로 종료됩니다. 새 작업자는 작업의 기한(`RAG_JOB_LEASE_SECONDS`, 기본 600초)이 지난 뒤에 그 평가를 넘겨받아 이미 잰 질의를 건너뛰고 이어서 돌립니다. 백업을 복원하면 백업을 만들 때 대기 중이거나 돌던 평가도 이어서 돕니다. 다만 넘겨받을 때마다 시도 횟수가 늘고, 그 횟수가 `RAG_JOB_MAX_ATTEMPTS`(기본 6)를 넘으면 그 평가는 `worker_lost`로 실패합니다.

마이그레이션은 더하지 않았고 색인을 다시 만들 필요도 없습니다.
