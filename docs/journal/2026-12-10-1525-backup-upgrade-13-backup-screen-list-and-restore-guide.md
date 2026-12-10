# backup-upgrade 13: 백업 화면의 목록과 복원 안내 · 2026-12-10

`backup-upgrade` 티켓 묶음의 열세째 티켓(`.scratch/backup-upgrade/issues/13-backup-screen-list-and-restore-guide.md`)을 `/implement`로 구현한 세션의 기록이다(Sonnet 5.5). 브랜치는 `feature/13-backup-screen-list-and-restore-guide`이고 기준은 `origin/dev`다. 예약 표는 티켓 14가 더한다. 계약 파일(`openapi.json`)은 고치지 않았다.

## 한 것

- **화면.** 관리자 페이지에 `/backups` 화면을 지었다. 머리(새로 고침, 지금 백업), 알림(상태 경로의 경고), 백업 목록(20줄씩, 더 보기), 접힌 복원 칸으로 이루어진다. 시스템 관리자가 아니면 "이 계정으로는 볼 수 없습니다" 안내만 뜨고 백업 경로를 부르지 않는다.
- **목록.** 좁은 폭에서는 줄이 쌓이는 꼴, 넓은 폭(`wide:`)에서는 표로 바뀐다. DOM은 하나이고 `order-N`으로 순서를 바꾼다. 만드는 중인 줄과 대기 중인 줄에는 삭제 메뉴가 없고, 실패 기록은 이름이 있어 삭제할 수 있다.
- **삭제.** 확인 창이 백업 이름을 보이고, 실패하면 창을 닫지 않고 창 안에 까닭을 보인다(404 "이미 없습니다", 409 "지금 만들고 있는 백업입니다"). 응답이 오면 성공이든 실패든 세 읽기(목록, 상태, 예약)를 다시 한다.
- **복원 칸.** 접힌 `<details>`에 네 단계 명령(꺼내기, 멈추기, 복원, 띄우기), 복원한 뒤 할 일 네 가지, 비밀 파일 알림(서명 키를 바꾸는 명령)이 있다. 명령에는 목록에서 가장 최근에 다 된 백업의 이름이 들어가고, 없으면 `<파일 이름>`이 그대로 보인다. 각 명령에 "명령 복사" 단추가 붙는다(`CopyCommand`).
- **옆 탐색.** "백업" 항목을 더했고, 백업 경고가 있으면 경고 세모가 붙는다(`NavItem`의 `warning`). 세모는 화면 틀이 뜰 때 상태 경로를 한 번 읽어 정한다(`useBackupNavigationWarning`). 시스템 관리자가 아니면 읽지 않는다.
- **읽기 훅.** `usePolledRead`에 `manual`(스스로 다시 읽지 않음)과 `enabled`를 더했다. 백업 화면은 처음 한 번과 사람이 새로 고칠 때, 화면에서 한 일이 끝났을 때만 읽는다. `StateBadge`에 `backing_up` 상태를 더했다.
- **글자.** `format/backups.ts`가 크기(1024 단위 KB, MB, GB와 숫자 세 자리), 시각(서버의 일정 시간대 `12-07 02:00`), 생성 방법, 실패 까닭 여섯 코드, 알림 문장, 복원 명령을 만든다. 대시보드의 백업 줄도 같은 `backupFailureBase`를 쓰도록 맞췄다.
- **시험.** `BackupsPage.test.tsx` 34건, `format/backups.test.ts`, `usePolledRead.test.tsx`(`manual`, `enabled`, 온라인 재연결), `AdminScreen.test.tsx`(탐색 세모), `DashboardPage.test.tsx`. 스토리는 `BackupsView` 열둘, `DeleteBackupDialog`, `BackupsDenied`, `CopyCommand`, `StateBadge`, `AdminFrame`의 `WithBackupWarning`이다. 사진 정답은 88장이 새로 생겼고 `StateBadge`의 넷이 바뀌었다.
- **e2e.** `e2e/backups.e2e.ts`가 실제 서버와 작업자를 지난다. "지금 백업"을 누르고 "새로 고침"을 반복해 다 된 백업을 기다린 뒤, 복원 명령에 이름이 들어간 것을 보고 삭제한다. 작업자가 `pg_dump`를 테스트 데이터베이스 컨테이너 안에서 띄우도록 `e2e/stack.ts`가 `RAG_PG_TOOLS_PREFIX`를 준다.

## 정한 것

- **새로 고침은 세 읽기를 함께 다시 한다.** 목록, 상태, 예약 줄 수가 서로 다른 시각의 값이면 알림 문장이 목록과 어긋난다. 그래서 한 번에 다시 읽고, 실패는 가장 먼저 시작된 읽기의 것을 보인다.
- **이어 읽은 쪽은 첫 쪽을 다시 읽으면 버린다.** 새 백업이 맨 앞에 끼면 쪽의 경계가 밀려 이어 붙인 줄이 어긋난다.
- **도는 줄이 있으면 "지금 백업"을 막는다.** 서버가 409로 거절하는 일을 화면이 미리 막고, 그래도 409가 오면(다른 사람이 막 눌렀을 때) 알림으로 보인다.
- **화면의 동작 말은 생성·삭제를 쓴다.** 메모리의 화면 말 규칙을 따랐다. 경고 상자 머리는 "확인 필요"다.
- **디자인 토큰에 없는 클래스는 쓰지 않았다.** 처음에 `grid-cols-[...]`, `max-w-prose`, `w-12`를 썼다가 사진 비교의 "오류 화면" 34건으로 막혔다. 목록은 `flex-wrap`과 `order-N`, 분수 폭(`w-3/4`)으로, 문단 폭은 `max-w-form-max`로 바꿨다.
- **1000 GB 이상은 네 자리가 된다.** 명세가 GB 위의 단위를 정하지 않았다. 시험으로 못 박았다(`1500 GB`).

## 셀프 리뷰

범위는 `806cb2f`(HEAD)에 작업 폴더의 변경 전부(수정 20개, 미추적 다수)였고 티켓 13이 명세였다. 표준 축과 명세 축을 나란히 돌렸다.

- **고친 것.**
  - `DeleteBackupDialog.tsx` 머리 주석이 "문구를 이 티켓이 정했다"고 적었으나 실제로는 티켓 08이 `api/failure/messages.ts`에 들인 문구다. 주석과 티켓의 Comments 문장을 고쳤다.
  - 삭제 409(`backup_in_progress`) 시험이 없었다. 창 안에 문구가 보이고 창이 닫히지 않는 시험을 더했다.
  - `backupSize`에 1000 GB 이상 시험이 없었다. `1500 GB` 시험을 더했고 `threeDigits` 주석을 "GB 까지만 센다"로 고쳤다.
  - `usePolledRead`의 온라인 재연결 시험이 없었다. 더했다.
  - `backupActions`의 내부 함수 이름 `after`가 뜻을 못 알려 `thenReload`로 바꿨다.
  - e2e가 파일 이름 칸을 텍스트로 더듬었다. `row.getByRole("cell").nth(4)`로 집도록 했다.
- **남긴 것과 이유.**
  - `latestCompleteName`이 읽어 온 줄 안에서만 찾는다. 첫 쪽에 다 된 백업이 없고 더 보기 뒤에 있으면 `<파일 이름>`이 보인다. 목록은 최근 것부터이고 첫 20줄에 다 된 백업이 없는 일은 드물다. 복원 칸의 안내가 아니라 "더 보기"의 몫이라 고치지 않았다.
  - `ReadFailureAlert`의 시각이 브라우저 시각이다. 다른 화면과 같은 선례를 따랐다.
  - `alertOf`와 대시보드의 `backupWarningRow`가 닮았다. 문장이 다르고(대시보드는 첫 문장만) 합치면 두 화면이 서로 묶인다.
  - `BackupsView`의 props가 열세 개다. 페이지가 읽은 값을 그대로 넘기는 자리라 묶음 타입을 만들어도 읽기가 나아지지 않는다.
  - 티켓 본문의 "서명 키" 문장은 명세 원문이라 그대로 두었다.
- **다시 돌린 명령.** 아래 "검증"을 본다.

## 검증

- `pnpm -C web exec vitest run`의 관련 셋(`BackupsPage.test.tsx`, `format/backups.test.ts`, `usePolledRead.test.tsx`): 99건 통과.
- `pnpm -C web verify`: 초록(셀프 리뷰 반영 뒤 다시 돌렸다).
- 사진 비교 `pnpm -C web visual:admin`(정답 갱신 없이): 488건 통과(11.4분). 마지막으로 바뀐 컴포넌트 `DeleteBackupDialog.tsx`는 주석만 고쳤다.
- e2e `pnpm -C web e2e -g 백업`: 1건 통과. 파일 이름을 `cell.nth(4)`로 집는 고침을 이 실행으로 확인했다.
- 첫 커밋 시도에서 pre-commit의 `mutation tables`가 막았다. `AdminScreen.tsx`(`showAccounts` 줄)와 `usePolledRead.ts`(`revalidateOnFocus` 줄)를 고쳐서 admin 변이 표 둘(`account_and_password_screens_mutations.toml`, `web_session_mutations.toml`)의 원문이 0번이 됐기 때문이다. 원문을 현재 코드 모양에 맞추고(뜻은 같다) 두 변이를 따로 돌려 둘 다 기대대로 빨강인 것을 확인했다.
- 파이썬 쪽 다섯 검사(테스트, 린트, 서식, 타입, 경계)는 이 변경이 파이썬을 바꾸지 않았고 커밋이 부르는 pre-commit의 결과로 갈음한다.

## 회고

후보 넷을 냈다. 승인 둘(새 항목 하나, 기존 항목의 회차 하나), 기각 둘, 넘김 없음. 만료할 항목은 없다(`tools/queue_open_rows.py`를 그대로 돌렸고 "만료할 항목"이 없음이었다. 이 브랜치는 대기열 항목의 날짜를 고치지 않아 `--ref origin/dev` 대조는 생략했다).

- **승인, 토큰에 없는 클래스를 린트가 못 잡고 사진 비교에서야 드러났다.** 사건: 이 세션에서 `grid-cols-[...]`, `after:content-[...]`, `max-w-prose`, `w-12`, `font-normal`을 썼고, 사진 비교 34건이 "오류 화면이 떴다"로 실패한 뒤에야 원인을 찾아 닫힌 눈금의 클래스로 바꿨다. 층: 린트나 단위 시험이 판정할 수 있는 것이라 검사로 승인한다. 되돌림: 검사 하나를 더하는 PR이라 한 PR로 되돌린다. 일지에는 같은 사건이 다섯 번 더 적혀 있는데(2026-12-02-1426, 2026-12-02-2000, 2026-12-03-0041, 2026-12-03-1359, 2026-12-08-1650) 대기열에 오른 적이 없었다. 그래서 새 항목 `web-token-class-late-check`를 6회차로 올렸다. 더하는 것이고 이미 다섯 번째를 넘어 chore 배치 조건이다. 이 PR은 백업 화면이라 검사는 chore로 묶는다.
- **승인, 시험 틀이 서버가 내는 모양과 어긋났다.** 사건: 실패한 백업 기록에는 이름이 없다고 가정해 시험 틀을 지었다가, 명세를 다시 읽고서야 이름이 있다는 것을 알았다(삭제도 그 이름으로 한다). 같은 시험 틀에서 예약 응답의 칸 이름(`cron`, `backup_count`)도 틀렸으나 타입 검사가 잡았다. 앞의 것은 사람이 명세를 읽다 알았을 뿐 검사가 잡지 않았다. 기존 항목 `ui-fixtures-diverge-from-server-shape`의 3회차로 더했다(더한 뒤 3회차).
- **기각, 셀프 리뷰가 잡은 거짓 주석.** `DeleteBackupDialog.tsx`의 머리 주석과 티켓 Comments가 "문구를 이 티켓이 정했다"고 적었는데 문구는 티켓 08이 들인 것이었다. 구현 중에 쓴 문장이고 코드 리뷰의 표준 축이 제 몫을 해 잡았다. 반영하며 쓴 문장이 아니라서 `review-fix-sentence-overstates-adr`의 회차로 세지 않고, 리뷰가 잡도록 둔 기준을 어겨 리뷰가 잡은 사건이라 셈에서 뺀다.
- **기각, 도구 호출 거절.** 훅이 `cd` 하위 폴더, `python3`, 40줄 넘는 heredoc을 거절했다. 이미 있는 훅이 그 자리에서 알린 일이다. 일지에만 남긴다.
- **일지에만 남김, 시험 틀의 상태 응답이 로그인 기본 처리기에 덮였다.** `serveBackups`를 먼저 부르고 `signedIn()`을 부르면 상태 응답이 덮여 시험 여섯 건이 실패했다. `serving()` 도우미가 로그인을 먼저 하게 해서 풀었다. 이 시험 틀 하나의 순서 문제라 후보로 올리지 않는다.

## 다음

- **티켓 14가 같은 화면에 예약 표를 더한다.** 화면의 읽기 훅 `useBackupSchedules`는 알림 문장을 고르는 데 줄 수만 쓴다. 14는 그 읽기를 표로 쓰면 되고, `reload`가 세 읽기를 함께 다시 하므로 예약 표의 쓰기도 `backupActions` 꼴로 같은 `reload`를 받으면 된다.
- **티켓 16이 설치 안내와 복원 장면을 더한다.** 복원 칸의 명령(`docker compose cp`, `stop`, `rag-engine backup restore`, `up -d --wait`)이 설치 안내의 것과 같아야 한다. 16이 명령을 고치면 `format/backups.ts`의 `restoreCommands`와 시험을 같이 고친다.
- **후속 후보(Minor).** `latestCompleteName`을 첫 쪽 밖까지 보게 할지는 실제 설치에서 첫 20줄이 모두 실패 기록인 일이 생기는지 본 뒤 정한다.
