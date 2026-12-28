# worker-command-test-two-index-jobs: 작업자 시험이 CI에서 색인 작업 둘을 보고 60초 뒤 실패했는데, 그 시험은 색인 작업이 정확히 하나일 때만 지난다

**상태:** 닫힘 (`.scratch/eval-screen/issues/05-evidence-check.md`, 2026-12-28, 원인은 시험의 전제였다. 작업자가 뜨며 넣은 정리 작업이 맞추기 작업을 넣고, 맞추기가 색인 도중인 문서에 색인 작업을 하나 더 넣는다. 시험이 그 작업들이 끝난 뒤에 문서를 올리게 했다. 제품은 고치지 않았다)
**어디로:** `tests/test_worker_command.py`(원인이 시험의 격리이면 이 파일을, 제품이 색인 작업을 두 번 넣는 것이면 그 자리를 고친다. 원인은 아직 찾지 않았다)
**승인:** 자체 승인 2026-12-23, 1회차, 일지 2026-12-22-2330-eval-screen-design.md, ADR 불필요. 2회차 2026-12-25, 일지 2026-12-25-1255-eval-03-evaluation-tables.md. 3회차 2026-12-28, 일지 2026-12-28-1211-eval-05-evidence-check.md

문서와 프로브만 바꾼 PR #238의 CI 실행 51148545643에서 `python` 잡이 시험 하나로 실패했다(`1 failed, 8766 passed`). 실패한 시험은 `tests/test_worker_command.py::test_worker가_알림으로_깨어나_작업을_처리하고_종료_신호에_나간다`이고 문구는 `작업이 60초 안에 succeeded가 되지 않았다: [('succeeded',), ('succeeded',)]`이다.

기다리는 함수 `_wait_for_job_status`는 `kind = 'index_document'`인 작업의 상태 목록이 `[status]`와 같을 때만 돌아온다(일지의 세션이 읽었다. 커밋 `63541e0c`의 191~205행). 그래서 색인 작업이 둘이면 둘 다 succeeded여도 기한까지 기다리다 실패한다. 기한을 늘려서 풀리는 실패가 아니라서 부하에서만 빨간 시간 시험의 종류(닫힌 항목 `token-expiry-test-load-margin`)로 세지 않았다.

색인 작업이 왜 둘이었는지는 찾지 않았다. 같은 나무의 dev 푸시 실행 51137612401은 통과했다.
