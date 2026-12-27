# 21: 맞추기 작업이 도는 중에 색인 작업이 일시 실패해도 작업자가 죽지 않는다

**What to build:** 문서를 색인하던 작업이 잠깐 실패해 다시 예약되는 순간에, 맞추기 작업이 같은 문서의 대기 작업을 넣고 있어도 작업자 프로세스가 죽지 않는다. 실패한 작업은 다른 대기 작업이 있을 때처럼 정상으로 끝난다.

**Blocked by:** 없음

**Status:** ready-for-agent

**앞 티켓:** core 20(`.scratch/core/issues/20-enqueue-order-deadlock.md`). 그 셀프 리뷰의 명세 갈래가 냈다. core 20이 만든 틈이 아니고, 그 전의 코드(문서마다 `enqueue`)에도 있었다.

**의심의 내용(코드를 읽어 세웠다. 읽은 커밋 `9e6e4291`에 core 20의 변경을 더한 것. 재현한 것이 아니다):**

1. 맞추기 작업의 `_enqueue_index_jobs`(`src/rag_engine/app/reconcile_knowledge_base.py`)는 지식베이스 행도 문서 행도 잠그지 않고 대기 작업을 넣는다.
2. 색인 작업이 일시 실패하면 `reschedule`(`src/rag_engine/app/job_failure.py`)이 문서 행과 지식베이스 행을 잠그고 `JobQueue.reschedule`을 부른다. 어댑터의 "다른 대기 작업이 없으면" 조건(`src/rag_engine/adapters/postgres/job_queue.py`)은 아직 커밋하지 않은 대기 작업을 보지 못한다. 그래서 `UPDATE`가 부분 유일 색인에서 그 커밋을 기다린 뒤 유일 위반(`23505`)으로 끝난다.
3. 어댑터는 이 위반을 맞추기 작업일 때만 받아 "다시 예약하지 않았다"로 알린다. 색인 작업은 받지 않는다.
4. `23505`는 일시 오류가 아니라서 그대로 올라간다. `src/rag_engine/worker/service.py`의 `_slot`은 `TransientFailure`만 받으므로, `serve`의 `TaskGroup`이 다른 슬롯의 작업까지 취소하고 작업자 프로세스가 끝난다. 배포용 `deploy/standalone/compose.yaml`은 `restart: unless-stopped`라 작업자가 다시 뜬다.

- [ ] 겹침 시험을 먼저 쓴다(원칙 I). 맞추기 작업이 문서의 대기 작업을 넣고 커밋하기 전에 같은 문서의 다시 예약이 들어가게 하고, 지금 코드에서 유일 위반이 나는지 본다. 나지 않으면 그 까닭을 적고 닫는다.
- [ ] 나면 다시 예약하는 쪽이 이 위반을 다른 대기 작업이 있는 것과 같이 다룬다(예: 맞추기 작업처럼 저장점으로 되돌려 "다시 예약하지 않았다"를 낸다). 다른 방법이 낫다면 그것을 고르고 까닭을 적는다.
- [ ] 검사 넷이 초록이다.
