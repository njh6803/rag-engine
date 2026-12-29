# documents-page-test-waits-for-count: 문서 화면 시험이 목록 응답을 기다린 뒤 수를 찾는다

**What to build:** `web/apps/admin/components/pages/DocumentsPage.test.tsx`의 "제목, 거른 전체 수, 설명, 파일 올리기 단추를 보인다"는 제목만 기다린 뒤, 목록 응답이 와야 그려지는 수(1,284)를 바로 찾는다. 응답이 조금 늦으면 CI의 `web` 잡이 실패한다. 수를 찾는 줄이 그 수가 보일 때까지 기다리게 바꾼다. 화면 코드는 바꾸지 않는다. change-log 화면 PR의 `web` 잡이 이 시험으로 두 번 실패해, 그 PR(`docs/change-log-screens`)에 함께 싣는 harness 티켓이다.

**대기열:** documents-page-count-test-races-list-fetch

**Status:** done

- [x] 목록 응답을 `await delay(0)`(msw)으로 늦추면 옛 시험은 CI와 같은 오류(`Unable to find an element with the text: 1,284`)로 실패하고, 고친 시험은 같은 지연에서 통과한다. 지연은 확인할 때만 넣고 커밋하지 않았다
- [x] 지연이 없을 때 `pnpm -C web verify`가 통과한다
- [x] 회고 반영: 문서 화면 시험이 수를 기다리게 고쳤다, 일지 2026-12-24-2134-change-log-screens.md
