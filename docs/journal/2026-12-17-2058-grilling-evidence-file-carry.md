# chore grilling-evidence-file-carry: 조사 보고를 옮길 때 파일과 행을 함께 옮기라는 문장 · 2026-12-17

대기열 항목 `evidence-file-dropped-when-transcribing-report`를 harness 티켓 `.scratch/harness/issues/grilling-evidence-file-carry.md`로 쓰고 같은 세션에서 반영했다. 브랜치는 `chore/grilling-evidence-file-carry`(기준 `origin/dev`, `28eb3c6`)이고 같은 이름의 워크트리에서 했다. 모델은 Sonnet 5.5 / high이다. 준비, 한 일, 확인한 것, 셀프 리뷰, 다음을 차례로 둔다.

## 준비

- 대기열 항목과 `.claude/skills/grilling/SKILL.md` 23행의 사실 찾기 문단을 읽었다(손으로 본 것, 프로브 없음). 항목은 그 문단에 한 줄을 더하라고 했고 검사로는 두지 않는다고 적었다.
- 티켓 서식은 `docs/agents/issue-tracker.md`의 harness 티켓 절(머리, What to build, 대기열, Status, 수용 기준)과 직전 harness 티켓 `.scratch/harness/issues/mutate-check-new-table-markers.md`를 따랐다.
- 기준 브랜치 겹침은 `uv run python tools/sibling_overlap.py`가 번호 겹침 없음, 함께 고친 파일 없음으로 끝났다(종료 0, 손으로 봤다).

## 한 일

- `.claude/skills/grilling/SKILL.md`: 사실 찾기 문단 끝에 보고를 옮길 때의 규칙을 더했다. 사실마다 붙어 온 파일과 행을 함께 옮기고(코드를 읽은 사실이면 읽은 커밋, 설치한 라이브러리 소스면 설치한 버전, 명세는 본문이 아니라 Further Notes), 이 세션이 직접 연 파일은 읽었다고 적고 파일과 커밋을 붙이고, 압축으로 옮길 파일이 없으면 `tools/extract_asks.py agents`나 서브에이전트에게 다시 묻기와 어림 표기로 닫는다. 머리 주석에 이 문단을 더했다는 문장을 붙였다(센티널 `프로젝트 사본`은 그대로).
- `.scratch/harness/issues/grilling-evidence-file-carry.md`: 티켓. `.scratch/retro-queue/evidence-file-dropped-when-transcribing-report.md`: 상태를 닫힘으로 바꿨다.

## 확인한 것

- `uv run python tools/check_instructions.py`가 종료 0이다(손으로 돌렸다).
- `uv run pytest tests/tools/test_check_instructions.py tests/test_plan_status.py`가 171개 통과했다(손으로 돌렸다, 리뷰 반영 전의 첫 문장으로 돌린 결과다. 반영 뒤에는 `check_instructions`를 다시 돌린다).
- `git grep --untracked -n -F '파일과 행'`(일지와 대기열 제외)에 남은 것은 새 문장과 티켓, 뜻이 다른 `.github/workflows/claude-code-review.yml` 80행뿐이다. 이 변경은 추가라 옛 말 잔존은 없다.

## 셀프 리뷰

`/code-review`를 기준 `28eb3c6`으로 돌렸다. 범위는 수정 파일 둘, 미추적 파일 둘(티켓, 일지는 리뷰 시점에 머리뿐), 커밋 없음이다. 표준 축은 하드 위반 0, 판단 항목 여섯을 냈고 명세 축은 빠진 것 셋, 틀려 보이는 것 셋, 범위 넘침 0을 냈다.

- 고친 것
  - 새 문장이 "그렇다고 적고"라고 가리키는 말이 흐렸다(표준 축 4). "이 세션이 읽었다고 적고"로 바꿨다.
  - 읽은 커밋이 직접 연 파일에는 빠졌고 설치한 라이브러리 소스는 커밋이 없어 틀린 말이 되었다(표준 축 2, 명세 축 c1). 둘 다 "읽은 커밋(라이브러리 소스면 설치한 버전)"으로 맞췄다. 근거는 `docs/agents/issue-tracker.md` 31행의 "설치한 라이브러리의 소스는 설치한 버전이 그 버전이다"이다.
  - 명세로 옮기면 본문에 구현 파일을 적게 되어 `to-spec`과 부딪힌다(표준 축 3, 명세 축 c2). "명세는 본문이 아니라 Further Notes에 모은다"를 괄호로 더했다.
  - 압축으로 보고가 요약되어 옮길 파일이 없는 갈래에 할 일이 없었다(표준 축 1, 명세 축 a2·a3). `tools/extract_asks.py agents`로 되살리거나 서브에이전트에게 다시 묻고, 파일을 다시 열고, 그러지 못하면 어림이라고 적는다고 적었다. `tools/extract_asks.py agents`는 같은 스킬 17행이 이미 가리키는 길이다.
  - 인용이 `issue-tracker.md` 31행의 "코드를 읽었다"만 적지 않는다와 낱말이 달랐다(표준 축 5, 명세 축 a1). 원문 낱말로 맞췄다.
  - 티켓과 머리 주석이 "한 줄"이라 했지만 실제는 몇 문장이라 "문장들"로 맞췄다(명세 축 b). 티켓의 "더하는 문장의 뜻"도 고친 문장에 맞췄다.
- 남긴 것
  - 같은 규칙이 `issue-tracker.md` 31행, `to-spec` 65행, 이 문장에 있다는 중복(표준 축 5, 표준 축 판단 항목). 옮기는 순간에 읽히는 자리가 달라 의도된 반복이고, 규칙의 원천은 앞 문장이 가리키는 절 하나다.
  - 문장이 사실 찾기 문단에 있고 옮기는 자리인 17행 "옮길 때"나 `grill-with-docs`에는 없다는 것(명세 축 c3). 대기열 항목의 "어디로"가 이 문단을 지정했고 티켓이 `grill-with-docs` 고침을 이번에 바꾸지 않는 것으로 두었다.
  - 파일이 아예 없는 사실(찾지 못했다는 부정 주장)의 꼴을 따로 두지 않았다(명세 축 a2). 새 문장의 "어림이라고 적는다"가 덮는다.
- 다시 돌린 것: `uv run python tools/check_instructions.py`(아래 확인에 적는다). 포맷, 타입, 경계, 전체 시험은 커밋의 pre-commit이 갈음한다.
- 다음 층에 밀 새 문장: 위 고친 것의 `SKILL.md` 새 문장 중 "라이브러리 소스면 설치한 버전", "`tools/extract_asks.py agents`로 그 보고를 되살리거나", "명세는 본문이 아니라 Further Notes에 모은다".

## PR 직전 리뷰

커밋 `6f0605bf`(기준 `origin/dev`는 이 브랜치의 조상이라 합칠 것 없음)에 `coderabbit-review`를 돌렸다. 문서만 바뀐 PR도 면제가 아니라서 돌렸다.

- CLI 결과: `Seat: not assigned`(`Plan: Free`, CLI 0.7.5)였지만 리뷰는 끝까지 돌았고(`review_completed`) 지적은 0건이다. 검토한 파일은 바뀐 파일 넷과 같다.
- 서브에이전트가 직접 읽고 대 본 것: 새 문장 셋(읽은 커밋과 설치한 버전, 명세는 Further Notes, `tools/extract_asks.py agents`)이 `docs/agents/issue-tracker.md` 31행, `.claude/skills/to-spec/SKILL.md` 65행, 같은 스킬 17행과 모순 없다. 일지가 인용한 줄 번호와 `uv run pytest tests/tools/test_check_instructions.py tests/test_plan_status.py`의 171개 통과도 서브에이전트가 다시 돌려 맞는다고 했다.
- 고친 것: 대기열 항목의 상태 줄이 "한 줄을 더했다"로 남아 있었다(Minor). 티켓과 머리 주석은 "문장들"로 고쳤는데 이 줄만 빠졌다. "문장들을 더했다"로 맞췄다.
- 남긴 것: 없다.
- 다음 층(PR 봇)에 밀 새 문장: 위 고친 문장 `닫힘 (…, grilling 스킬의 사실 찾기 문단 끝에 보고를 옮길 때 파일과 행을 함께 옮기라는 문장들을 더했다)`.

## PR 봇 회차

PR #217을 연 뒤 `@coderabbitai review`를 남기고 `tools/wait_ci.py 217`로 기다렸다. 검사 열셋(CodeRabbit, `claude-review`, `e2e`, `eval-fast`, `eval-full`, `image`, `python`, `standalone`, `ticket`, `title`, `verify`, `visual`, `web`)이 헤드 `0cbd52a`에서 모두 통과했다. CodeRabbit이 리뷰했고(`Finished`) 인라인 지적이 하나 있었다. `claude-review`는 지적 없음이었다(경계 축을 봤고 제목 접두와 계약 영향 "없음"을 맞다고 적었다. `gh api repos/njh6803/rag-engine/issues/217/comments`로 읽었다).

- 첫 회차의 Minor를 고쳤다(CodeRabbit, `.scratch/harness/issues/grilling-evidence-file-carry.md` 6행). 새 문장 "명세는 본문이 아니라 Further Notes에 모은다"가 `docs/agents/issue-tracker.md` 25행(프로브를 근거를 드는 자리에서 파일 이름으로 가린다)과 어긋났다. Further Notes로 모으는 규칙은 31행이 "코드를 읽은 근거"에만 건다. 스킬 23행과 티켓을 같은 범위로 줄였다. 두 줄을 열어 맞는 지적임을 확인했다(손으로 읽었다).
- 다음 층에 밀 새 문장: 스킬의 `명세에서 코드를 읽은 근거 파일은 본문이 아니라 Further Notes에 모으고, 프로브 파일은 근거를 드는 자리에서 파일 이름으로 가리킨다`.

## 회고

후보 일곱, 승인 0, 기각 7, 넘김 0. 만료할 항목은 없었다(`uv run python tools/queue_open_rows.py`가 "만료할 항목: (없음)"을 냈다. 워크트리라 `--ref origin/dev`로 한 번 더 돌리지 않았다. 만료로 닫을 항목이 없을 때는 두 출력을 견줄 일이 없기 때문이다).

- 기각(리뷰가 제 몫을 한 것): 새로 쓴 문장이 "그렇다고"처럼 가리키는 말이 흐리고, 라이브러리 소스에는 없는 커밋을 요구하고, 압축으로 보고가 사라진 갈래에 할 일이 없었다. 셀프 리뷰 두 축이 잡아 커밋 전에 고쳤다. 이 사건은 리뷰가 잡도록 둔 기준(`docs/agents/issue-tracker.md` 31행, `code-review`의 갈래 밟기)을 어긴 것이라 회차로 세지 않는다.
- 기각(이미 있는 훅이 그 자리에서 알린 것): 도구 호출 사이의 문장이 한국어가 아니라는 훅 알림이 세 번 떴다. 다음 문장부터 한국어로 썼다. 파이프 뒤의 종료 코드를 알리는 훅도 한 번 떴고 `PIPESTATUS`로 읽었다.
- 기각(이미 있는 앱 가드가 막은 것): 워크트리 git 가드가 `BASE=$(git merge-base …)` 꼴의 복합 명령을 거부했다. 명령을 쪼개 다시 쳐서 바로 지나갔다.
- 기각(알림이고 비용이 없는 것): 줄 끝 검사 훅이 주 체크아웃에 있던 추적하지 않는 로그 둘(`scratch_chk.log`, `scratch_mut.log`)을 "방금 돈 명령이 만들었을 수 있다"고 알렸다. 이 세션이 만든 파일이 아니고 훅 문구가 다른 프로젝트의 파일이면 무시하라고 이미 적었다.
- 기각(설계대로 동작한 것): `tidy-checkouts`의 `remove`가 지운 워크트리의 `.venv` 안 `.pyd` 하나를 파이썬 프로세스 둘이 올려 휴지통에 남겼다. 도구가 그 프로세스를 들어 보고하고 다음 `judge`가 다시 본다고 적은 그대로다.
- 기각(사건 없이 떠올린 것): 이 변경이 더한 문장이 옮기는 자리인 17행 "옮길 때"와 `grill-with-docs` 산출물 단계에는 없다는 명세 축의 지적을 새 규칙 후보로 올리는 안. 대기열 항목의 "어디로"가 이 문단을 지정했고 같은 어긋남이 다시 난 사건이 없다.
- 기각(외부 규칙): 중재 세션이 보낸 슬롯 안내. 이 PC의 무거운 실행 규칙이고 우리 저장소의 하네스 실수가 아니다. 지시대로 슬롯을 요청한 뒤 커밋한다.

## 다음

- 커밋과 PR, 병합은 `next-session merge.md`의 "워크트리에서 병합할 때"를 따른다. 무거운 실행(커밋의 전체 pre-commit)은 이 PC의 중재 세션 `커밋 실패 중재 처리`에 슬롯을 요청한 뒤 신호를 받고 한 번만 돌린다.
