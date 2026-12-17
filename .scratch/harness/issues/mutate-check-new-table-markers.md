# mutate-check-new-table-markers: `tools/mutate.py`의 이름 없는 `--check`가 베이스에 없던 새 표와 새 변이의 표지 품질도 보게 한다

**What to build:** 변이 표의 표지는 시험의 실제 실패 출력에 있어야 하고, 단언을 풀어 쓴 줄(`assert 1 == 2`)이나 호출 한 토막이면 안 된다. 이 품질은 지금 두 자리에서만 본다. 이름·번호·`--since`로 고른 `--check`와 커밋의 `--staged`다. 새 표를 쓴 세션이 흔히 치는 이름 없는 `--check <표>`(또는 여러 표)는 원문이 한 번씩 있는지만 보고 "모두 원문이 한 번씩 있다"를 내서, 세션은 표지가 괜찮다고 읽고 커밋한다. 그러면 `--staged`가 커밋 때 표지를 거부하고, 그 거부는 pre-commit의 긴 검사를 돈 뒤에 온다(대기열 항목의 12~18회차. 단언 풀이 줄 표지는 `assert 2 == 1`, `assert 500 == 409` 꼴이었다). 이 티켓은 이름 없는 `--check`가 그 표를 **베이스에 없던 변이**로 가려 그 변이에만 표지의 메아리와 품질을 보게 한다.

**어떻게.**
- 베이스는 기준 브랜치다. 규칙은 `tools/base_rule.py`의 `base_ref`가 정한다(브랜치 이름이 `hotfix/`로 시작하면 `origin/main`, 그 밖에는 `origin/dev`의 추적 ref가 있으면 그것, 없으면 `origin/main`. 분리 HEAD는 핫픽스가 아니다). 이 규칙을 `tools/mutate.py`에 따로 쓰면 `tests/tools/test_base_rule.py`의 세 파일 시험이 네 번째 구현으로 잡는다. 베이스에 그 표가 없으면 모든 변이가 새것이고, 있으면 `changed_since`(`--since`가 쓰는 판정)가 가린 달라진 변이다.
- 이름 없는 `--check`가 표마다 지금의 원문 확인(표 전체)에 더해, 새 변이에만 `_echo_problems`와 `_quality_problems`를 건다. 표 전체에 걸지 않는다. 옛 변이를 소급하지 않는다는 독스트링의 규칙은 그대로 지킨다(그 까닭으로 든 옛 변이 3613개 가운데 표지 없는 빨강 1883개, 단언 풀이 줄 표지 176개는 agent-os에서 센 수다. 이 저장소의 표 63개 변이 1041개는 같은 품질 검사를 모두 지나 지금은 옛 표에 걸어도 멈추지 않는다. 독스트링은 두 사실을 함께 적는다).
- 베이스를 찾지 못하면(`origin/dev`도 `origin/main`도 없거나, git 저장소 밖이거나, 베이스의 표를 지금의 도구로 읽지 못하면) 지금처럼 원문만 본다. 그때는 표지 품질을 보지 않았다는 것을 한 줄로 알린다(막지 않는다). 말없이 건너뛰면 "모두 원문이 한 번씩 있다"가 표지까지 괜찮다는 말로 읽히는 것이 이 일의 시작이었다.
- 새 변이를 봤으면 그 수와 베이스를 한 줄로 알린다(막지 않는다).
- 이름·번호·`--since`로 고른 `--check`, `--staged`, 변이를 돌리는 실행은 달라지지 않는다.

**고치는 곳.** `tools/mutate.py`(`tools/base_rule.py`를 불러 베이스를 정하는 `_judge_base`(베이스의 표를 읽지 못한 것만 하위 예외 `_OldTableError`로 가른다), 표마다 새 변이를 가려 검사를 더하는 `_check_table`과 그것을 부르는 `_check_files`, 모듈 독스트링의 사용 설명과 표지의 품질 절과 못 보는 것), `tests/tools/test_mutate.py`.

**이번에 바꾸지 않는 것.**
- 변이를 돌리는 실행에 품질 검사를 거는 것. 옛 표를 다시 돌릴 때마다 멈춘다.
- 이름 없는 `--check`의 종료 코드 체계(문제가 있으면 2, 없으면 0).
- 훅 순서(`precommit-mutations-after-tests`). 이 티켓은 거부가 `--check` 단계에서 일찍 드러나게 할 뿐이다.
- `tools/base_rule.py`의 기준 규칙을 고치거나 다른 도구(`tools/hook_push_behind_main.py`, `tools/check_ticket.py`)와 합치는 일. 이 도구는 그 모듈을 불러 쓰기만 한다.

**못 보는 것(독스트링에 적는다).**
- 베이스에 없던 표는 이름이 바뀌어 옮긴 옛 표도 새 표로 읽는다(`--staged`가 `--no-renames`로 보는 것과 같다). 옛 표를 옮기면서 이 검사가 모든 옛 변이의 표지를 거부할 수 있다.
- 베이스는 이 클론의 `origin/dev` 추적 ref다. `git fetch origin` 전이면 옛 베이스와 견주어, 그 사이 dev에 들어온 변이를 새것으로 읽을 수 있다.

**대기열:** mutate-check-new-table-marker-quality

**Status:** done

- [x] 베이스(`origin/dev`)에 없던 새 표를 이름 없이 `--check`하면 표지 없는 빨강, 단언 풀이 줄 표지, 호출 한 토막 표지, 시험 원문에 글자 그대로 있는 표지를 알리고 2로 끝난다
- [x] 베이스에 있는 표에 변이를 더하거나 고치면 그 변이의 표지만 보고, 베이스와 같은 옛 변이는 표지가 나빠도 알리지 않는다(소급하지 않는다)
- [x] 브랜치가 `hotfix/…`이면 베이스는 `origin/main`이고, `origin/dev`가 없으면 `origin/main`이다
- [x] 베이스를 찾지 못하거나 베이스의 표를 읽지 못하면 원문만 보고 표지 품질을 보지 않았다는 줄을 내며 종료 코드는 원문 확인의 것 그대로다
- [x] 표 여럿을 주면 표마다 따로 가리고 줄마다 표의 경로가 붙는다
- [x] 이름·번호·`--since`로 고른 `--check`와 변이를 돌리는 실행의 동작이 달라지지 않는다(기존 시험이 그대로 초록이다)
- [x] 모듈 독스트링에 사용 설명, 표지의 품질 절, 못 보는 것(이름이 바뀐 옛 표, 로컬 추적 ref)이 적히고 못 보는 것마다 시험 하나가 고정한다
- [x] `uv run pytest tests/tools/test_mutate.py`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`, `uv run lint-imports`가 초록이다
- [x] 대기열 항목 `mutate-check-new-table-marker-quality`의 상태가 닫힘으로 바뀌고 이 티켓 경로가 적힌다
- [x] 일지가 있고 이 PR의 셀프 리뷰 결과를 담는다
- [x] 회고 반영: `tools/mutate.py` 독스트링의 옛 표 수를 agent-os에서 센 수라고 밝히고 이 저장소의 값을 적었다, 일지 docs/journal/2026-12-11-1032-mutate-check-new-table-markers.md
