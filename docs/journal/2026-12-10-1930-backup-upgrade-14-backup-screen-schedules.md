# backup-upgrade 14: 백업 화면의 예약 표와 생성·수정 창 · 2026-12-10

`backup-upgrade` 티켓 묶음의 열넷째 티켓(`.scratch/backup-upgrade/issues/14-backup-screen-schedules.md`)을 `/implement`로 구현한 세션의 기록이다(Sonnet 5.5). 브랜치는 `feature/14-backup-screen-schedules`이고 기준은 `origin/dev`다. 계약 파일(`openapi.json`)은 고치지 않았다.

## 한 것

- **예약 표.** 백업 화면의 알림과 백업 목록 사이에 "백업 예약" 칸을 더했다(`BackupScheduleSection`, `BackupScheduleTable`). 칸은 이름과 켜기 스위치, 일정(풀이와 흐린 cron), 보관 개수, 다음 실행, 마지막 백업, ⋯ 메뉴다. 꺼진 예약은 다음 실행이 "꺼짐"이고, 예약이 없으면 빈 상태 상자에 "예약 생성" 단추가 하나만 있다.
- **생성·수정·삭제 창.** `BackupScheduleDialog`(생성과 수정이 한 부품), `DeleteBackupScheduleDialog`. 생성 창은 이름, 일정, 보관 개수(1~100, 기본 7), "생성한 뒤 바로 켜기"(기본 켜짐)이고, 수정 창은 이름을 글자로만 보이고 일정과 보관 개수만 보낸다. 요청이 가는 동안 창을 닫지 못한다.
- **일정 고르기.** `SchedulePicker`에 `allowNone`(백업 예약은 "일정 없음"을 뺀다)과 `footer`(시간대 안내 대신 풀이와 다음 실행 세 번)를 더했다. 풀이는 화면이 만든다(`format/backupSchedule.ts`: 매일, 매주, 정해 둔 간격, 매달 며칠 네 꼴).
- **다음 실행 미리 보기.** `useSchedulePreview`가 입력이 멈춘 300ms 뒤에 서버에 한 번 묻는다. 다섯 칸이 아니면 묻지 않고 "다섯 칸이어야 합니다. 지금은 네 칸입니다."를 보인다. 서버가 `invalid_schedule`로 거절하면 그 글을 일정 칸 아래에 보인다.
- **서버가 거절한 값.** `format/backupScheduleIssues.ts`가 409 `backup_schedule_name_taken`, 422(이름 꼴, 예약어, 일정, 보관 개수)를 칸마다 나눈다. 404 `backup_schedule_not_found`와 서버 오류는 창 안의 알림에 요청 식별자와 함께 보인다.
- **읽기 다시.** 스위치, 생성, 수정, 삭제가 끝나면 `backupActions`의 `reload`로 세 읽기를 함께 다시 한다.
- **시험.** `BackupSchedules.test.tsx` 49건, `format/backupSchedule.test.ts`, `format/backupScheduleIssues.test.ts`, `hooks/queries/backups/preview.test.tsx`(가짜 시계), `SchedulePicker.test.tsx`. 스토리는 `BackupScheduleDialog`, `DeleteBackupScheduleDialog`, `SchedulePicker`의 `Backup`·`BackupFieldCount`, `BackupsView`의 예약 칸이 서는 스토리다. 13이 찍은 `BackupsView` 사진 가운데 예약 표가 서는 열 스토리(40장)를 다시 찍었다.
- **e2e.** `e2e/backups.e2e.ts`가 예약 생성 창으로 예약을 만들어 표에 다음 실행 시각과 함께 뜨는 것을 본 뒤 13의 장면으로 잇고, 끝에 예약도 삭제한다.

## 정한 것

- **칸 아래 문구.** 이름 겹침은 `api/failure/messages.ts`의 문구를 이름 칸에, 이름 꼴과 예약어는 화면이 먼저 보는 같은 글(`NAME_INVALID`, `NAME_RESERVED`)을 이름 칸에, 일정은 서버 `invalid_schedule`의 글을 직접 쓰기 칸 아래에, 보관 개수는 `RETENTION_INVALID`를 그 칸에 보인다. 이름, 보관 개수, 일정 칸 수는 서버에 보내기 전에 같은 규칙으로 먼저 본다(서버가 다시 본다).
- **삭제 창.** 그 예약이 만든 백업 수(0개여도)와 "남은 백업은 더는 저절로 삭제되지 않습니다. 필요 없으면 백업 목록에서 삭제하세요." 줄을 늘 함께 보인다(아래 "삭제 창은 0개여도 두 안내를 보인다").
- **375 폭.** DOM 하나를 CSS로 한 열 꼴로 늘어놓는다(13의 백업 목록과 같은 방법).
- **풀이의 범위.** 분과 시가 정해진 매일, 매주, 매달은 분까지 푼다(보드 `bk`의 `매주 일요일 03:30`). 매달은 1일에서 28일만 푼다. cron은 29일에서 31일이 없는 달을 건너뛰므로 "매달 31일"은 거짓이다. 처음에는 31일까지 풀었고 셀프 리뷰의 표준 축이 짚었다. 처음에는 원천의 풀이(정각만 푼다)를 그대로 써서 보드의 03:30을 풀지 못했는데 명세 축이 짚었다.
- **미리 보기는 고친 즉시 앞 답을 지운다.** 지연 시간(300ms) 동안 풀이는 지금 입력으로, 다음 실행은 앞 값으로 그려져 서로 어긋났다. 고친 직후부터 답이 올 때까지 `loading`을 돌려주도록 훅을 고쳤다.
- **삭제 창은 0개여도 두 안내를 보인다.** 처음에 0개이면 둘째 줄을 뺐는데 `backup_count`는 다 된 백업만 세므로 틀렸다(만드는 중이던 백업과 실패 기록이 남을 수 있다). 티켓대로 되돌렸다.

## 셀프 리뷰

범위는 `1c5ffa0`(HEAD)에 작업 폴더의 변경 전부(수정 14개와 사진 정답 40장, 미추적 16개와 사진 정답 52장)였고 티켓 14가 명세였다. 표준 축과 명세 축을 나란히 돌렸다.

- **고친 것.**
  - [Minor] 표준: `DeleteBackupScheduleDialog`의 머리 주석과 스토리가 보드 이름을 `bk-del-schedule`로 썼다. 실제 보드는 `bk-del-sched`다.
  - [Minor] 표준: `BackupsPage.tsx`와 `BackupsView.tsx`의 머리 주석이 다시 읽는 때를 "지금 백업, 삭제"로만 적었다. 예약의 켜기·끄기·생성·수정·삭제를 더했다.
  - [Minor] 표준: `plainInteger`가 `format/schedule.ts`와 `backupSchedule.ts`에 같은 글자로 있었다. 하나를 내보내(`export`) 쓴다.
  - [Minor] 표준: `testing/backupServer.ts`가 `localeCompare`로 정렬했다. 서버는 `collate "C"`(글자 값 순서)다. 같은 순서로 맞췄다.
  - [Minor] 표준: `preview.ts`의 머리 주석이 처음 값도 기다리는 것처럼 적었다. 창이 열릴 때 이미 있는 표현식은 바로 묻는 것으로 고쳤다.
  - [Minor] 표준, 주석 모양: `BackupMenu.tsx`, `SchedulePicker.tsx` 머리 주석의 긴 줄과 끼어든 문장을 다듬었다.
  - [Minor] 명세: 모두 꺼진 예약 표를 보는 페이지 시험이 없었다. 더했다.
  - [Minor] 명세: 창을 닫지 못하게 하는 코드와 켜고 끄는 중의 스위치 막기에 시험이 없었다(코드를 지워도 초록). 시험 둘과 변이 둘을 더했다.
  - [Minor] 명세: 삭제 창의 0개 변형(앞 절). 그리고 풀이가 분을 못 푸는 것과 31일까지 푸는 것(앞 절).
  - 티켓 Comments의 사실 틀 넷: 닫기 길(취소, 오른쪽 위 닫기, Esc이고 막을 눌러서는 원래 닫히지 않는다), 시험이 든 파일(`BackupSchedules.test.tsx`), 요청 식별자(응답이 없으면 없다), 일지의 스토리 수(10개가 바뀌었다).
- **남긴 것과 이유.**
  - 보드 `cmp-schedule`에 없는 글 둘(패널 제목의 시간대 이름, `RAG_SCHEDULE_TIMEZONE` 안내)은 서버마다 시간대가 달라 기준이 필요하다고 보고 남겼다. 걷는 자리는 티켓 Comments에 적었다.
  - `BackupScheduleTable`이 `BackupTable`과 표 뼈대를 닮았고(`Cell`, `ROW`, `CELL`), `BackupScheduleSection`이 `dialog.kind`를 세 번 가른다. 닮은 표 뼈대는 `HEAD` 상수가 여덟 파일에 있는 저장소의 선례이고, 합치면 두 표가 서로 묶인다. 세 번의 가름은 다이얼로그 셋의 읽기 순서를 그대로 보이는 쪽이 낫다고 보았다.
  - `BackupMenu`의 이름은 백업만 가리키지만 예약 줄 메뉴도 맡는다. 이름을 바꾸면 13의 파일과 시험이 같이 바뀌어 이 티켓의 몫을 넘는다.
- **다시 돌린 것.** 단위 446건(관련 18파일)과 `pnpm -C web verify` 1690건, `test:storybook` 518건, 사진 비교 `-g "backup|schedule"` 86건이 초록이다.

## PR 직전 리뷰

CodeRabbit CLI는 소스를 밖으로 보내는 일이라 쓰지 않고 `bug-perf-review` 에이전트가 같은 축을 봤다(범위: 기준 `1c5ffa0`, 파일 59개). `/security-review`는 신뢰도 8 이상의 지적이 없었다(예약 이름은 생성된 OpenAPI 클라이언트의 경로 매개변수로만 주소에 들어가고, 새 코드에 `dangerouslySetInnerHTML`·`innerHTML`·`eval`·`href`가 없다).

- **Critical·Major는 없었다.** 밀 주장 여섯 가운데 반례가 나온 것은 하나(예약 쓰기 뒤 목록 다시 읽기의 부작용)였다.
- **남긴 것과 이유.**
  - [Minor] 예약을 쓰면 백업 목록의 첫 쪽까지 다시 읽어 "더 보기"로 이어 읽은 쪽이 사라진다. 티켓의 "끝나면 화면을 다시 읽는다"와 13이 정한 세 읽기 함께 다시 읽기(같은 시각의 값으로 알림 문장을 맞춘다)를 따른 것이다. 예약 쓰기가 백업 목록을 바꾸지 않으므로 `reload`를 둘로 가르는 길도 있으나 13의 결정을 바꾸는 일이라 후속 후보로 남긴다.
  - [Minor] 스위치를 누른 직후 같은 줄을 삭제하면 켜기 요청이 404를 받아 "예약을 켜거나 끄지 못했습니다"가 뜬다. 그 줄은 이미 사라졌고 알림은 다른 창에서 지운 예약과 같은 모양(티켓이 404를 보이라고 정했다)이다. 좁은 갈래라 두었다.
  - [Minor, 보류] 이름이나 보관 개수 칸에서 엔터로 제출하면 칸이 `disabled`가 되어 포커스를 잃을 수 있다. 실제 브라우저에서 확인하지 못했다. `disabled={pending}`은 계정 만들기, 원천 만들기, 토큰 발급 등 기존 창 열 곳 남짓이 같은 방식이라 이 티켓에서 따로 고치지 않았다. 고친다면 그 창들을 함께 고친다.

## 검증

- 변이 표 `.scratch/backup-upgrade/probes/schedule_screen_mutations.toml` 스무 건이 모두 기대대로 빨강이다. 처음에는 두 건이 표지(시험 이름이 원문에 있어 도구가 거절했다)와 맞지 않았고, 한 건(32일)은 풀이 규칙이 바뀌어 원문을 맞췄다. 처음 한 번 돌렸을 때 빨강 없이 초록이던 곳이 넷 있어 시험을 더했다(미리 보기 훅의 일정 칸 거절·바뀐 뒤 불러오는 중, 창 닫기 막기, 스위치 막기).
- `pnpm -C web verify` 1690건 통과. `pnpm -C web test:storybook` 518건 통과.
- 사진 비교 `pnpm -C web visual:admin`을 정답 갱신 없이 돌려 509건이 통과하고 5건이 실패했다. 새 스토리 둘(`schedulepicker--backup`, `--backup-field-count`)은 정답이 없었고(갱신 뒤에 더한 스토리다), `backupscheduledialog--name-taken`은 선택 칸 글자가 때때로 어긋났다(실행 여덟 번 중 두세 번). 거절이 한 틀 안에 돌아와 막혔다 풀린 선택 칸이 한 번도 그려지지 않아서라고 보고, 스토리의 거절을 200ms 뒤에 돌아오게 하자 같은 사진이 연속 여덟 번 통과했다. 같은 묶음의 `-g "backup|schedule"`을 다섯 번 돌렸을 때 한 번 1건이 실패했으나(어느 스토리인지 보지 못했다) 이어진 네 번은 모두 통과했다.
- e2e `pnpm -C web e2e -g 백업`: 1건 통과.
- `uv run ruff check .`, `uv run ruff format --check .` 통과. `uv run python tools/run_checks.py`는 셀프 리뷰 반영 전에 한 번 통과했고, 커밋의 pre-commit이 다시 돈다.
- 첫 `test:storybook`은 의존성 다시 최적화와 겹쳐 모듈을 못 받아 실패했다(사진 비교 갱신과 같이 돌린 탓). 따로 다시 돌려 통과했다.

## 회고

후보 여섯을 냈다. 승인 셋(회차 둘, 새 항목 하나), 기각 셋, 넘김 없음. 만료할 항목은 없었다.

- **승인: `surface-tests-after-implementation`의 11회차.** 사건: 창을 닫지 못하게 막는 코드와 켜고 끄는 중의 스위치 막기를 시험 없이 써서, 셀프 리뷰 명세 축이 코드를 지워도 초록이라고 짚었다. 미리 보기 훅의 두 갈래도 변이를 넣자 살아남았다. 층: 이 항목의 처방(구현 스킬의 시험 먼저 단계)이 이미 있고 아직 반영 전이라 회차만 더했다. 되돌림: 승인 줄 한 줄이다.
- **승인: `journal-counts-stale-after-late-edits`의 4회차.** 사건: 일지 "정한 것"의 삭제 창 서술이 같은 일지의 뒤 절에서 뒤집힌 결정을 그대로 두고 있었다(0개이면 둘째 줄을 뺀다고 적었으나 티켓대로 되돌렸다). 회고에서 내가 대 보고 고쳤다. 층과 되돌림은 위와 같다.
- **승인: 새 항목 `story-rejection-same-frame-visual-flake`(1회차).** 사건: `backupscheduledialog--name-taken`이 실행 여덟 번 중 두세 번 사진이 어긋났고, 거절을 200ms 뒤에 돌려보내자 사라졌다. 사진 비교는 도커에서 도는 느린 단계라 바퀴마다 몇 분이 든다. 층: 검사가 미리 알 수 없는 판단이라 `CODING_STANDARDS.md`의 한 줄 후보이고, 같은 실수의 다섯 번째에 반영한다. 되돌림: 새 파일 하나다.
- **기각: 변이 표의 표지가 시험 원문에 있어 도구가 거절한 것.** 도구가 구현 단계의 실행에서 그 자리에 거절해 커밋 전에 잡혔다. `mutate-check-new-table-marker-quality`가 막으려는 사건(검사가 커밋에서야 거절한다)이 아니다.
- **기각: 풀이가 31일까지 풀고 분을 못 푼 것, 삭제 창이 0개에서 둘째 줄을 뺀 것.** 리뷰의 표준 축과 명세 축이 제 몫으로 잡았고, 리뷰가 잡도록 둔 기준이라 회차로 세지 않는다.
- **기각: `test:storybook`이 사진 비교 갱신과 겹쳐 모듈을 받지 못한 것, 막는 훅이 `cd`와 파이프를 거부한 것.** 앞의 것은 한 번 다시 돌려 끝난 값싼 사건이고 같은 종류의 앞 사건이 없어 층을 고를 수 없다. 뒤의 것은 훅이 그 자리에서 막았다.

## 다음

- **티켓 16이 설치 안내와 복원 장면을 더한다.** 복원 칸의 명령이 설치 안내의 것과 같아야 한다(13의 "다음"과 같다). 16이 명령을 고치면 `format/backups.ts`의 `restoreCommands`와 시험을 같이 고친다.
- **후속 후보(Minor): 예약 쓰기 뒤 백업 목록 다시 읽기.** 예약 쓰기가 백업 목록의 "더 보기"로 이어 읽은 쪽을 버린다. 예약 쓰기는 상태와 예약만 다시 읽도록 `reload`를 가를지는 사람이 정한다.
- **후속 후보(Minor): 열린 창의 포커스.** 창의 칸을 `disabled`로 막으면 엔터 제출 뒤 포커스를 잃을 수 있다. 같은 방식의 창이 열 곳 남짓이라 고친다면 한꺼번에 고친다.
