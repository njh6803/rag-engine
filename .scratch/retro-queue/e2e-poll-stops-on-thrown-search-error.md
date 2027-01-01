# e2e-poll-stops-on-thrown-search-error: 새 지식베이스를 검색해 보며 기다리는 브라우저 장면이, 검색이 잠깐 내는 "준비하는 중" 오류를 다시 시도하지 않고 바로 실패해 CI가 때때로 빨갛다

**상태:** 닫힘 (.scratch/harness/issues/e2e-poll-stops-on-thrown-search-error.md, 2027-01-01, 두 장면의 기다림을 `toPass`로 바꿔 검색 도구의 오류 답을 다시 묻게 했고, 검색 도구 오류의 메시지에 오류 코드를 실었다. dev 푸시 실행 53086500389(커밋 631640b2)의 첫 시도도 같은 장면, 같은 메시지였다. 그때 메시지에는 오류 코드가 없다)
**어디로:** `web/apps/admin/e2e/evaluation.e2e.ts`와 `web/apps/admin/e2e/group-kb.e2e.ts`(새 지식베이스에 문서를 넣고 `expect.poll`로 기다리는 두 자리. 검색 도구가 오류로 답한 것을 아직 나오지 않은 것으로 세어 다시 묻는다. 한도까지 오류가 이어지면 마지막 오류를 보이며 실패한다)
**승인:** 자체 승인 2026-12-31, 1회차(고침이라 사건 하나로 반영한다. 면제 PR이라 그 PR에서는 고치지 못했다), 일지 2026-12-31-1951-release-0-1-tickets.md, ADR 불필요. 2회차 2027-01-01, 일지 2027-01-01-0222-05-license-text-and-image-compare-command.md(dev 푸시 실행 53029679940의 첫 시도에서 같은 장면이 실패해 dev가 빨갰다). 3회차 2027-01-01, 일지 2027-01-01-0126-reject-unknown-request-names.md(2회차는 열린 PR 374가 적는다). 4회차 2027-01-01, 일지 2026-12-31-1923-22-restore-and-upgrade-fill-copy.md(PR 365의 `evaluation.e2e.ts` 장면이 실행 53084221263에서 같은 꼴로 빨갰다). 5회차 2027-01-01, 일지 2027-01-01-0310-eval-26-browser-scene.md(변이 시험에서 같은 기다림이 먼저 실패했다. 검색 평가 쪽은 이 일지의 PR이 반영했다).

`web/apps/admin/e2e/mcp.ts`의 `searchHits`는 검색 도구가 오류로 답하면 예외를 던진다. Playwright 1.63.0의 `expect.poll`은 값이 기대와 다를 때만 다시 부르고, 부른 함수가 던진 예외는 그대로 올려 바로 실패한다. 새 지식베이스의 첫 색인 버전은 만드는 순간 현재 버전이 되므로, 첫 문서의 조각이 표에 든 뒤 Qdrant의 사본을 다 채울 때까지 검색은 정해진 대로 `search_unavailable`로 답한다(ADR 0046). 근거와 기록은 일지의 "PR의 검사와 봇 리뷰" 절에 있다.

2027-01-01에 검색 평가의 두 장면이 나눠 쓰는 `web/apps/admin/e2e/evaluation.ts`의 기다림을 `toPass`로 바꿨다(eval-screen 26). `group-kb.e2e.ts`는 그 뒤 #380이 고쳤다.
