# diag-bundle 13: 시스템 화면의 릴리스, 묶음 목록, 가장 최근 점검 결과 · 2026-12-16

`diag-bundle` 티켓 묶음의 열세째 티켓(`.scratch/diag-bundle/issues/13-system-screen-release-and-bundle-list.md`)을 `/implement`로 구현한 세션의 기록이다(Sonnet 5.5). 브랜치는 `feature/13-system-screen-release-and-bundle-list`이고 기준은 `origin/dev`다. 범위는 PR과 병합까지다.

## 준비

- 워크트리 격리 세션에서 시작했다. 티켓과 명세의 "화면", 그려 둔 보드(`.scratch/diag-bundle/design/`의 sys-b, Main, sys-empty, sys-denied, sys-del, sys-m)를 읽었다.
- 컨텍스트가 한 번 압축되어 중간부터는 요약을 이어받아 일했다.
- 웹 편집 확인(`/ui-design`의 절)은 화면을 거의 다 짠 뒤에야 했다. 디자인 아티팩트의 목록이 주는 화면 파일 열셋과 `canvas.json`의 sha256을 `design/`의 사본과 맞대니 열네 개가 모두 같았다. 확정한 뒤 웹에서 고친 것이 없어 근거 보드를 그대로 따른 것이 맞다. 티켓의 첫 항목은 구현 시작 전에 하라고 적었는데 순서를 어겼다. 결과는 같았다.

## 한 일

- 화면: 관리자 앱에 `/system`을 더했다(`app/system/page.tsx`, `components/pages/SystemPage.tsx`). 시스템 관리자(`me.tier === "system_admin"`)에게만 `ConnectedSystem`을 그리고 그 밖에는 `SystemDenied`("이 계정으로는 볼 수 없습니다")를 그린다. 옆 탐색과 375 위 막대의 "시스템"은 `showSystem`으로 시스템 관리자에게만 보인다.
- 부품: `SystemView`(머리, "새로 고침", 진단 묶음 절, 릴리스 절, 삭제 창), `DiagnosticResultBox`(점검 결과 상자), `DiagnosticBundleTable`(표와 375 폭 가로줄 목록), `ReleaseSection`, `DeleteDiagnosticBundleDialog`, `SystemDenied`. 아이콘 둘(탐색의 server, 빈 상태의 file-search)은 SVG로 화면 코드에 두었고 `web/packages/ui`는 고치지 않았다. `StateBadge`는 `ok`, `problem`, `unchecked`와 `label`을, `DownloadLink`는 `label`을 받도록 넓혔다.
- 읽기: `hooks/queries/diagnostics`의 `useDiagnosticBundles`와 `useReleaseInfo`가 둘 다 `usePolledRead(..., {manual: true})`라서 화면은 스스로 다시 읽지 않고 "새로 고침"과 삭제 뒤에만 읽는다. 삭제는 404 `diagnostic_bundle_not_found`를 성공으로 삼고, 끝에서 늘 다시 읽는다. 503 `diagnostic_folder_unavailable`은 `isFolderUnavailable`이 가려 "진단 묶음" 절 안의 경고로 보이고 릴리스 절은 그대로 보인다.
- 형식: `format/diagnostics.ts`가 표지 판정(문제, 확인 못 함, 정상), 시각, 크기, 점검 이름, 줄 모양을 만든다. 시각은 응답의 `timezone`으로 바꾸고 크기는 백업 쪽 `backupSize`를 다시 쓴다.
- 가짜 서버: `testing/diagnosticServer.ts`(MSW. 목록, 릴리스, 삭제)와 `testing/diagnostics.ts`(표본).
- 시험: `format/diagnostics.test.ts` 27개, `SystemPage.test.tsx` 22개, `AdminScreen.test.tsx`에 탐색 차례와 관리자 탐색 시험, 견본(`SystemView`, `SystemDenied`, `DeleteDiagnosticBundleDialog`, `StateBadge`)과 그 사진(1280과 320, 밝음과 어둠), 브라우저 시험 `e2e/system.e2e.ts` 둘.
- 브라우저 시험의 준비(`e2e/stack.ts`)가 `RAG_DIAG_DIR`를 정하고 서버를 띄우기 전에 `rag-engine diag create`로 묶음 하나를 미리 만든다. 묶음을 만드는 단추는 티켓 14가 더하므로 이 티켓의 시험은 누르지 않는다.
- 문서: `docs/release-notes/upgrade/diag-bundle-volume.md`에 시스템 화면도 같은 뜻의 경고를 보인다는 문장을 더했다.

### 범위 밖이지만 고친 `origin/dev`의 결함

- `src/rag_engine/server/app.py`의 `CreateDiagBundleDeps(...)` 조립에 `activity=PostgresDiagActivityReader(lambda: engine)`가 빠져 있었다. 티켓 10이 `activity`를 필수 칸으로 더했고 티켓 12가 서버 조립을 더하면서 서로 모른 채 병합되어 `origin/dev`에 이 결함이 있다(`HEAD..origin/dev`가 비어 있어 이 브랜치가 더한 것이 아니다). 서버가 `TypeError`로 뜨지 못한다. 브라우저 시험이 실제 서버를 띄워서야 드러났다. 한 줄을 더해 고쳤다. 같은 결함을 잡는 서버 시험은 이미 있다. `create_app`이 진단 묶음 라우터를 폴더 설정이 없어도 늘 조립하므로(`app.py`의 주석), `activity` 칸이 빠지면 `diag_dir`을 주든 말든 서버를 띄우는 시험이 모두 뜨지 못한다. 그래서 회귀 시험은 더하지 않았다. PR 본문에 적는다.

## 설계와 티켓의 차이

- **점검 결과 상자의 "정상" 표지.** 티켓 문구는 표지 셋(문제 N, 확인 못 함 N, 정상)을 말하지만, 보드(Main)는 모두 정상이면 머리와 줄 없이 한 문장만 보인다. 보드를 따랐다. 형식 함수에는 정상 표지가 있고 화면은 쓰지 않는다.
- **내려받기 단추 크기.** 보드는 작은 보조 단추인데 `web/packages/ui`의 Button에 크기가 없다. 보통 크기로 그렸다. 공용 부품은 이 티켓에서 고치지 않았다.
- **릴리스 절의 최대 폭.** 보드는 560px, 화면은 `max-w-form-max`(640px)다. 토큰에 560이 없다.
- **파일 이름 꼴.** 보드는 `rag-engine-diag-YYYYMMDD-HHMM.json`인데 서버가 쓰는 이름은 `rag-engine-diag-<YYYYMMDDTHHMMSSZ>-<via>.json`이다. 견본은 보드의 꼴을 그대로 두고, 브라우저 시험은 실제 꼴을 본다.
- **점검 표본 b의 원천 폴더.** 보드는 데이터베이스가 꺼져 있어도 원천 폴더를 정상으로 그렸으나 명세는 마이그레이션, 색인, 원천 폴더 셋이 확인 못 함(`blocked_by_database`)이다. 견본과 시험의 표본(`databaseDownChecks`)은 셀프 리뷰 전에는 보드를 따라 둘이었고, 리뷰가 지적해 명세대로 셋(문제 1, 확인 못 함 3)으로 고쳤다.

## 검증

- `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`(0 오류), `uv run lint-imports`(2 계약 유지)가 초록이다. ruff는 `app.py`에 더한 import의 차례를 한 번 고쳤다.
- `pnpm -C web verify`: 60 파일 1741 시험이 통과했고 API 코드 확인, eslint, prettier, tsc, tsconfig 검사도 초록이다.
- Storybook 시험(`pnpm -C web run test:storybook`): 104 파일 544 시험이 통과했다. 첫 실행은 다른 견본(`CreateAccountDialog`)의 브라우저 창이 60초 안에 준비되지 않아 73 파일에서 멈췄고, 다시 돌리니 모두 통과했다.
- 사진 비교는 정답을 다시 만들었다(538개 통과). 두 견본(`organisms-sourcesview--read-failed`, `organisms-systemdenied--default`)이 320 폭에서 30초 제한을 넘겨 실패했고(내용 차이가 아니라 로드 시간 초과), 그 둘만 다시 돌려 통과했다. 새 사진은 1280(열 정렬, 줄바꿈 없음)과 320(시각, 방법과 크기, 파일 이름이 한 줄씩)에서 눈으로 확인했다.
- 브라우저 시험은 서버 시험을 동시에 돌렸을 때는 시스템 장면의 정규식과 다른 장면 여섯이 실패했다. 정규식(`-YYYYMMDD-HHMM` 꼴로 적어 두었다)을 실제 이름 꼴로 고치고, 서버 시험이 끝난 뒤 다시 돌려 19개가 모두 통과했다. 나머지 여섯 실패는 자원 경합이었다.
- 서버 시험을 `-x`로 따로 돌렸을 때 756개가 통과한 뒤 권한 표 시험 하나(`test_표대로_인증_토큰은_토큰을_허용한_줄만_열고_나머지는_403이다`)가 읽기 시간 초과(`httpx.ReadTimeout`)로 실패해 멈췄다. 브라우저 시험과 사진 비교를 동시에 돌려 기계가 바빴다. 그 시험 파일만 다시 돌리니 8개가 통과했다(376초가 걸려 기계가 바쁘지 않아도 느린 시험이다). 전체는 아래 전체 러너가 본다.

## 셀프 리뷰

범위는 기준 `20850f23`, 수정한 파일 14개, 미추적 약 25개(사진 제외), 커밋 0개다. 표준 축은 sonnet, high로, 명세 축은 세션의 모델로 돌렸다.

### 표준 축의 지적과 판정

- **Major, 일지의 "점검 표본 b ... 명세를 따랐다"가 코드와 달랐다.** `databaseDownChecks`는 보드대로 확인 못 함 둘(마이그레이션, 색인)이었고 명세는 원천 폴더까지 셋(`blocked_by_database`)이다. → 표본을 명세대로 셋으로 고치고 견본 설명, 시험(4줄), 일지를 맞췄다.
- **Minor, 서버 시험이 이미 잡는다는 일지 문장의 이유가 틀렸다.** `diag_dir` 때문이 아니라 라우터 조립이 늘 돈다는 것이 이유다. → 일지를 고쳤다.
- **Minor, `diagnosticServer.ts` 머리가 맨 앞 묶음을 지우면 `latest`가 옮겨 간다고 썼으나 코드는 그대로 둔다.** → 머리를 고쳤다.
- **Minor, `StateBadge.stories.tsx`의 정상은 시스템 화면의 점검 결과가 쓴다는 주석.** 정상 갈래는 아이콘을 직접 그린다. → 주석을 고쳤다. `ok` 표지는 티켓 문구와 보드(cmp-badge)에 있어 견본으로 남긴다(남김. 이유는 아래).
- **Minor, 폴더 없음 시험이 "읽지 못했다"는 알림이 없다는 것을 단언하지 않았다.** → 단언을 더했다.
- **Nit, 견본 주석의 375와 사진의 320.** → 주석에 둘을 적었다.
- **Nit, `reading` 설명이 쓰임과 달랐다**(`SystemView`, `ReleaseSection`). 쓰임은 "실패하지 않았다"이고 값이 없을 때만 읽는 중으로 그린다. → 설명을 쓰임에 맞췄다.
- **Nit, `DiagnosticActions` 위의 설명이 함수의 동작을 말했다.** → 설명을 `diagnosticActions`로 옮겼다. `BackupMenu`의 머리에 진단 묶음 줄도 쓴다는 말을 더했다.
- **남긴 것.** (1) `DiagnosticBundleTable`과 `BackupTable`의 같은 모양(Duplicated Code)은 머리 주석이 선례를 따랐다고 적었고, 공용 부품으로 뽑는 일은 두 표를 함께 건드리는 별도 정리다. (2) `BundleToDelete`가 `BundleRow`와 같은 네 칸인 것도 `BackupToDelete` 선례의 짜임이다. (3) `StateBadge`의 `ok`는 티켓의 표지 문구와 보드에 있어 둔다.

### 명세 축의 지적과 판정

- **(b) 삭제가 실패해도 다시 읽는다**(명세는 "삭제가 끝났을 때"). → 남긴다. 계정, 백업의 훅이 같은 이유로 `finally`에서 다시 읽는 선례이고, 실패 뒤에도 화면이 서버의 사실을 보게 한다.
- **(c) 빈 상태에서 절 제목 옆에 "0개"가 보인다.** 보드(`Main`)는 목록이 없으면 묶음 수를 숨긴다. → 줄이 없으면 숨기도록 고쳤다(`SystemView.tsx`). `empty` 견본 사진을 다시 만든다.
- **(c) 삭제 창 머리 주석이 "창을 닫으면 이미 바뀐 목록이 보인다"고 썼으나 다시 읽기를 기다리지 않는다.** → 주석을 시작하고 기다리지는 않으므로 곧 보인다는 말로 고쳤다.
- **(d) 삭제는 됐는데 다시 읽기가 실패하면 지운 줄이 마지막으로 읽은 목록에 남는다.** → 남긴다. "값을 새로 읽지 못했습니다" 알림이 서고 "새로 고침"으로 풀리며, 같은 묶음을 다시 지워도 404를 성공으로 쳐서 막히지 않는다. 삭제 도중의 새로 고침은 창이 막고, 새로 고침이 먼저 돈 뒤 창을 여는 교차는 404 처리로 안전하다.
- 서버 한 줄(`activity=`)은 맞는 수정이고 `diag-bundle-volume.md`의 새 문장도 맞다고 확인했다. 티켓의 문구와 화면 문구의 글자 대조에서 어긋난 곳은 없었다.

### 다시 돌린 명령

- 반영 전에 전체 러너(`uv run python tools/run_checks.py`)가 초록이었다(check-ticket, check-notes, zizmor, lint-imports, check-instructions, check-type-escapes, pyright 둘, run-hooks, pytest 1860초). 서버 시험을 포함한 파이썬 시험 전체가 통과했으므로 앞에서 `-x`로 멈춘 서버 시험의 남은 부분과 느린 권한 표 시험도 여기서 닫혔다.
- 반영 뒤: `SystemPage.test.tsx` 22개와 `AdminScreen.test.tsx`가 통과했다. 빈 상태의 "0개" 단언은 고친 줄을 되돌려 빨강(1 실패)을 보고 되살려 초록을 확인했다. Storybook 시험은 `WithUnchecked`의 확인 못 함 줄 수 단언(2에서 3)을 고친 뒤 104 파일 544 시험이 통과했다. 사진 정답은 `empty`와 `with-unchecked`(각 네 장)만 다시 만들었고 눈으로 봤다. `pnpm -C web run lint`, `format`, `typecheck`가 초록이다. `pnpm -C web verify`의 단위 시험(60 파일)은 반영 전에 통과했고, 반영 뒤에는 고친 두 시험 파일만 다시 돌렸다. 나머지는 PR의 CI가 돈다.

### 형제 변경과 겹침

- `tools/sibling_overlap.py`가 PR #205(진단 묶음 티켓 09)와 형제 워크트리 `09-source-folder-check-and-source-facts`가 `src/rag_engine/server/app.py`를 함께 고친다고 알렸다. 내용을 보니 #205도 같은 `activity=PostgresDiagActivityReader(lambda: engine)` 줄과 import를 더하고 `sources=`, `connectors=`를 이어 더한다. 먼저 병합되는 쪽이 이기고 나중 쪽은 이 두 줄에서 글자 충돌이 나면 같은 줄을 한 번만 두면 된다.

### 커밋 훅의 첫 시도

- 첫 커밋의 pre-commit 검사에서 파이썬 시험 4개(`test_serve_command`의 서버 기동 30초 제한, `test_backup_warnings`의 읽기 시간 초과, `test_restore_source_round_trip` 둘의 읽기 시간 초과)가 실패했고 나머지 8031개는 통과했다. 모두 시간 초과 종류이고 그 파일 셋만 다시 돌리면 53개가 통과했다(9분). 이 PC에서 다른 세션이 함께 시험을 돌려 느려진 탓으로 본다(같은 변경에서 전체 러너가 앞서 초록이었다). 커밋은 훅을 건너뛰지 않고 다시 쳤다.

## PR 직전 리뷰

커밋 `1623608c`(기준 `20850f23`)를 CodeRabbit CLI 리뷰(`coderabbit-review` 서브에이전트)에 넘겼다. CLI 0.7.5의 `Seat:`은 `not assigned`(Plan: Free)였지만 `coderabbit review --agent --include-untracked --base-commit 20850f23`은 끝까지 돌았고(종료 코드 0, `review_completed`, `findings: 0`) 보안, 버그, 성능 세 축에 지적이 없었다. CLI 축이 살아 있었으므로 내장 `/security-review`와 `bug-perf-review`는 돌리지 않았다. CLI 호출에는 밀 주장을 넘기는 인자가 없어 셀프 리뷰 반영으로 새로 쓴 문장(위 "고친 것"의 일지 줄)은 이 층에서 겨냥되지 않았다.

### 커밋 훅의 부하 실패 기록

- 커밋 훅(전체 검사)이 이 PC에서 다른 세션들과 겹쳐 시간 초과(`ReadTimeout`, 서버 기동 30초, 메모리 부족 `WinError 1455`)로 세 번 실패했다(시험 4개, 25개, 2개). 다른 세션이 커밋 순서를 조정해 이 세션을 혼자 돌렸더니 같은 훅이 약 15분(21:29에서 21:44)에 통과해 커밋 `1623608c`가 만들어졌다.

## 봇 리뷰 첫 회차

헤드 `3584c533`의 검사는 모두 초록이었다. claude-review는 두 번 모두 지적이 없었다. CodeRabbit은 이 PR의 첫 리뷰에서 Minor 둘을 냈다.

- **고침: 릴리스 시험이 값을 기다리지 않았다**(`SystemPage.test.tsx` 286행). 맞다. "릴리스" 제목은 응답 전에도 그려지므로 그것만 기다리면 용어를 읽는 시점에 값이 없을 수 있다. `findByText("릴리스 번호")`를 더해 값이 그려진 뒤에 읽게 했고, 시험 22개가 통과한다.
- **보류: 진단 묶음 내려받기 링크가 세션 갱신을 거치지 않는다**(`api/diagnostics/index.ts` 30행). 명세가 "화면은 내려받기를 화면 안의 링크로 연다. 원본 내려받기가 이미 같은 길로 간다"고 정했고(`spec.md` 385행), 공용 `DownloadLink`를 원문 내려받기(`OriginalPanel`)도 쓴다. 접근 토큰이 만료돼 401을 받아도 "새로 고침"이 `adminClient`로 세션을 갱신하므로 한 번 누른 뒤 다시 내려받으면 된다. 이 화면만 다른 길(요청으로 받아 파일로 저장)로 바꾸면 화면마다 어긋나고 큰 묶음을 메모리에 올린다. 화면 전체의 설계라 이 PR에서 하지 않고 아래 "다음"에 남겼다.

## 회고

후보 여섯을 냈다. 승인 하나, 기각 넷, 일지에만 남긴 것 하나이고 넘긴 것은 없다. 승인은 이 세션에서 반영했다.

- **승인: 병합한 뒤 기준 브랜치의 푸시 실행을 보지 않았다.** 사건은 `origin/dev`의 서버 기동 결함이다. 티켓 10(#204)과 12(#203)가 2분쯤 사이로 병합됐고, 티켓 12의 서버 조립이 티켓 10의 필수 칸 `activity`를 빠뜨려 dev의 푸시 실행(49730691021)에서 `pyright`, `image`, `e2e`가 빨갰다(`gh run view`로 읽었고 pyright는 `app.py:374 Argument missing for parameter "activity"`, 나머지 둘은 `TypeError ... missing 1 required positional argument: 'activity'`였다). 이 세션의 브라우저 시험이 서버를 띄우다 우연히 찾았고 범위 밖의 두 줄로 고쳤다. 같은 틈을 닫힌 항목 `post-merge-base-push-ci-unchecked`(2026-11-23, 손상으로 세어 한 번으로 반영하기로 했으나 chore가 회차 5 이상만 고르므로 반영 없이 2026-12-08에 만료)가 이미 적었으므로 그 항목의 2회차로 잇는다. 손상(dev가 깨짐)이라 다섯 번째를 기다리지 않는다. 층은 지침이다. 틈 자체(병합 직전의 확인과 병합 사이)는 병합 도구가 막을 수 없고, dev를 strict로 하는 길은 ADR 0016이 정한 설정이라 넘김이 되므로 이번에는 빨강을 가장 먼저 보게 하는 단계를 `merge.md`의 "병합 방법"에 더했다. 반영한 자리와 회차는 위 항목 파일의 상태 줄과 승인 줄이고, 티켓 13에 `회고 반영` 줄을 더했다.
- **기각: 브라우저 시험의 정규식이 서버의 이름 꼴과 달랐다.** 보드의 `-YYYYMMDD-HHMM` 꼴로 적었다가 e2e가 실패해 알려 줬고 그 자리에서 고쳤다. 이미 있는 검사가 잡았다.
- **기각: 점검 표본이 명세와 달랐다.** 셀프 리뷰의 표준 축이 Major로 잡았다. 리뷰가 제 몫을 한 것이다.
- **기각: 훅이 막은 명령들.** 하위 폴더로 `cd`, 복잡한 git 형식, 읽기 전의 `Edit`을 훅이 그 자리에서 알렸다.
- **기각: 일지의 따옴표 인용 셋.** `check-quotes`가 경고했고 고쳤다.
- **일지에만: 커밋 훅의 부하 시간 초과(세 번)와 서버 시험을 브라우저 시험과 겹쳐 돌려 생긴 자원 경합.** 부하에서만 빨간 시간 시험 종류는 사용자가 2026-11-15에 다시 열지 않기로 했다. 새 사례는 위 "커밋 훅의 부하 실패 기록"에만 적고 항목을 잇지 않는다.

## 다음

- **티켓 14가 이어받을 자리.** 머리의 "진단 묶음 생성" 단추는 `SystemView.tsx`의 머리 `action`(지금은 "새로 고침" 하나, 이미 `flex flex-wrap`)에 더한다. 생성은 `hooks/queries/diagnostics/index.ts`의 `DiagnosticActions`에 `create`를 더해 `reload`를 부르게 한다(삭제와 같은 짜임). 가짜 서버 `testing/diagnosticServer.ts`에는 생성 경로(POST) 핸들러가 아직 없으므로 14가 더한다.
- **알림 자리.** 14의 알림 셋(시간 초과, 이미 생성하는 중, 파일을 쓰지 못함)은 `SystemView`의 `notice` 자리(머리 바로 아래, "진단 묶음" 절 위)에 선다. 이 자리에는 지금 "값을 새로 읽지 못했습니다" 알림(`ReadFailureAlert`)이 서므로, 둘이 함께 날 때 무엇을 보일지는 14가 정한다.
- **폴더 없음.** 묶음 폴더가 없으면 14의 단추는 꺼진다. 그 상태는 13이 `SystemPage`에서 `folderMissing`으로 이미 가른다.
- **사진.** 13의 시스템 화면 사진(견본 열 가지)은 머리에 단추가 더해지면 모두 바뀐다. 14가 다시 찍는다.
- **브라우저 시험.** 시스템 장면은 `web/apps/admin/e2e/system.e2e.ts`이고 서버의 `RAG_DIAG_DIR`로 묶음을 만든다. 서버가 쓰는 묶음 이름 꼴은 `rag-engine-diag-<YYYYMMDDTHHMMSSZ>-<via>.json`이라 보드의 `-YYYYMMDD-HHMM` 꼴과 다르다. 14의 정규식은 서버 꼴로 쓴다.
- **`app.py` 겹침.** 이 PR이 고친 `activity=` 한 줄과 import를 PR #205(티켓 09)도 더한다. 나중에 병합하는 쪽이 같은 줄을 한 번만 두면 된다.
- **후속 후보: 내려받기 링크의 세션 만료.** 진단 묶음과 문서 원문이 같은 `DownloadLink`(평범한 `<a download>`)를 쓰므로 접근 토큰이 만료된 채 누르면 401로 실패한다. 이 화면은 스스로 다시 읽지 않아 오래 열어 두면 더 잘 난다. 복구는 "새로 고침"을 누르고 다시 내려받는 것이다. 고치려면 두 화면의 내려받기를 함께 바꾸는 화면 전체의 설계다(PR 봇의 첫 회차 지적, 위 "봇 리뷰 첫 회차").
- **후속 후보(급하지 않다).** `DiagnosticBundleTable`과 `BackupTable`이 같은 표 뼈대를 따로 갖는다. 공용 부품으로 뽑는 일은 두 표를 함께 건드리는 별도 정리다.
- **이 PC의 부하.** 다른 세션들과 시험이 겹치면 커밋 훅이 시간 초과(`ReadTimeout`, 서버 기동 30초, `WinError 1455`)로 실패한다. 훅을 건너뛰지 말고, 혼자 돌릴 수 있게 다른 세션의 시험이 끝난 뒤 커밋한다.
