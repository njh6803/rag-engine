이 릴리스부터 관리 API로 끝난 검색 평가의 검색 결과를 LLM에 보내 질의와 관련 있는지 판정할 수 있습니다(`POST /api/v1/admin/evaluation-runs/{run_id}/judgment`, `POST /api/v1/admin/evaluation-runs/{run_id}/judgment/cancel`). 평가를 시작하는 요청과 평가 일정에도 "판정을 걸지"(`judge`)를 적을 수 있습니다. 판정은 작업자에 판정기의 설정 셋(`RAG_JUDGE_URL`, `RAG_JUDGE_MODEL`, `RAG_JUDGE_API_KEY`)이 있고 지식베이스의 "LLM으로 내보내기 허용"이 켜져 있을 때만 돌고, 그 밖에는 이 기능이 질의와 조각의 글을 설치 밖으로 보내지 않습니다. 판정은 평가의 지표를 바꾸지 않습니다.

올릴 때 바뀌는 것은 둘입니다.

- 대기 중이거나 도는 판정이 있는 지식베이스, 평가 세트, 평가 실행의 삭제를 409 `evaluation_in_progress`로 거절합니다. 삭제를 막는 실행 목록(`evaluation_blockers`)의 `kind`에 `judgment`가 더해집니다. 평가를 삭제하는 스크립트가 있으면 판정이 끝난 뒤에 삭제하거나 판정을 취소한 뒤에 삭제하게 고칩니다.
- 평가를 시작하는 요청, 일정, 실행의 응답에 칸(`judge`, `judgment`)과 오류 코드(`llm_export_not_allowed`, `judge_not_configured`, `judgment_in_progress`, `judgment_not_running`, `judge_unavailable`, `judge_rejected`)가 더해집니다. 평가 설정 응답의 `running_evaluations`와 `waiting_evaluations`는 이제 판정도 함께 셉니다. 칸과 경로를 더하고 두 칸의 뜻을 넓힌 것이며, 정식 릴리스에 실린 적이 없어 계약 버전은 그대로입니다.

판정 기능은 설정하지 않으면 아무것도 하지 않아 `.env`를 고치지 않아도 됩니다. 서버와 작업자를 따로 띄우는 설치에서 판정을 쓰려면 두 곳에 판정기의 설정 셋을 같은 값으로 주세요. 판정을 도는 것은 작업자의 설정입니다. API로 판정을 걸거나 `judge`를 켤 수 있는지는 서버의 설정으로 정해집니다. 끝난 평가에 API로 건 판정은 작업자의 모델 이름이 서버와 다르면 요청 없이 `evaluation_settings_changed`로, 작업자에 설정이 없으면 `judge_not_configured`로 실패합니다. 평가를 시작하는 요청이나 일정의 `judge`로 걸어 둔 판정은 평가가 끝날 때 작업자의 모델로 줄을 서고, 작업자에 설정이 없으면 건너뜁니다. 마이그레이션은 더하지 않았고 색인을 다시 만들 필요도 없습니다.
