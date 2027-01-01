# harness: 새 지식베이스를 기다리는 브라우저 장면이 검색 오류를 다시 묻는다 · 2027-01-01

티켓은 `.scratch/harness/issues/e2e-poll-stops-on-thrown-search-error.md`다. 클라우드 세션이다.

## 한 일

- `evaluation.e2e.ts`와 `group-kb.e2e.ts`의 기다림을 `expect.poll`에서 `expect(...).toPass`로 바꿨다. `toPass`는 부른 함수가 던진 예외도 다시 시도하고, 한도가 지나면 마지막 오류를 보인다(설치한 Playwright 1.63.0의 `lib/matchers/expect.js`를 읽었다).
- `mcp.ts`의 `searchHits`가 던지는 오류에 도구가 답한 오류 코드를 실었다. 전에는 "결과를 내지 않았다"만 보여 CI 기록에서 까닭을 가를 수 없었다.
- 대기열 `e2e-poll-stops-on-thrown-search-error`를 닫았다.

## 손으로 본 것

오류를 끼워 넣은 실행의 명령은 `pnpm -C web e2e evaluation group-kb --trace off`이고, 전체 브라우저 시험은 `LANG=C.UTF-8 pnpm -C web e2e --trace off`다. 오류 답은 `searchHits`에서 지식베이스를 지정한 호출의 처음 몇 번을 `search_unavailable` 도구 오류로 바꿔 끼워 넣었고, 끼워 넣은 코드는 커밋하지 않았다. 실제 검색 사본을 채우는 틈을 만든 것은 아니다.

- 고치기 전, 처음 2번을 오류로: 두 장면 모두 첫 오류에서 다시 묻지 않고 실패했다.
- 고친 뒤, 처음 2번을 오류로: 두 장면 모두 통과했다.
- 고친 뒤, 계속 오류로: 두 장면 모두 한도(60초, 45초)에서 `MCP search 가 결과를 내지 않았다(search_unavailable)`를 보이며 실패했다.
- 끼워 넣은 것 없이 전체 브라우저 시험: `LANG=C.UTF-8`을 주고 21개가 통과했다. 주지 않고 돌린 앞 실행은 '원본 내려받기' 하나가 실패했다(대기열 `cloud-container-no-locale`).
- `pnpm -C web verify`: 종료 코드 0.

## 리뷰를 반영한 뒤 다시 돌린 것

- 계속 오류를 끼워 넣은 `pnpm -C web e2e evaluation --trace off`: 한도 60초에서 `MCP search 가 결과를 내지 않았다(search_unavailable)`로 실패했다. 끼워 넣은 코드는 걷었다.
- `LANG=C.UTF-8 pnpm -C web e2e --trace off`: 21개 통과.
- `pnpm -C web verify`: 종료 코드 0(시험 2829개).

## dev를 합친 뒤

- `f5fabc9c`(PR 372)까지 합친 상태: `ruff check`, `ruff format --check`, `pyright`, `lint-imports`, `pytest -q -n 2`(10955개 통과), `pnpm -C web verify`(2829개), `LANG=C.UTF-8 pnpm -C web e2e --trace off`(21개), `sibling_overlap.py`가 모두 종료 코드 0이었다.
- `8ae3c20e`(PR 375)는 그 뒤에 합쳤다. 시험 파일 하나와 문서만 바뀌어 전체 검증은 다시 돌리지 않았고, 아래 커밋의 검사와 `pytest tests/test_backup_restore_command.py`를 돌렸다.
- `68156b40`(PR 365, 376)까지 합친 상태: `ruff check`, `ruff format --check`, `pyright`, `lint-imports`, `pytest -q -n 2`(10963개 통과), `pnpm -C web verify`(2831개), `LANG=C.UTF-8 pnpm -C web e2e --trace off`(21개), `sibling_overlap.py`가 모두 종료 코드 0이었다.
- `b62d06ee`(PR 374)는 그 뒤에 합쳤다. 설치 안내, 라이선스 글, 시험 파일 하나가 바뀌어 전체 검증은 다시 돌리지 않았고, `pytest tests/tools/test_deploy_guide.py tests/test_plan_status.py`(44개 통과), `ruff check`, `sibling_overlap.py`를 돌렸다.

## 셀프 리뷰: 명세 축

기점 `631640b2`, 커밋 전. 빠졌거나 덜 된 요구와 잘못 구현은 없다고 냈다.

- 고친다: 일지의 "명령은 모두"는 오류를 끼워 넣은 실행에만 맞다.
- 고친다: 일지 "다음"에 PR 372가 빠졌다.
- 고친다: 두 시험의 주석에 "첫 문서의 조각이 표에 든 뒤"라는 조건이 빠졌다. 조각이 표에 없으면 검색은 빈 결과를 낸다(ADR 0046의 "채우는 동안" 줄).
- 고친다: 티켓의 "지금은 검색할 수 없다"는 원문에 없는 인용이다.
- 남긴다(Minor): `toPass`는 도구의 오류 답만이 아니라 HTTP 거절, 시간 초과, 결과 모양 오류도 다시 시도한다. 통과로 바뀌지는 않고 한도(45초, 60초) 뒤에 마지막 오류를 보이며 실패한다. 도구 오류만 다시 시도하려면 오류 종류를 가르는 코드가 더 필요해 두지 않았다.

## 셀프 리뷰: 표준 축

기점 `631640b2`, 커밋 전. Critical·Major 없음.

- 고쳤다(두 축 공통): 두 시험의 주석에 "첫 문서의 조각이 표에 든 뒤"를 붙였다.
- 고쳤다(두 축 공통): 티켓의 인용을 ADR 0046의 "검색을 준비하는 중"으로 바꿨다.
- 고쳤다(두 축 공통): 일지의 명령 문장을 오류를 끼워 넣은 실행으로 좁히고 전체 시험의 명령을 적었다.
- 고쳤다: `errorCodeOf`의 `try`를 `JSON.parse` 하나로 좁혔다.
- 고쳤다: 두 주석의 Playwright 동작 곁에 버전과 파일(1.63.0, `lib/matchers/expect.js`)을 적었다.
- 고쳤다: 일지 "다음"의 문장을 바꾸고 PR 372를 더했다.
- 고쳤다: 대기열 상태 줄의 "같은 오류"를 "같은 메시지"로 바꿨다. 그때 CI 기록에는 오류 코드가 없다.
- 남긴다(냄새, 판단 사항): 두 시험의 `toPass` 기다림과 주석이 겹친다. 두 곳의 판정이 달라(문서 키, 결과 수) 도우미로 묶지 않았다.

## PR 직전 리뷰

사용자가 "dev로 PR 열기"라고 답해 `68156b40`(PR 376)까지 합치고 리뷰를 돌렸다. CodeRabbit CLI는 이 컨테이너에 없어 대체 둘을 돌렸다.

- 내장 `/security-review`: High와 Medium 취약점이 없다.
- `bug-perf-review`: 코드 세 파일에는 지적이 없다. Minor 하나(일지 "다음"이 병합된 PR 365를 열린 PR로 적었다)를 냈고 고쳤다.

## 회고

후보 다섯. 승인 2(회차 더하기), 기각 2, 일지에만 1, 넘김 0. 이 세션에서 환경에 반영한 것은 없다.

- 승인(회차): 컨테이너에 로캘이 없어 '원본 내려받기' 장면이 실패했다. 열린 항목이 이미 처방한 사건이라 `cloud-container-no-locale`에 4회차를 더했다.
- 승인(회차): 시험 주석 둘이 조건을 빼고 넓게 적었고 Playwright의 동작을 파일 없이 적어 셀프 리뷰가 잡았다. `docs/agents/issue-tracker.md`의 근거 절을 어긴 것이라 `measured-claim-conditions-after-guideline`의 본문에 65회차를 적었다(처음에 64회차로 적었으나 먼저 병합된 PR 375가 64회차를 써서 뒤로 옮겼다).
- 기각: 하위 폴더로 `cd`한 명령, 84줄 heredoc, `.env`를 빼지 않은 `grep`은 이미 있는 훅이 그 자리에서 막았다.
- 기각: `errorCodeOf`의 넓은 `try`와 티켓의 부정확한 인용은 리뷰가 잡도록 둔 기준이라 리뷰가 제 몫을 했다.
- 일지에만: 열린 PR 365, 372, 374가 같은 항목의 승인 줄을 고친다. 이 세션에서 충돌이 난 것은 아니어서 `queue-round-collision-after-expiry`의 회차를 더하지 않았다.

만료할 항목은 없다(`queue_open_rows.py --ref origin/dev`).

## 다음

- **dev로 가는 PR의 CI와 봇 리뷰를 확인하고 병합한다.** CI의 `e2e` 잡은 PR에서 처음 돈다.
- 이 브랜치가 닫은 대기열 항목의 승인 줄에 회차를 더한 PR 365와 374는 병합되어 이 브랜치에 합쳤고 충돌은 없었다. 이 브랜치는 상태 줄만 고쳤다.
- 열린 PR 377(eval-screen 26)이 `evaluation.e2e.ts`의 준비 코드를 새 파일 `evaluation.ts`로 옮기며 같은 `toPass` 수정을 넣었다(그 브랜치의 커밋 `c07155a8`을 읽었다). `evaluation.e2e.ts`의 그 덩어리는 나중에 합치는 쪽에서 충돌하고, PR 377의 것을 두면 수정이 남는다. `group-kb.e2e.ts`와 `mcp.ts`는 그 PR이 고치지 않는다.
- PR 377도 `cloud-container-no-locale`에 4회차를 적었다. 나중에 합치는 쪽이 자기 것을 5회차로 옮긴다. 그러면 그 항목은 반영할 횟수(다섯 번)에 이른다.
