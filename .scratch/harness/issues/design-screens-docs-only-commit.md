# design-screens-docs-only-commit: 화면 그림만 옮긴 커밋은 pre-commit이 전체 pytest 대신 문서를 읽는 시험만 돈다

**What to build:** 문서만 바꾼 커밋은 검사 러너(`tools/run_checks.py`)가 pytest를 문서 시험 여섯으로 좁힌다(티켓 `.scratch/harness/issues/docs-only-commit-narrow-pytest.md`). 그런데 명세 전에 그려 `.scratch/<기능>/design/`에 옮긴 화면 그림(`.dc.html`)은 문서 목록에 없어, 화면과 문서만 담은 커밋도 전체 pytest를 돌고 시험용 PostgreSQL이 필요하다. 이 티켓은 그 화면 그림을 문서로 센다. 게이트를 좁히는 일이라 사용자에게 물었고, 사용자가 2026-12-23에 그렇게 하라고 답했다.

**지금 걸리는 시간.** 화면과 문서만 담은 커밋의 pre-commit에서 pytest가 걸린 시간이다. 일지가 적은 값이고 이 티켓이 다시 재지 않았다. 코드를 함께 바꾼 admin 화면 커밋은 뺐다.

| 커밋 | pytest | 일지(`docs/journal/`) |
|---|---|---|
| backup-upgrade 화면(`b40900f`) | 744.7초 | `2026-12-07-1040-backup-upgrade-screens.md` |
| diag-bundle 화면(`f3ab7a3`) | 1130.3초 | `2026-12-13-1159-diag-bundle-screens.md` |
| group-kb 화면 | 1210초 | `2026-12-13-1713-group-kb-screens.md` |
| doc-freshness 화면(`24584543`) | 1135.7초 | `2026-12-23-0552-doc-freshness-screens.md` |

doc-freshness 화면은 그 앞의 첫 시도가 2171초를 돌고 실패했다. 실패 여덟의 마지막 예외가 모두 HTTP `ReadTimeout`이었다(같은 일지).

**더하는 범위.** `.scratch/<기능>/design/` 아래의 `.dc.html`만이다. 그 폴더의 `.md`와 `canvas.json`은 이미 문서다. 다른 `.html`, 그 폴더의 `.js`, 기능 이름이 없는 `.scratch/design/`, `docs/`와 `web/` 아래의 `.dc.html`은 지금처럼 전체 pytest로 간다.

**실제 커밋에 대 본 것.** 위 넷을 `dev`에 병합한 커밋(`344a0d7f`, `1a990a73`, `c8019d57`, `80f6c81d`)이 바꾼 파일은 고친 `is_doc_path`에서 모두 문서다. 커밋을 기다리던 eval-screen 화면의 파일 70개도 모두 문서다(2026-12-23에 `git diff-tree --no-commit-id --name-only -r -z <커밋>`과 `git diff --cached --name-only -z`가 낸 경로를 `is_doc_path`에 넣어 손으로 봤다. 커밋으로 돌려 본 것은 아니다).

**좁혀도 되는 까닭.** 이 저장소의 화면 그림을 여는 시험으로 찾은 것은 하나다. `tests/tools/test_check_line_separators.py`의 `test_이_저장소의_추적_파일에_날것_줄_구분_문자가_없다`가 추적 파일을 모두 읽고, 화면 그림 156개(`63d3c2e8`에서 센 수)도 그 안에 든다. pre-commit의 `check-line-separators` 훅이 스테이징한 텍스트 파일에 같은 판정을 하고, 화면 그림 156개는 모두 그 훅의 대상(`types: [text]`)이다(`identify`를 불러 손으로 봤다). 그래서 보통의 커밋에서는 이 시험이 빠져도 바뀐 그림이 판정을 받는다. 다른 브랜치를 합치는 커밋은 다르다. pre-commit은 병합 중이면 충돌한 파일과 두 부모 모두와 다른 파일만 훅에 넘겨(`pre_commit/commands/run.py`와 `git.py`의 코드를 읽었다. 병합으로 돌려 보지는 않았다), 그대로 들어온 화면 그림은 훅이 보지 않는다. 그 그림은 원래 커밋에서 판정을 받았고, 받지 않았더라도 CI의 전체 pytest가 본다. `tests/tools/test_hook_ui_design.py`는 경로 글자만 넣어 보고, `tests/tools/test_check_ticket.py`는 임시 저장소에 가짜 파일을 쓴다. 시험이 부르는 도구 가운데 추적 파일의 목록을 얻어 훑는 나머지(인용, 표, 노트, 변이 표 검사)는 `.html`의 내용을 읽지 않는다(코드를 읽었다).

찾은 방법은 `tests/`와 `tools/`를 grep한 것이다. 앞 티켓처럼 파일을 연 경로를 기록하는 감사는 돌리지 않았다. 찾지 못한 시험이 더 있으면 CI의 `python` 잡이 전체 pytest를 그대로 돌아 PR에서 빨개진다.

**ADR을 쓰지 않는 까닭.** 앞 티켓과 같다. 이 결정은 `tools/run_checks.py`의 독스트링에 있고, 헌법과 계약을 건드리지 않는다.

**대기열:** 없음

**Status:** done

- [x] 고치기 전에 실패하는 시험이 있다: `tests/tools/test_run_checks.py`의 `test_문서_범위_안의_경로는_문서다`와 `test_스테이징한_경로가_전부_문서일_때만_문서만_바꾼_커밋이다`가 화면 그림의 경로로 빨갛다
- [x] 화면 그림만 든 커밋과 화면 그림에 `.md`를 섞은 커밋은 문서만 바꾼 커밋이고, 코드가 하나라도 섞이면 아니다(시험이 본다)
- [x] 위 "더하는 범위" 밖의 경로는 문서가 아니다(시험이 경우마다 본다)
- [x] `tools/run_checks.py`의 독스트링과 `next-session`의 Docker 갈래가 새 범위와 맞고, 같은 스킬 결정표의 "화면 디자인" 줄에서 "Docker가 켜진 로컬"이라는 조건이 빠진다(그 조건의 까닭이 화면 파일이 문서가 아니라는 것이었다. 티켓 `ui-design-skill-port`의 `## Comments`)
- [x] 검증 명령이 초록이다(테스트, 린트, 포맷 검사, 타입체크, import 경계. 테스트와 전체 타입체크는 커밋의 pre-commit이 갈음한다)
- [x] 일지가 있고 셀프 리뷰 결과를 담는다

## Comments

- 화면만 옮긴 실제 커밋으로 보는 일은 이 변경을 품은 브랜치의 첫 화면 커밋에서 한다. 검사 러너는 워크트리마다 제 사본으로 돌아, 이 PR이 병합된 뒤에도 `origin/dev`를 합치지 않은 워크트리의 화면 커밋은 전체 pytest를 돌고 PostgreSQL이 필요하다. 이 PR의 커밋은 코드를 바꾸므로 전체 pytest를 돈다.
