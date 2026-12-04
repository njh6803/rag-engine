# 2026-12-04 핫픽스: 관리자 페이지 이미지의 짓기 문맥에서 브라우저 시험 산출물을 뺀다 (harness admin-image-context)

티켓 `.scratch/harness/issues/admin-image-context.md`, 브랜치 `hotfix/admin-image-context`(`origin/main`의 `c0c1fc9`에서 땄다).

## 계기

admin 기능을 출시한 PR #154의 릴리스 실행 47273025284의 `build` 잡이 "시험한 이미지와 올린 이미지 대조"에서 멈췄다. `admin`의 시험한 이미지 설정과 올린 이미지 설정이 달랐고 `server`와 `worker`는 같았다. 번호 태그와 GitHub 릴리스는 나가지 않았다. 병합한 세션은 같은 원인이면 다시 돌려도 같은 곳에서 멈춘다고 보고 `--failed` 재실행을 하지 않았고, PR #154에 `릴리스: … 결과: 실패 …` 줄을 달았다.

## 원인과 재현

- 릴리스는 시험용으로 이미지를 한 번 짓고(`이미지 짓기(시험용)`), 단독 compose 시험(그 시험이 티켓 23의 브라우저 시험을 띄운다)을 돌린 뒤, 올릴 이미지를 다시 짓는다(`이미지 올리기`). 브라우저 시험이 `web/apps/admin/test-results-installed/`(`playwright.installed.config.ts`의 `outputDir`)를 만들고 CI에서는 `playwright-report-installed/`도 만든다.
- `deploy/images/admin.Dockerfile.dockerignore`는 `**/test-results`와 `**/playwright-report`만 뺐다. 두 새 폴더가 두 번째 짓기의 `COPY web ./` 층에 들어 설정이 갈렸다. `web/`을 통째로 복사하는 이미지가 `admin`뿐이라 `admin`만 갈렸다.
- 재현: 같은 `.dockerignore`를 붙인 임시 Dockerfile(`FROM busybox`, `COPY web /w`, `find`)을 `docker build --no-cache`로 돌렸다. 고치기 전에는 `/w/apps/admin/test-results-installed`가 실렸고(`test-results`는 의도대로 빠졌다), 고친 뒤에는 시험 산출물 폴더가 하나도 실리지 않았다. 임시 파일은 지웠다. 실제 `admin` 이미지를 두 번 지어 설정이 같아지는 것까지는 재지 않았다. 병합 뒤 릴리스 실행이 본다.

## 고친 것

- `deploy/images/admin.Dockerfile.dockerignore`: `**/test-results`와 `**/playwright-report`를 `**/test-results*`와 `**/playwright-report*`로 바꾸고 까닭을 주석으로 적었다.
- `tests/tools/test_release_ci.py`: `web/apps/admin`의 `playwright*.config.ts`가 정한 `outputDir`과 `outputFolder`(와 Playwright의 기본 이름 둘)가 모두 `.dockerignore`의 `**/` 줄에 걸리는지 보는 시험과, 옛 줄 목록으로는 설치본 시험의 두 폴더가 걸리지 않는 것을 보이는 변이 시험을 더했다.
- 시험을 쓰다 만든 결함: 처음 판은 `.dockerignore`의 첫 줄 `*`(허용 목록의 전체 제외)까지 패턴으로 읽어 모든 이름이 걸린 것으로 판정했고, 옛 파일에서도 초록이었다. `**/`로 시작하는 줄만 읽도록 고쳤고, 옛 파일(`git show origin/main:…`)로 되돌려 돌려 빨갛게(종료 1) 되는 것을 본 뒤 고친 파일로 되돌려 초록(종료 0)을 봤다.

## 셀프 리뷰: 명세 축(서브에이전트, 기준 `c0c1fc9`, 수정 파일 2개와 미추적 1개)

Critical·Major 없음. 원인 설명이 코드와 맞는다고 확인했다(`release.yml`의 두 짓기와 단독 compose 시험, `COPY web ./`가 build와 runtime 단계에 모두 있는 것, 그 층이 바뀌면 `.next`의 빌드 ID와 pdfjs 층이 새로 만들어져 설정이 갈리는 것). 다른 원인(`next-env.d.ts`, `public/pdfjs`, 업로드 시험의 임시 파일, pnpm, `.env`)은 찾지 못했다.

- Minor 1: 시험이 gitignore와 `.dockerignore`를 견주지는 않아, gitignore에는 있고 `.dockerignore`에는 없는 이름이 생기면 다시 샐 수 있다. 지금 남은 이름은 `web/apps/admin/next-env.d.ts` 하나다. 판정: 남긴다. `next build`와 `next dev`만 그 파일을 만들고 릴리스의 두 짓기 사이에는 next를 도는 곳이 없다. 지금 쓰는 곳이 없는 장치라 미룬다.
- Minor 2: 변이 시험이 실제 옛 파일이 아니라 하드코딩한 옛 줄 목록으로 흉내 낸다. 판정: 남긴다. 실제 옛 파일로 되돌려 시험이 빨개지는 것은 위에서 손으로 봤다(종료 1).
- 남은 위험(보고): 시험 앞뒤로 `web/` 아래에 이 목록에 없는 새 산출물이 생기면 같은 일이 난다. 같은 빌더의 BuildKit 캐시가 밀려 `.next`가 달라져도 같은 대조 실패가 난다. 병합 뒤 릴리스 실행이 확인하는 대로 둔다.

## 셀프 리뷰: 표준 축(서브에이전트, 같은 범위)

하드 위반 하나, 나머지는 Minor와 Nit이다.

- 하드: 티켓의 `Status`가 `ready-for-agent`였다(`docs/agents/issue-tracker.md`는 PR 전에 `done`을 요구하고 CI `ticket` 잡이 본다). 고쳤다: `done`으로 바꾸고 체크박스를 채웠다. 병합 뒤에야 확인되는 "릴리스가 끝까지 초록" 체크박스는 체크 목록에서 빼 Comments의 "남은 일"로 옮겼다. 병합 전에는 체크할 수 없는 항목이라 `done`과 어긋나서다.
- Minor: 티켓의 재현 문장에 명령이 없었다(`docs/agents/issue-tracker.md`의 프로브와 근거 절은 손으로 본 것을 그 명령과 함께 적게 한다). 고쳤다: 티켓 Comments에 재현 명령과 결과를 "손으로 봤다"로 적었다.
- Nit: `.dockerignore`에 새로 단 주석이 "시험 산출물은 폴더 이름의 앞부분으로 거른다"고 적었는데 바로 아래 `blob-report`와 `coverage`는 정확한 이름이다. 고쳤다: "아래 두 줄은 …"로 좁혔다.
- 못 보는 것: `_ignore_patterns`가 `!`로 되살리는 줄을 읽지 않고, 시험이 설정에서 읽는 이름이 큰따옴표 문자열 리터럴의 `outputDir`·`outputFolder`뿐이라는 것을 시험 주석에 적었다.
- 남긴 것: 새 `_ignore_patterns`와 바로 위 `.env` 시험의 파싱이 둘이라 중복이다(Minor). `.env` 시험은 `!web/`까지 읽는 다른 목적이라 합치지 않는다. `_not_ignored`의 부정형 이름(Nit)과 모듈 독스트링의 저장소 상태 시험 나열이 이 변경 전부터 낡은 것(Nit)도 이번에 고치지 않는다.
- 주장 검증이 맞다고 확인한 것: "`web/`을 통째로 복사하는 이미지는 admin뿐이다"(추적 Dockerfile 전부에서 `COPY web`은 `admin.Dockerfile` 43, 93줄뿐), "파이썬 이미지의 `Dockerfile.dockerignore`는 `web/`을 열지 않는다"(허용 목록이 `*`, `!pyproject.toml`, `!uv.lock`, `!README.md`, `!src/`), `web/` 아래 추적 파일 가운데 `test-results*`나 `playwright-report*`로 시작하는 것이 없어 새 글롭이 소스를 거르지 않는 것, 새 시험이 옛 파일에서 `['playwright-report-installed', 'test-results-installed']`를 남기며 빨간 것, 릴리스 실행의 사실(`build` failure, `publish` skipped, 해시 `77c452…`와 `491a8f…`, 태그는 `v0.1.0-rc.1`과 `rc.2`뿐).
- 수 세기 반례: 티켓이 "`**/test-results`와 `**/playwright-report`만 뺐다"고 썼는데 옛 `.dockerignore`는 `**/blob-report`와 `**/coverage`도 뺐다. 고쳤다: 티켓 문장을 "Playwright의 기본 산출물 폴더 이름만 정확히 뺐다"로 좁혔다.

## 다음

- 이 핫픽스를 main에 squash로 병합한 뒤 릴리스 실행이 끝까지 초록이고 번호 태그 `v0.1.0-rc.3`과 GitHub 릴리스가 나가는지 본다(`next-session` `merge.md`의 "릴리스를 기다린다"). 같은 "시험한 이미지와 올린 이미지 대조"에서 또 멈추면 이 원인 하나로 닫히지 않은 것이다. 같은 빌더의 BuildKit 캐시가 밀려 `.next`의 빌드 ID가 달라지는 길과, 시험 앞뒤 사이에 `web/` 아래에 생기는 다른 산출물이 다음 용의자다. 그때는 두 짓기의 `COPY web ./` 층을 `docker history`로 견줘 보는 일부터 한다.
- 병합 뒤 main을 dev에 합친다(`merge.md`의 "운영에서 개발로 합치기").
- 형제 문제로 남긴 것: 같은 PR(#153) 병합 직전에 흔들린 두 시험이 이 핫픽스 밖에 있다. `SearchTestPage.test.tsx`의 swr 오류(`document is not defined`, 한 번 나고 재실행으로 초록)와 `tests/server/test_admin_document_original.py`의 로그 대기(개수가 앞선 요청의 이벤트로 일찍 차는 문제. PR #153의 `1355f3a`에서 이 시험 하나만 고쳤다). 후자와 같은 모양(`log_capture.events(…, count=1)`을 앞선 요청의 이벤트가 이미 채울 수 있는 자리)이 `tests/` 다른 곳에 있는지 훑어볼 만하다. 같은 실수의 다섯 번째가 아니라 대기열에는 올리지 않았다.
- 주 체크아웃 미갱신: 루트는 `dev`의 `a2599ff`다. 새 세션이 첫 턴에 `tidy-checkouts`를 돌린다.
- 회고(retro)는 이 핫픽스와 앞선 티켓 23 PR을 묶어 한 번 돌린다. 이 일지를 쓸 때까지 돌리지 않았다.

## PR 직전 리뷰: 버그·성능 축(bug-perf-review, 기준 `c0c1fc9`, 범위 4개, 커밋 `06f7195`)

CodeRabbit CLI는 앞선 PR(#153)에서 자동 모드 분류기가 거절한 길이라 이번에는 부르지 않고 `bug-perf-review`를 돌렸다. 보안 축(내장 `/security-review`)은 돌리지 않았다. 변경은 짓기 문맥에서 파일을 더 빼는 `.dockerignore` 두 줄과 시험이라 공격면이 늘지 않는다고 봤다. 이 판단은 일지에만 남기고 재지는 않았다.

확정 결함은 없다. Minor 하나, Nit 하나(유효 2, 오탐 0).

- Minor: `**/test-results*`와 `**/playwright-report*`는 이름 앞부분만 보므로, 나중에 `web/` 아래에 `test-results-view/` 같은 앱 소스 폴더나 `playwright-reporter.ts` 같은 파일을 추적하면 이미지에서 조용히 빠진다. 임시 Dockerfile로 확인했다(`src/test-resultsview/d.ts`, `web/test-results-top.txt`, `playwright-reporter.ts`가 빠지고 `src/ok/e.ts`만 실렸다). 지금 해당하는 추적 파일은 없다(`git ls-files web`의 대소문자 무시 검색 0건). 판정: 남긴다. 이번에 샌 원인이 이름마다 줄을 더하는 방식이라 글롭이 낫다고 판단했고, 시험은 이 저장소의 추적 파일이 그 글롭에 걸리는지까지는 보지 않는다. 같은 앞부분의 앱 소스가 생기는 날 정확한 이름으로 좁힌다.
- Nit: 시험이 `outputDir`에 적힌 값 그대로 이름 목록을 만들므로 `outputDir: "../x/test-results"`처럼 경로로 적으면 거짓 빨강이 난다. 거짓 초록이 되는 길은 못 찾았다. 판정: 남긴다.
- 확인한 것: 허용 목록(`*`, `!web/`) 뒤의 `**/test-results*`가 `web/` 안의 항목을 다시 뺀다(마지막으로 맞는 줄이 이긴다). 두 폴더가 `web/apps/admin`과 `web/packages` 양쪽에서 빠진다. `next-env.d.ts`는 `.gitignore`에는 있고 `.dockerignore`에는 없지만, 시험 호스트가 `next`를 돌리지 않아 실릴 길을 못 찾았다. 해시 불일치의 다른 원인(BuildKit 캐시가 밀려 `.next`의 빌드 ID가 달라지는 것)은 코드로 닫지 못한다. 병합 뒤 릴리스 실행이 본다.
