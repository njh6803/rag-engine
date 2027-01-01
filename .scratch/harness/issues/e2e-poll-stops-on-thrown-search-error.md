# e2e-poll-stops-on-thrown-search-error: 새 지식베이스의 검색을 기다리는 브라우저 장면이 도구의 오류 답을 다시 묻는다

**What to build:** `web/apps/admin/e2e/evaluation.e2e.ts`와 `web/apps/admin/e2e/group-kb.e2e.ts`는 새 지식베이스에 문서를 넣고, 그 문서가 MCP 검색에 나올 때까지 `expect.poll`로 기다린다. 첫 문서의 조각이 표에 든 뒤 검색 사본(Qdrant)을 다 채우기 전에는 검색이 "검색을 준비하는 중"이라는 오류(`search_unavailable`)로 답하는데(ADR 0046), `expect.poll`은 부른 함수가 던진 예외를 다시 시도하지 않아 장면이 바로 실패한다. 오류 답은 "아직 나오지 않았다"로 세어 다시 묻고, 한도까지 이어지면 마지막 오류를 보이며 실패하게 한다.

**대기열:** e2e-poll-stops-on-thrown-search-error

**Status:** done

- [x] 두 장면의 기다림이 검색 도구의 오류 답을 받아도 한도 안에서 다시 묻는다. 오류 답을 끼워 넣어 고치기 전에는 바로 실패하고 고친 뒤에는 통과하는 것을 본다
- [x] 한도까지 오류가 이어지면 마지막 오류를 보이며 실패한다. 그 오류에는 도구가 답한 오류 코드가 보인다
- [x] 대기열 항목이 닫힌다
- [x] e2e가 통과한다
