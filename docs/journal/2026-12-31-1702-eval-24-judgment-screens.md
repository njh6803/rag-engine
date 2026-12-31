# 2026-12-31 eval-screen 24: 화면에서 LLM 판정을 걸고 결과를 본다

## 셀프 리뷰

범위: base `7b786f59`, 커밋 전 작업 트리(PNG 제외). 표준 축(sonnet, high)과 명세 축을 병렬로 불렀다.

### 표준 축 보고

Critical·Major 없음. 시험과 변이는 돌리지 않았다(변이 파일의 원문이 한 번씩 있는 것만 확인).

- Minor 1: 거절 시험이 알림의 제목만 단언한다(실패의 까닭까지 단언하라는 표준).
- Minor 2: `judgeCheckboxHelp(…, checked)` 가 위치 불리언으로 갈래를 고른다.
- Minor 3: 판정도 막는데 "막는 평가"만 적은 주석이 남았고, `EvaluationCancelDialog` 머리의 사용처에 실행 삭제 창이 빠졌다.
- Minor 4: "잠기면 까닭이 보인다"의 반례. 읽는 중(`reading`)이면 까닭 없이 잠기고, 결과 화면과 일정 창은 읽기 실패도 알리지 않는다.
- Nit 5: 틀린 설명 셋(`JUDGMENT_WAITING` 주석, `checked` 설명, 시험명 "잠긴 까닭 대신"). Nit 6: 시험명 `"%s %s"`, `"상태 %s"`.
- 지정 주장: 일정 주석의 "앞뒤 빈칸만 다듬어 연다"는 부정확하다(입력칸은 원문 그대로이고 다듬는 것은 `expressionOf`다). 가짜 서버 머리 주석의 순서 설명은 맞지만 `EvaluationDelete.test.tsx` 두 곳이 반대 순서다(Minor).
- 판단 사항: `EvaluationRunRemove` 가 취소 흐름과 문장을 다시 짠다. 판정 상태 라벨과 "10"의 중복. `JudgmentBadge` 의 `Record<string, …>`. `judgment_not_running` 갈래를 밟는 시험이 없다. 판정만 도는데 대기 화면 제목이 "앞의 평가가…"다.

### 명세 축 보고

- Major 1: 확인 창이 열린 채 다른 곳에서 건 판정이 읽히면 창을 숨기기만 하고 `overlay="judge"` 가 남는다. 그 판정이 취소되거나 끝나면 확인 창이 누르지 않았는데 다시 선다. 실행 삭제 창의 `confirming` 도 같다.
- Minor 2: `judgment_not_running` 으로 거절된 취소의 알림이 다음 판정이 대기가 되면 다시 뜬다.
- Minor 3: 일정 창에서 새로 켠 뒤 허용이 꺼지면 "회차마다 판정을 건너뜁니다"라 적지만 저장은 409 로 거절된다.
- Minor 4: 허용·판정기 읽기가 실패하면 결과 화면 단추가 까닭 없이 잠긴다. 시작 창은 지식베이스 목록을 읽기 전에도 "평가 시작"이 눌려 다시 시작의 판정이 말없이 빠진다.
- Minor 5: `evaluation_in_progress` 의 말이 "평가를 취소하거나 끝난 뒤에 삭제하세요" 그대로다(티켓 24의 메모가 짚었다).
- Minor 6: 결과 화면 머리 주석 "취소는 확인한 뒤에 보내고"가 판정 취소와 어긋난다.
- Nit 7: 지식베이스를 바꾸면 판정 칸이 꺼지는 동작이 명세에 없고 시험도 없다.

### 반영

고친 것(명세 축): Major 1은 판정이 도는 것이 읽히면 `overlay` 를 비우고, 실행 삭제 창은 `useDeletionBlock` 으로 옮겨 자체 `confirming` 을 없앴다. Minor 2는 끝난 판정의 취소 실패를 비운다. Minor 3은 걸 수 없으면 새로 켠 칸을 끈다. Minor 4는 잠긴 까닭에 `unread`(읽지 못함)를 더하고 허용을 읽는 동안 "평가 시작"을 막는다. Minor 5의 말은 "대기 중이거나 도는 평가나 판정이 있어 삭제할 수 없습니다. 취소하거나 끝난 뒤에 삭제하세요."다. Minor 6의 주석을 좁혔다. Nit 7의 동작은 다른 지식베이스의 글이 말없이 나가지 않게 두고 시험을 더했다.

고친 것(표준 축): 거절 시험에 까닭 단언, `judgeCheckboxHelp` 의 위치 불리언을 자리 이름(`JudgeSlot`)으로, 낡은 주석, 시험 이름, 일정 주석 둘, `EvaluationDelete.test.tsx` 의 처리기 순서, "10"을 `JUDGED_RANKS` 로, 판정만 도는 대기 화면의 제목, 거절된 판정 취소의 삭제 창 시험.

남긴 것: 판정 상태의 말이 `StateBadge` 와 `judgmentStateText` 에 따로 있다(건너뜀의 말이 서로 달라 한 표로 묶지 않았다). `JudgmentBadge` 의 `Record<string, …>` 는 `RunBadge` 처럼 뒤에 늘 수 있는 상태를 받으려는 것이다. 읽는 중(`reading`)의 잠깐은 까닭 없이 잠긴다.

## 검사

- `pnpm -C web verify` 통과(시험 2,786개).
- `.scratch/eval-screen/probes/judgment_screen_mutations.toml` 의 변이 14개가 모두 빨강이다.

## PR 직전 리뷰

CodeRabbit CLI가 이 컨테이너에 없어 `bug-perf-review` 와 내장 `/security-review` 로 본다.

### 버그·성능 축(`bug-perf-review`, 기준 `6ade61f5`)

Critical·Major 없음. Minor 3건, 모두 코드를 읽어 판정했다(시험을 돌리지 않았다). 밀 주장 6개는 코드와 일치.

- Minor 1: 확인 창이 열린 사이 다른 곳의 판정이 30초 안에 끝까지 돌면 화면이 대기·진행을 못 보고 `completed` 를 읽어 창이 남는다.
- Minor 2: 시작 창에서 고른 지식베이스가 삭제돼 저절로 바뀌면 켜 둔 판정이 새 지식베이스에 그대로 적용된다.
- Minor 3: 판정이 끝난 실행에서도 쓰지 않는 지식베이스 허용과 설정을 30초마다 읽는다.

반영: 셋 다 고치고 고치기 전에 빨강인 시험을 하나씩 더했다. 확인 창은 걸 수 있는 실행(`canJudge`)이 아니게 되면 치우고, 허용도 그때만 읽는다. 시작 창은 고른 지식베이스가 저절로 바뀌어도 판정 칸을 끈다. `pnpm -C web verify` 통과(시험 2,795개).

첫 커밋 시도는 `mutation tables` 검사만 빨갰다. `start_and_progress_mutations.toml` 의 "도는 평가가 있어도 느리게 읽는다" 원문이 이 티켓이 고친 줄이었다. 원문을 새 줄로 맞추고 그 변이가 빨강인 것을 다시 봤다.

### 보안 축(내장 `/security-review`)

범위는 커밋 직전의 스테이징한 diff(`6ade61f5` 기준, PNG 제외)다. 새 HIGH·MEDIUM 취약점 0건. 코드를 읽어 판정했다. 판정을 거는 세 길 모두 서버가 `llm_export_allowed` 를 보고 작업자가 요청 전에 다시 본다. 커밋 `23ba3806` 이 그 diff를 그대로 담아, 커밋 뒤에 다시 돌리지 않았다.

## PR 첫 CI

PR 368, 머리 `203bd2f5`. claude-review는 지적 없음. CodeRabbit은 무료 리뷰 한도에 걸려 리뷰하지 않았다. `python` 과 `visual` 이 시험 하나씩으로 빨갰고 결과를 모으는 `verify` 가 따라 빨갰다.

- `python`: `tests/app/test_backup_worker.py` 의 `test_기한보다_오래_도는_백업도_끊긴_것으로_닫히지_않고_다_된다`(1개 실패, 10842개 통과). 부하에서만 빨간 시간 시험이라 일지에만 적는다. 이 PR은 파이썬을 바꾸지 않았다.
- `visual`: `backupscheduledialog--name-taken` 320 light 한 장(1개 실패, 961개 통과). 대기열 `story-rejection-same-frame-visual-flake` 의 4회차로 적었다.

## 회고

후보 열 개다. 승인 다섯(모두 열린 대기열 항목의 회차), 기각 셋, 일지에만 둘, 넘김은 없다. 이 세션에서 반영한 것은 없다. 만료할 대기열 항목은 없었다.

승인(사건, 간 자리):

1. 검사 2439초 뒤에야 변이 표가 실패했다 → `precommit-mutations-after-tests` 29회차.
2. `; echo` 를 이은 커밋이 실패를 끝 코드 0으로 알렸다 → `gate-masked-by-echo-chain` 12회차.
3. 결정(판정도 삭제를 막는다)이 바뀐 옛 말을 남겨 리뷰가 잡았다(`CLAUDE.md` 작업 규약 4를 어긴 사건) → `decision-word-residue-after-fix` 40회차.
4. 숨긴 확인 창과 옛 취소 알림이 되살아났다 → `dialog-reopen-shows-previous-opening-state` 5회차. `CODING_STANDARDS.md` 의 줄은 기능의 마지막 티켓 뒤 chore 배치가 더한다.
5. 사진 한 장이 CI에서만 달랐다 → `story-rejection-same-frame-visual-flake` 4회차.

기각: heredoc 40줄 초과와 하위 폴더 `cd` 는 있는 훅이 그 자리에서 막았다. 도구 호출 사이의 영어 문장 하나는 훅이 알렸다.

일지에만: 백업 작업자의 시간 시험 실패(사용자가 닫은 채 두기로 한 종류). 셀프로 잡은 부정확한 문장 둘(일정 시험 주석의 "(이 시험의 값)", 보안 리뷰 절의 첫 문장).

## 다음

1. 이 PR을 병합하면 eval-screen 25(LLM이 찾은 빠진 정답 후보를 읽고 기대 근거에 추가한다)의 `Blocked by` 인 24가 `done` 이다. 26(둘째 브라우저 장면과 기능 단락)은 25 뒤다. 도는 세션이 있는지는 여는 세션이 `next-session` 의 `cloud.md` 대로 확인한다.

이어받을 것:

- 25: 요약 탭의 판정 숫자(`EvaluationSummary.tsx` 의 `Judged`) 옆에 후보의 수가 아직 없고, "빠진 정답 후보" 탭도 없다.
- doc-permission이 공개 범위를 지으면 판정 확인 창(`EvaluationJudgeDialog.tsx`)에 그룹 경고를 더하는 것은 그 기능의 일이다.
