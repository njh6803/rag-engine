# 03: 평가를 저장할 표를 만들고 관리 API로 평가 세트를 만들고 지운다

**What to build:** 관리 API로 평가 세트(검색이 잘 찾는지 재려고 모아 둔 질의와 정답의 묶음)를 만들고, 목록과 하나를 읽고, 이름과 설명을 고치고, 삭제한다(스토리 2의 앞부분, 스토리 15). 이 기능이 쓸 표 전부를 이 티켓의 마이그레이션 하나가 만든다. 뒤의 티켓은 마이그레이션을 더하지 않는다. 이 티켓만 병합된 동안 세트는 비어 있고(질의는 04가 넣는다) 화면은 없다.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] 마이그레이션 하나가 표 아홉(`eval_sets`, `eval_queries`, `eval_evidence`, `eval_runs`, `eval_run_queries`, `eval_run_hits`, `eval_schedules`, `eval_rerank_scores`, `eval_judgments`)을 명세 "데이터 모델과 마이그레이션"의 칸대로 만든다. 번호는 병합 차례에 맞춘다(읽은 커밋 `45e6f8d4`의 끝은 0011이다).
- [ ] 뒤의 티켓이 쓰는 칸을 빠뜨리지 않는다. 실행 행의 잰 색인 버전의 번호와 바뀐 뒤의 번호, 통째로 적는 청킹 설정, 기준 실행의 표시와 기준으로 정한 때, 지금의 판정 작업의 ID와 판정의 상태, 지표의 요약이다. 일정 행의 마지막으로 켠 때, 알리는 폭, 판정을 걸지다. 질의 행의 지문, 기대 근거 행의 지난 확인 결과와 그때의 파싱한 때다. 리랭크 점수와 판정의 기록의 마지막으로 쓰인 때다(명세 "데이터 모델과 마이그레이션", "기대 근거의 확인", "떨어짐과 실패의 표시", "티켓을 나눌 때 함께 둘 것").
- [ ] 같은 짝(평가 세트와 지식베이스의 조합)에 기준 실행이 둘 서지 못하게 조건부 고유 색인(조건에 맞는 행끼리만 값이 겹치지 못하게 데이터베이스가 막는 색인)을 둔다. 같은 짝에 일정이 둘 서지 못하는 것도 제약으로 막는다.
- [ ] 작업 종류 둘(`run_evaluation`, `judge_evaluation`)을 더한다. 작업 표에서 종류가 적힌 제약은 둘이고(`kind`, `references_match_kind`. 코드를 읽었다. 커밋 `45e6f8d4`의 `src/rag_engine/adapters/postgres/tables.py` 270~287행 부근), 새 종류를 고유 색인 `uq_jobs_source_id_kind_active`에서 빼고, 같은 실행의 같은 종류가 대기 중에 하나만 있게 조건부 고유 색인을 더한다. 색인의 조건이 글자로 적힌 작업을 넣는 코드와, 색인 아닌 작업의 종류 목록도 함께 고친다. 지금 있는 작업의 시험이 그대로 초록이다.
- [ ] 지식베이스 표에 `llm_export_allowed`(기본 거짓)를 더한다. 관리 API의 요청과 응답에는 아직 싣지 않는다. 22가 연다.
- [ ] 마이그레이션을 시험한다. 올린 뒤 표와 제약과 색인이 서는지, 이미 있는 지식베이스의 허용이 모두 거짓인지, 새 종류를 받고 모르는 종류를 막는지, 내렸다가 다시 올려지는지다. 업그레이드 시험의 기대값을 고친다(명세 "규칙과 저장").
- [ ] 설정 `RAG_EVALUATION_MAX_QUERIES`(기본 1,000)와 `RAG_EVALUATION_RETENTION_DAYS`(기본 90)를 더한다. 둘 다 1 이상의 정수다. 진단 묶음의 설정 분류에 "그대로 싣는다"로 더하고(선례 `tests/adapters/test_diag_settings.py`), 환경 설정 예시에 두 줄을 더한다(명세 "설정", "고칠 문서").
- [ ] 관리 API 다섯(`list_evaluation_sets`, `create_evaluation_set`, `get_evaluation_set`, `update_evaluation_set`, `delete_evaluation_set`)을 명세 "관리 API"의 표대로 연다. 이름은 1자에서 100자이고 세트끼리 겹치지 않으며(`evaluation_set_name_taken`), 설명은 500자까지다. 이름과 설명만 고치면 "수정한 때"가 그대로다.
- [ ] 세트의 삭제는 세트 행을 잠그고 한다. 평가 실행이 있을 때의 거절과 함께 삭제되는 수는 09가 더한다. 이 티켓이 병합될 때는 셀 실행이 없다.
- [ ] 권한은 다섯 모두 `operate`다. 관리자, 시스템 관리자, 관리 토큰이 부를 수 있고 읽기 전용 토큰과 인증 없는 요청은 거부된다(선례 `tests/server/test_permission_table.py`). 계약 파일과 화면의 API 코드를 같은 커밋에서 다시 만들고(`.claude/rules/server.md`), 오퍼레이션 수 시험을 다섯 올린다(선례 `tests/server/test_openapi_contract.py`).
- [ ] 새 오류 코드 `evaluation_set_not_found`(404)와 `evaluation_set_name_taken`(409)을 코드 목록과 그 시험(`tests/domain/test_errors.py`), 화면의 말 목록(`web/apps/admin/api/failure/messages.ts`)에 더한다.
- [ ] PR 제목에 느낌표를 달고 업그레이드 원고를 싣는다(명세 "데이터 모델과 마이그레이션"). 재색인은 필요하지 않다고 적는다. "LLM으로 내보내기 허용"은 아직 볼 자리가 없어 적지 않는다. 22가 덧붙인다.
- [ ] 감사 기록 기능(change-log)이 먼저 병합되어 있으면 세트의 생성, 수정, 삭제를 기록 대상에 넣는다. 질의와 글귀는 싣지 않는다(ADR 0036 "지킬 조건 넷"). 아직이면 할 일이 없다. 그 기능이 잇는다.
- [ ] 검사 넷(테스트, 린트·서식, 타입 검사, 경계)과 웹 검사(`pnpm -C web verify`)가 초록이다.
