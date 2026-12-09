# web-test-no-swr-retry: 웹 화면 시험이 실패한 읽기를 다시 읽지 않게 한다 · 2026-12-09

티켓 `.scratch/harness/issues/web-test-no-swr-retry.md`를 한 세션의 기록이다(Sonnet 5.5 / high). 브랜치는 `chore/web-test-no-swr-retry`다. backup-upgrade 티켓 02(PR #165)를 병합한 직후, 그 PR의 `web`과 `verify`가 같은 머리에서 두 번 빨갛게 끝났던 일을 사용자가 고쳐 달라고 해서 시작했다.

## 만든 것

- `web/apps/admin/testing/render.tsx`의 `renderPage`가 SWR 설정에 `shouldRetryOnError: false`를 둔다. 머리 주석에 까닭을 적었다.
- `web/apps/admin/testing/render.test.tsx`를 더했다. 던지는 읽기를 `renderPage`로 그리고 가짜 시계로 120초를 흘렸을 때 읽기 함수가 한 번만 불리기를 본다. 고치기 전에는 4번 불려 빨갰다.

## 찾은 것

- CI 로그(실패한 두 시도, 헤드 `a455758`)의 처리되지 않은 오류는 `ReferenceError: document is not defined`이고 쌓임은 SWR의 `isActive`(`use-swr-emll9s78.mjs` 448째 줄)다. 그 줄은 읽기가 실패한 뒤 다시 읽을지 정하는 자리라서, 실패한 읽기가 어딘가에 있었다는 뜻이다.
- 이 저장소에서 SWR을 직접 쓰는 곳은 `usePolledRead`(읽기를 값으로 감싸 SWR에게 언제나 성공으로 보이게 한다)와 로그인 화면의 한 번 읽기 둘(`shouldRetryOnError: false`)뿐이다. 그래서 실제 앱에서는 이 길로 들어갈 읽기가 없고, 들어간 것은 시험이 만든 실패한 읽기나 파일이 끝나는 순간의 어떤 예외다. 첫 오류가 무엇이었는지는 찾지 못했다.
- 재현하지 못했다. `SearchTestPage.test.tsx`를 단독으로 한 번, 동시에 여섯 개로 돌렸고, 파일이 끝난 직후에 끝나는 읽기(정리된 화면, 정리되지 않은 화면, 던지는 읽기)를 임시 시험으로 만들어 돌렸지만 모두 통과했다. vitest는 워커가 파일마다 새로 서고 끝나면 정리되므로, 파일 뒤에 남는 타이머가 다음 파일에서 터지는 모양은 아니다.

## 한계

- 이 고침이 CI의 오류를 없앴는지는 PR의 `web` 잡을 같은 머리에서 여러 번 돌려 봐야 안다. 고친 것은 오류가 지나가는 한 길(실패한 읽기의 다시 읽기)이고, 같은 오류가 다시 나면 첫 오류를 찾는 일이 남는다.

## 리뷰

- 커밋 전 셀프 리뷰(`/code-review` 두 축)는 돌리지 않았다. 변경이 시험 도우미 한 줄과 시험 파일, 티켓, 일지뿐이어서 다음 층인 PR 직전 리뷰로 갈음했다(CLAUDE.md 작업 규약 7을 줄여 적용한 것이고, 이유는 이 한 줄이다).
- PR 직전 리뷰: CodeRabbit CLI(`coderabbit review --agent --include-untracked --base origin/dev`, 0.7.5, `Seat: not assigned`)가 `review_completed`로 끝까지 돌았고 지적은 0건이다. 에이전트가 밀어 본 주장 넷(`usePolledRead`는 이 설정과 무관, 로그인 화면 읽기는 이미 같은 설정, 이 저장소의 `useSWR` 호출은 셋뿐, 재현하지 못했다는 한계의 서술)은 모두 맞았다. 시험을 쓰지 않고 맨 `render`를 쓰는 화면 시험 셋(`Modal`, `FolderPicker`, `SchedulePicker`)은 SWR을 쓰지 않는다. 보안 축은 해당이 거의 없다.
- 이 리뷰는 고치기 전에 4번 불려 빨갰다는 문장을 다시 돌려 확인하지 않았다(코드를 고치지 않는 조건). 그 문장은 이 세션이 설정을 빼고 돌려 본 결과다.

## 회고

후보 1건: 같은 오류가 다시 나면 vitest의 처리되지 않은 오류에 첫 오류를 함께 찍게 하는 검사. 사건은 한 번이고 이 고침이 아직 확인되지 않아 승인하지 않고 일지에만 남긴다(기각, 근거는 승인의 사건 조건을 채우지 못함). 새 대기열 항목은 쓰지 않았다.

## 다음

- PR을 열어 `web` 잡을 두 번 이상 돌려 본다. 통과하면 병합한다.
- 같은 오류가 다시 나면 이 티켓을 다시 열지 않고 새 티켓으로 첫 오류를 찾는다.
