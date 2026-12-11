# chore mutate-check-new-table-markers: 이름 없는 `--check`가 새 표의 표지 품질도 본다 · 2026-12-11

대기열 항목 `mutate-check-new-table-marker-quality`(18회차)를 harness 티켓 `.scratch/harness/issues/mutate-check-new-table-markers.md`로 쓰고 같은 세션에서 구현했다. 브랜치는 `chore/mutate-check-new-table-markers`(기준 `origin/dev`, `71c703a`), 작업은 같은 이름의 워크트리에서 했다. 모델은 Sonnet 5.5 / high이다. 준비, 한 일, 확인한 것, 셀프 리뷰, 다음을 차례로 둔다.

## 준비

- `tools/mutate.py` 코드를 읽었다(손으로 본 것, 프로브 없음). 이름·번호·`--since` 없이 돌린 `--check`는 `main`이 `_check_files`로 보내고, 거기서는 `check`가 원문만 보았다. 표지의 메아리와 품질은 고른 `--check`(`check_picked`)와 `--staged`의 새 변이(`_fresh`)에만 걸렸다.
- 새 변이를 가리는 판정은 이미 있었다. `--since`가 쓰는 `changed_since(path, spec, ref)`가 ref 커밋에 있던 같은 표와 견주어 새로 더했거나 달라진 변이를 낸다(표가 없으면 모두). 이 티켓은 그 ref를 기준 브랜치로 잡아 그대로 재사용했다.
- 티켓 `이번에 바꾸지 않는 것`에 기준 ref 규칙을 한 함수로 모으는 일을 넣었는데, 이 저장소에 그 규칙을 이미 한 곳에 모은 모듈 `tools/base_rule.py`가 있는 것을 몰랐다(셀프 리뷰 두 축이 함께 잡았다. 아래).

## 한 일

- `tools/mutate.py`: `_judge_base`(베이스 정하기: `tools/base_rule.py`의 `current_branch`·`base_ref`·`has_ref`를 불러 `hotfix/*`는 `origin/main`, 그 밖은 `origin/dev`의 추적 ref가 있으면 그것, 없으면 `origin/main`), `_new_since_base`(가리지 못하면 까닭 글), `_check_table`(표 하나의 원문 확인과 새 변이의 메아리·품질 확인), `_check_files`(표마다 `_check_table`을 부르고 줄마다 경로를 붙인다)를 더했다. 줄은 `표지 점검: 베이스 <ref> 에 없던 변이 N 개의 표지(메아리, 품질)도 봤다`, `표지 점검: 베이스 <ref> 와 같아 새 변이가 없다`, 못 가렸을 때 `표지 점검 못 함: <까닭>. 표지의 품질은 보지 않았다. 이름·번호·--since 로 고르면 본다`다. 종료 코드는 원문 확인의 것 그대로다. 모듈 독스트링의 사용 설명, 표지의 품질 절, 못 보는 것을 고쳤다.
- `tests/tools/test_mutate.py`: 새 표의 표지 넷(표지 없음, 단언 풀이 줄, 호출 한 토막, 메아리)이 2로 끝나는 시험, 옛 변이 소급 없음, 베이스와 같은 표, 핫픽스와 그 밖의 베이스(`origin/main`·`origin/dev`), `origin/dev` 없을 때 `origin/main`, 베이스 없음, 베이스의 표를 읽지 못함, 핫픽스인데 `origin/main` 없음, 떼어 낸 HEAD, 표 여럿, 이름을 바꿔 옮긴 옛 표, fetch 전의 옛 베이스(못 보는 것 둘), 고른 `--check`는 베이스 줄을 더하지 않음을 더했다. 훅으로 띄우는 기존 시험이 도구 파일만 임시 저장소에 복사해 새 import가 깨졌으므로 `tools/base_rule.py`도 복사하게 했다.
- `.scratch/harness/issues/mutate-check-new-table-markers.md`: 티켓. `.scratch/retro-queue/mutate-check-new-table-marker-quality.md`: 상태를 닫힘으로 바꿨다.

## 확인한 것

- 구현 전에 새 시험이 빨갛다는 것을 먼저 봤다(첫 시험이 `assert code == 2`에서 `0`으로 졌다. `uv run pytest tests/tools/test_mutate.py -k "베이스 or 새_표 …"`의 첫 실패에서 `-x`로 멈췄다).
- 이 저장소의 실제 표 셋에 이름 없이 `--check`를 쳐 `표지 점검: 베이스 origin/dev 와 같아 새 변이가 없다`와 `원문 확인 … 모두 원문이 한 번씩 있다`를 받고 종료 0이었다(`backup_create`, `dashboard`, `extract_asks` 표, 손으로 봤다).
- 이 저장소 표 63개, 변이 1041개에 `_quality_problems`를 모두 걸어 문제 0을 손으로 봤고 `tomllib`로 읽어 센 표지 없는 빨강도 0이었다(커밋한 프로브는 없다. 스크래치 스크립트로 셌다).
- 셀프 리뷰 반영 뒤 `uv run pytest tests/tools/test_base_rule.py tests/tools/test_mutate.py`: 356개 중 355개 통과, 훅으로 띄우는 시험 하나가 새 import 때문에 졌고 고친 뒤 그 시험 하나가 통과했다. `uv run ruff check .`는 초록이다. 포맷·타입·경계와 전체 시험은 아래 커밋의 pre-commit이 갈음한다.
- 첫 커밋 시도의 pre-commit은 `pytest` 단계에서 졌다(손으로 읽은 로그, 2475초). 13개가 졌고 하나(`3.0159999998286366 < 2.9`)는 시간 단언, 나머지 열둘은 `httpx.ReadTimeout`이다. 모두 `tests/server`와 `tests/contract`의 서버 시험이고 이 변경이 닿는 `tools/mutate.py`와 그 시험을 부르지 않는다. 다른 검사(변이 표, 인용 대조의 경고 셋)는 통과했고 인용 경고는 일지의 따옴표를 떼어 고쳤다. 사용자가 부하 시간 시험 종류를 닫힌 채 두기로 했으므로(2026-11-15) 이 사례는 일지에만 적는다. 같은 커밋을 다시 시도했다.

## 셀프 리뷰

`/code-review`를 기준 `71c703a`로 돌렸다. 범위는 수정 파일 셋, 미추적 파일 둘(티켓, 일지), 커밋 없음이다. 표준 축 하드 위반 셋과 smell 다섯, 명세 축 Critical 하나와 틀려 보이는 것 하나, 낡은 문장 둘을 냈다.

- 고친 것
  - 두 축이 함께 짚은 Critical(표준 하드): `_base_candidates`가 `"hotfix/"` 리터럴로 기준을 갈라 `tests/tools/test_base_rule.py::test_이_저장소의_기준_규칙은_세_파일에만_있다`를 깼다(`mutate.py`가 네 번째 구현으로 잡혔다). 티켓의 수용 기준은 `test_mutate.py`만 돌려 이것을 못 봤다. `tools/base_rule.py`를 `sibling_overlap.py`처럼 불러 쓰게 바꾸고(`from tools import base_rule`, 스크립트로 부를 때 저장소 루트를 import 경로에 더한다) 자체 판정 함수를 지웠다. 티켓의 베이스 규칙 문장, `이번에 바꾸지 않는 것`, `고치는 곳`도 맞췄다.
  - 표준 축 Major 후보: 독스트링의 옛 표 3613 변이 … 1883 … 176이라 옛 표를 다시 돌릴 때마다 멈춘다는 이 저장소의 표에서 재현되지 않았다. 이 저장소는 표 63개 변이 1041개이고 같은 검사를 모두 지난다. 그 수는 agent-os에서 센 것을 옮겨 온 것이라, 독스트링에 agent-os의 수라고 출처를 적고 이 저장소의 지금 값(손으로 봤다)과 지금은 옛 표에 걸어도 멈추지 않지만 소급하지 않는 규칙은 그대로 둔다를 적었다.
  - 명세 축: `표지의 메아리` 절과 `_quality_problems` 독스트링의 "고른 `--check` 와 `--staged` 의 새 변이만"에 고르지 않은 `--check`를 더했다.
  - 명세 축(틀려 보이는 것)과 표준 축: 베이스의 표를 읽지 못했을 때 줄이 주지 않은 `--since origin/dev: …`를 말하고 권고가 두 번 나왔다. `_judge_base`가 `changed_since`의 오류를 받아 `베이스 <ref> 의 표를 지금의 도구로 읽지 못했다`로 바꿔 내고, 시험이 `--since origin/dev`가 출력에 없음을 단언한다.
  - 표준 축: 핫픽스와 그 밖의 베이스 시험이 종료 코드만 단언해 기대 줄을 더했다. 핫픽스인데 `origin/main`이 없는 갈래와 떼어 낸 HEAD 갈래를 시험으로 고정했다.
  - 표준 축 Nit·Minor: `_check_table`의 `set(base.fresh)`를 루프 밖으로 뺐다. 상수 이름을 `_UNCHECKED`로 바꿨다. 티켓 `고치는 곳`에 `_check_table`을 적었다.
- 남긴 것
  - `_check_table`이 `Spec(runner=…, mutation=kept)`를 직접 만드는 것(표준 축이 `select`로 대신할 수 있다고 했다)은 그대로 뒀다. `select`는 숫자만으로 된 이름을 표의 번호로 읽어, 이름이 숫자인 변이가 엉뚱하게 골라질 수 있다.
  - fetch 전의 옛 베이스 시험이 앞선 "새 변이만 본다" 시험과 코드 경로가 같다는 지적(표준 축 Minor)은 남겼다. 독스트링의 못 보는 것을 고정하는 시험이 하나는 있어야 해서 둔 것이고 로컬 추적 ref만 본다는 사실을 문서로 고정한다.
  - 이 저장소에서 이름 없는 `--check`가 새 표를 실제로 거부하는 길은 임시 저장소 시험만이다. 저장소의 실제 표를 베이스와 다르게 만들어 돌려 보지는 않았다.
- 다시 돌린 것: 위 `확인한 것`.

## PR 직전 리뷰

커밋(`b1d005a`)에 `origin/dev`(`928056e`, 두 하네스 PR)를 합친 뒤(`21c6b38`) `coderabbit-review`를 돌렸다. 합치기 뒤 `uv run python tools/plan_table.py --check`는 조용히 통과했고 `tests/test_plan_status.py`와 `tests/tools/test_mutate.py`, `tests/tools/test_base_rule.py` 369개가 통과했다(손으로 읽었다). 겹친 파일은 없었다.

- CLI 결과: `Seat: not assigned`(`Plan: Free`, CLI 0.7.5)였지만 리뷰는 끝까지 돌았고(`review_completed`) 지적은 0건이다. 보지 못한 몫은 없다고 보고했다.
- 서브에이전트가 직접 읽고 낸 것은 Minor 둘이고, 둘 다 코드를 열어 사실임을 확인했다.
  - 고친 것: `tests/tools/test_mutate.py`의 새 시험 독스트링이 옛 변이 3613개와 표지 없는 빨강 1883개를 출처 없이 적었다. 모듈 독스트링은 앞서 고쳤는데 같은 커밋이 더한 이 독스트링은 옛 문장을 그대로 옮겼다. `agent-os 에서 센`이라는 출처와 모듈 독스트링을 가리키는 말을 붙였다.
  - 고친 것: `_judge_base`가 `changed_since`의 모든 `SpecError`를 `표를 지금의 도구로 읽지 못했다`로 바꿨다. `_git`가 시간 초과와 `OSError`를 `SpecError`로 올리므로(`tools/mutate.py`의 `_git`), `git show`가 안 돌아도 까닭이 틀리게 나왔다. 표 파싱 실패만 하위 예외 `_OldTableError`로 가르고 `_judge_base`는 그것만 지금의 문구로 바꾸게 했다. 나머지는 올라가 `_new_since_base`가 원문 첫 줄을 까닭으로 낸다. `git show`만 실패시키는 시험을 더했다(`test_베이스의_표를_읽는_git_이_안_돌면_…`).
  - 남긴 것: 3762행 부근 옛 시험(앞 티켓 041의 것, 커밋 `9f1ee79`)의 독스트링이 같은 수를 출처 없이 적는다. 이 변경이 더한 것이 아니고 소급하지 않는 쪽이라 고치지 않았다. 그 시험을 고치는 변경이 있으면 같이 맞춘다.
- 다시 돌린 것: `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`(0 errors)와 `uv run pytest tests/tools/test_mutate.py tests/tools/test_base_rule.py`(종료 0)를 손으로 돌렸다.
- 다음 층(PR 봇)에 밀 새 문장: `_OldTableError`의 독스트링 `--since 커밋에 있던 표를 지금의 도구로 읽지 못했다. git 이 안 돌아서 난 오류와 가른다.`와 `_judge_base`의 주석 `git 이 안 돈 오류는 올려, 원문 까닭이 _new_since_base 로 나온다`, 시험 독스트링의 `agent-os 에서 센 옛 변이 3613개 …(독스트링의 표지의 품질 절. 이 저장소의 값도 거기 있다)`.

## PR 봇 회차

PR #185를 연 뒤 `@coderabbitai review`를 남기고 `tools/wait_ci.py 185`로 기다렸다. 검사 열 개(`e2e`, `eval-fast`, `eval-full`, `image`, `python`, `standalone`, `ticket`, `verify`, `visual`, `web`)와 `claude-review`가 모두 통과했다. `claude-review`는 지적 없음이었다(경계 축을 봤고 `_OldTableError`와 독스트링 수의 출처 구분을 읽었다고 적었다). CodeRabbit은 `Review rate limited`(무료 한도, 다음 리뷰는 약 38분 뒤)로 리뷰가 없다. 한도라 첫 회차로 세지 않고 다시 기다리지 않았다. 그 사유를 다음 지시문의 "이어받을 상태"에 옮긴다.

## 회고

후보 여덟, 승인 1, 기각 7, 넘김 0. 만료할 항목은 없었다(`uv run python tools/queue_open_rows.py`와 `--ref origin/dev`를 모두 돌렸고 "만료할 항목: (없음)"이 나왔다).

- 승인(고침, 이 세션에서 반영함): 다른 저장소에서 옮겨 온 독스트링의 수(옛 변이 3613개 가운데 표지 없는 빨강 1883개, 단언 풀이 줄 표지 176개)를 이 저장소의 표에서 재 보니 재현되지 않았다(표 63개 변이 1041개에서 둘 다 0, 손으로 봤다). 사건은 이 세션의 셀프 리뷰 표준 축이 그 문장을 "손으로 셌다"는 근거로 읽어 지금 저장소와 맞는지 대 본 것이고, 이 변경이 그 문장을 다시 단언하고 있었다. PR 직전 리뷰가 같은 수가 이 변경이 더한 시험 독스트링에도 출처 없이 있음을 찾아 그것도 고쳤다(같은 사건이라 회차를 더 세지 않는다). 고침이라 사건 하나로 반영한다. 반영한 자리는 `tools/mutate.py` 모듈 독스트링의 표지의 품질 절(agent-os에서 센 수라는 출처와 이 저장소의 값을 함께 적었다)과 티켓이다. 층은 문서의 사실 문장이라 검사로 옮길 수 없다(`docs/agents/issue-tracker.md`의 "쟀다고 적기 전에 출력에서 찾는다"가 이미 그 규칙이다).
- 기각(이미 있는 시험이 막은 것): 새로 쓴 `_base_candidates`가 `"hotfix/"` 리터럴로 기준 브랜치를 갈라 `tests/tools/test_base_rule.py`의 세 파일 시험을 깼다. 티켓의 수용 기준은 `test_mutate.py`만 지정해 이 시험을 보지 못했지만, 셀프 리뷰 두 축이 함께 잡았고 커밋의 pre-commit이 전체 시험으로 같은 시험을 돌린다.
- 기각(이미 있는 시험이 막은 것): 도구 파일만 임시 저장소에 복사해 훅으로 띄우는 기존 시험이 새 `import`(`tools/base_rule.py`)에 졌다. `tests/tools/test_mutate.py` 전체를 돌리자 바로 드러났다.
- 기각(이미 있는 가드가 막거나 알린 것): 워크트리 git 가드가 `-k` 식에 `git_commit` 낱말이 든 pytest 호출을 막았다(앞선 일지 `2026-11-21-1423-mutate-show-marker-candidates.md`에도 같은 꼴이 있다). 낱말을 바꾸어 한 번 다시 쳐 지나갔다. 파이프 뒤 종료 코드를 알리는 훅, 도구 호출 사이의 글이 한국어가 아니라는 훅, ruff 줄 길이(E501)를 알리는 훅이 각각 그 자리에서 알렸다.
- 기각(사건 없이 떠올린 것): 티켓을 쓸 때 기준 브랜치 규칙의 공유 모듈(`tools/base_rule.py`)을 먼저 찾도록 `.claude/rules/tools.md`에 길잡이를 더하는 안. 기존 시험이 네 번째 구현을 잡으므로 길잡이 없이도 리뷰 안에 걸리고, 사건은 한 번뿐이다.
- 기각(부하에서만 지는 전체 pytest): 위 첫 커밋 시도의 13개 실패다. 사용자가 부하 시간 시험 종류를 닫힌 채 두기로 했으므로(2026-11-15) 새 사례는 일지에만 적고 항목을 잇지 않는다.

## 다음

- 이 PR(#185)은 봇 회차를 마쳤고 `next-session merge.md`의 "워크트리에서 병합할 때"로 병합한다. 병합 뒤 남는 일은 이 티켓에 없다.
- 나란히 도는 나머지 티켓(`crlf-hook-bash-script-edits` 등)과 대상 파일이 겹치지 않았다. 대기열의 `mutate-check-new-table-marker-quality`는 닫았다.
- 이어받을 상태: CodeRabbit이 무료 한도로 이 PR을 리뷰하지 못했다. 리뷰 없이 병합했다는 것만 안다. 그 지적이 필요하면 한도가 풀린 뒤 병합된 변경을 다시 보게 한다.
- 앞 티켓(041)이 쓴 `tests/tools/test_mutate.py`의 옛 시험 독스트링(3762행 부근)이 옛 변이 수를 출처 없이 적는다. 그 시험을 고치는 변경이 있을 때 `agent-os 에서 센`을 붙인다.
