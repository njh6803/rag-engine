# cloud-container-no-locale: 클라우드 컨테이너에 로캘이 없어 한글 파일 이름을 내려받는 e2e 시험이 실패한다

**상태:** 열림
**어디로:** `tools/hook_session_cloud_setup.py`(로캘이 비어 있으면 env 파일에 `export LANG=C.UTF-8`을 더 적는다. 시험과 변이도 함께)
**승인:** 자체 승인 2026-12-29, 1회차, 일지 2026-12-29-0001-cloud-session-setup-hook.md, 2026-12-30-2349-eval-23-judge-relevance-on-worker.md(2회차: 브라우저 장면 '원본 내려받기'가 한글 파일 이름을 잃어 `LANG=C.UTF-8`로 다시 돌렸다), 2026-12-31-1632-eval-17-first-browser-scene.md(3회차: 전체 브라우저 시험과 그 장면 하나만 돌린 것이 모두 `download`로 실패했다), 2027-01-01-1406-e2e-poll-stops-on-thrown-search-error.md(4회차, 2027-01-01: 전체 브라우저 시험이 같은 장면 하나만 `download`로 실패해 `LANG=C.UTF-8`로 전체를 다시 돌렸다), ADR 불필요. 5회차 2027-01-01, 일지 2027-01-01-0310-eval-26-browser-scene.md(전체 브라우저 시험에서 같은 장면이 실패해 `LANG=C.UTF-8`로 돌렸다) 6회차 2027-01-01, 일지 2027-01-01-1727-24-scenes-remeasure-and-feature-note.md.

클라우드 컨테이너에서 `pnpm -C web e2e`를 돌리면 원본 내려받기 시험 하나(`original.e2e.ts`)가 실패한다. 받은 파일의 이름이 `내려받기.pdf`가 아니라 `download`다. 브라우저를 Playwright의 원래 판으로 바꿔도 같고, `LANG=C.UTF-8`이나 `LC_ALL=C.UTF-8`을 주면 통과한다. 컨테이너에는 `LANG`도 `LC_ALL`도 없다. 그 시험만 조건마다 한 번씩 돌려 봤다.

e2e는 커밋의 검사 러너에 들지 않아 커밋은 막지 않는다. 웹 티켓을 클라우드 세션에서 하면 만난다. 그때까지는 `LANG=C.UTF-8 pnpm -C web e2e`로 돌린다.
