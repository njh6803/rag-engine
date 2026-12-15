# admin-release-test-log-race: 릴리스 정보 시험이 서버의 늦은 로그 줄에 흔들리지 않게 한다 · 2026-12-15

다른 세션(PR 196을 병합하려던 diag-bundle 구현 세션)이 `new session`으로 넘긴 일이다(Sonnet 5.5). PR 196은 이 시험 하나 때문에 필수 검사 `verify`가 빨갰고, 그 PR의 변경(compose, Dockerfile, settings)과 무관하므로 그 브랜치를 건드리지 않고 `origin/dev`(`117583c`)에서 따로 땄다. 티켓은 `.scratch/harness/issues/admin-release-test-log-race.md`, 브랜치는 `chore/admin-release-test-log-race`, 워크트리는 `relaxed-grothendieck-e892b9`다.

## 한 일

- 고친 곳은 시험 파일 하나다(`tests/server/test_admin_release.py`). 제품 코드는 그대로다. 응답을 받은 뒤 `--version`을 부르기 전에 `log_capture`(`tests/harness.py`의 `LogCapture`)로 `http_request` 이벤트 둘(로그인, 릴리스 조회)이 올 때까지 기다리고, 온 줄의 경로가 그 두 요청의 것인지 단언한다. `--version`의 출력에 대한 단언(`lines[0]`, `lines[1:]`)은 줄 하나도 바뀌지 않았다.
- 원인은 코드를 읽어 세운 해석이었고, 손으로 확인했다. `request_context.py`의 `finally`에서 로그 직전에 임시 지연을 넣었다가 `git checkout`으로 되돌렸다. 고치기 전 시험은 지연 0.005초에서 `명령의 첫 줄이 다르다`로 빨갰고 첫 줄이 `/api/v1/admin/release`의 `http_request` 줄이었다. 지연 없이는 여덟 번 모두 초록이라 CI에서 드물게만 난 것과 맞는다. 명령과 값은 티켓 `## Comments`에 있다.
- 열린 대기열 항목 `admin-release-test-log-line-race`(PR 195의 세션이 같은 시험의 같은 실패를 적었다)가 이 일이었다. 명세 축 리뷰가 알려서 티켓이 그 항목을 가리키게 하고 항목을 닫았다. 항목이 제안한 길(로그 줄을 거르기)과 달리 기다리는 길을 골랐다. 거르면 `--version`의 출력이 통째로 같다는 시험의 뜻이 느슨해지기 때문이다.

## 검사

- 고친 시험: 지연 0, 0.002, 0.005, 0.01, 0.02초에서 한 번씩 초록(단언을 더하기 전과 더한 뒤 모두), 지연 없이 시험 파일을 열 번 초록. 임시 지연은 두 번 넣었고 두 번 모두 되돌렸다(`git diff`에 `request_context.py`가 없다).
- 손으로 치는 검사: `ruff check .`, `ruff format --check .`, `pyright`, `lint-imports`는 첫 커밋 앞에서 초록이었다(단언을 더한 뒤의 값은 아래 커밋 단계에서 적는다).
- 첫 커밋 시도는 pre-commit의 전체 시험(24분 34초)에서 5개가 실패해 막혔다. 넷(`test_first_round_trip` 둘, `test_admin_dashboard`, `test_read_tools`)은 그 네 파일을 홀로 돌리자 초록이었다(2분 39초). 실패 출력이 25줄로 잘려 원인은 읽지 못했다. 다섯째 `tests/tools/test_check_line_separators.py::test_이_저장소의_추적_파일에_날것_줄_구분_문자가_없다`는 이 워크트리의 작업본 `.scratch/harness/probes/parse_runner_stall_deadline/stall_boot_race_out.txt`가 CRLF(인덱스는 LF, `git ls-files --eol`이 `i/lf w/crlf`)여서 났다. 작업본의 CR만 지우자(`sed -i 's/\r$//'`) 둘째 시도는 통과했다. 그 파일은 이 변경의 파일이 아니고 인덱스와 같아 커밋에 들지 않으며, `git status`가 낡은 상태 캐시 때문에 ` M`으로 남긴다.

- 리뷰 반영 커밋의 첫 시도(전체 시험 24분 17초)도 막혔다. 이번에는 앞서와 다른 넷이 빨갰다: `test_tool_errors`(`httpx.ReadTimeout`), `test_admin_source_folders`(`3.03 < 3.0`), `test_admin_pull_source_locking`(`9.03 < 7.5`), `test_serve_command`(`serve가 30초 안에 뜨지 않았다`). 모두 시간이나 기동을 재는 시험이고 이 변경의 파일과 닿지 않는다. 그 네 파일을 홀로 돌리자 39개가 모두 초록이었다(2분 31초). 앞선 시도와 겹치는 시험이 없어 이 변경이 원인이라는 증거는 없다. 부하 탓이라는 것은 출력(시간 값과 `ReadTimeout`)에서 읽은 해석이고, 그 시각의 부하는 재지 않았다.

## 셀프 리뷰

범위: base `117583c`, 변경 파일 3개(시험, 티켓, 일지 머리), 커밋 1개(`b15d2f6`), 미추적 0개. 표준 축은 sonnet·high, 명세 축은 이 세션의 모델이다.

### 명세 축 보고

- 티켓 `**대기열:** 없음`이 틀렸다. 같은 문제를 적은 열린 항목이 있다. 판정: 맞다, 고쳤다. 티켓이 항목을 가리키고, 항목을 닫는 수용 기준을 더하고, 항목의 상태를 닫음으로 바꿨다. 항목이 제안한 길과 다른 이유도 `## Comments`에 적었다.
- 시험의 "요청은 둘뿐" 주장에 반례가 없다. 근거를 "시험 코드를 읽은 것"이라고만 적은 것은 읽은 범위(로그인 도우미, 서버 기동 픽스처, 요청 문맥 미들웨어)가 더 넓다는 사소한 지적. 판정: 맞다, 읽은 파일과 커밋을 적어 고쳤다.
- 작업 트리의 `stall_boot_race_out.txt` 수정은 이 변경과 무관하다. 판정: 맞다, 커밋에 없다(위 검사 절).
- 일지 본문이 빈 것은 뒤 단계라서 내지 않는다고 미리 알렸고 지금 채웠다.

### 표준 축 보고(하드 위반 없음)

- 냄새(Minor): `log_capture.events("http_request", count=2)`는 개수만 세므로 앞에 요청이 늘면 앞선 요청의 줄이 모자란 몫을 채워 조용히 빈다. 같은 함정을 `test_admin_search.py`의 `_wait_for_request_lines` 주석이 적어 둔다. 판정: 맞다, 고쳤다. 온 줄의 경로가 `{로그인 경로, 릴리스 경로}`인지 단언해, 어긋나면 조용히 비지 않고 소리 내어 실패한다. 단언을 더한 뒤 같은 지연 다섯 값에서 다시 초록을 봤다.
- 근거 문장 넷(Minor). 판정: 모두 맞다, 고쳤다. 손으로 돌린 것에 명령을 붙였다(`TMP_DELAY=<초>`와 `uv run pytest …`). "로그 줄이 `--version`을 읽은 뒤에 도착해 초록"은 출력으로 본 것이 아니라 해석이라고 적었다. "7539개 통과에 1 실패"는 실행 번호(49354618127, PR 196은 49373911862)와 잡이 끝난 시각 18:12Z로 고쳤다. 전체 `pytest`는 pre-commit이 갈음한다고 적었다.
- 서버 로그 가운데 이 시험에 찍히는 것이 `http_request`뿐이라는 훑음은 표준 축이 `src/rag_engine/server`와 `app`의 `log_event`와 `logger.warning`을 grep해 봤다(정상 경로에는 없다). 티켓에는 "그 밖의 서버 로그는 실패할 때만 찍힌다"로 옮겼다.

고친 것 줄에서 PR 직전 리뷰에 밀 주장(새로 쓴 사실 문장 원문): ① "이 시험이 보낸 요청은 둘뿐이라 둘이 오면 응답 뒤에 늦게 찍히는 줄이 더 남지 않는다. 이것은 코드를 읽은 것이다(읽은 커밋 `117583c`)", ② "그 밖의 서버 로그(`request_failed` 등)는 실패할 때만 찍힌다", ③ "항목은 PR 195의 푸시 `bef51c6`에서 한 번 났다고 적고, 이 티켓이 본 `cf40271`의 실행과 합쳐 같은 시험이 두 번 빨갰다(둘 다 CI 출력을 읽은 것이다)".

## PR 직전 리뷰

`coderabbit-review` 서브에이전트가 CodeRabbit CLI(0.7.5, `Seat: not assigned`, 리뷰는 끝까지 돌았다)를 `--base origin/dev`로 돌렸다. 결과는 `review_completed`에 지적 0건이다. 밀어 달라고 넘긴 사실 문장 다섯(응답 뒤에 찍히는 줄은 `http_request` 하나뿐이고 기동과 `world` 준비에서는 안 찍힌다, `request_failed`는 예외 때만, `LOGIN_PATH`가 로그인 줄의 `path`와 같은 글자, `LogCapture.events`의 기다림과 실패, 집합 단언이 같은 경로 줄이 더 와도 맞는 것)는 모두 코드와 맞다고 보고했다(보고가 읽은 파일: `request_context.py`, `auth_api.py`, `app/login.py`, `admin_release_api.py`, `tests/conftest.py`, `tests/server/conftest.py`, `tests/harness.py`).

- [Minor, 선택] 시험에 요청을 더하면 `count=2`도 같이 올려야 한다는 것을 주석이 말하지 않는다. 판정: 보류, 더하지 않는다. 시험 주석이 이미 "개수만 세면 앞선 요청의 줄이 모자란 몫을 채우므로 온 줄이 그 두 요청의 것인지도 본다"고 적고, 요청이 늘어 개수가 모자라면 경로 집합 단언이 소리 내어 실패한다. 조용히 어긋나는 길이 아니다.
- 작업 트리의 `stall_boot_race_out.txt` 수정 표시는 위 검사 절의 줄 끝 상태 캐시다. 커밋에 없다.

## 회고

낸 후보 넷, 판정은 승인 0, 기각 4, 넘김 0이다. 승인한 것이 없어 대기열에 더한 항목과 만료한 항목도 없다(`uv run python tools/queue_open_rows.py`의 "만료할 항목"이 없음).

- **티켓의 `대기열` 줄을 항목 찾기 없이 `없음`으로 쓴 일.** 판정: 기각. 명세 축 리뷰가 잡았고 리뷰가 잡도록 둔 기준이라 회차로 세지 않는다(retro 4단계). 검사로 옮길 길도 없어 보인다(열린 항목과 이 티켓의 일이 같은지는 글자로 가려지지 않는다).
- **커밋 제목이 72자를 넘어 훅이 두 번 막은 일.** 판정: 기각. 이미 있는 훅이 시험이 도는 앞에서 막았고 비용이 없었다.
- **추적 파일의 작업본 CRLF가 전체 시험의 한 줄을 빨갛게 해 첫 커밋 시도 24분이 날아간 일.** 판정: 기각. 이미 있는 검사(`test_check_line_separators`)가 잡았다. 이 워크트리의 작업본만 CRLF가 된 까닭(`.gitattributes`의 `eol=lf`인데 `w/crlf`)은 가리지 못했고 같은 일이 다른 체크아웃에서 난 기록도 못 찾았다. 사건은 한 번이라 처방을 정하지 않았다. 다시 나면 원인부터 가린다.
- **부하에서 전체 시험의 넷이 빨갛고 홀로 초록인 일.** 판정: 기각. 부하 시간 시험의 종류는 닫힌 채 두고 새 사례는 일지에만 적는다는 결정이 있다(저장소 밖 메모 `project-load-time-test-class-left-closed`, 사용자가 2026-11-15에 정했다). 이 사례의 실패 출력은 잘려 읽지 못했다.

## 다음

- 이 PR을 열어 병합한다(base `dev`, 제목 `fix:`로 시작, 느낌표 없음). 병합 뒤 PR 196(`feature/01-diag-volume-and-settings`)과 PR 195는 `origin/dev`를 합치면 이 시험이 초록이 된다. 그 PR들을 끌어올리는 일은 PR 196을 연 세션의 몫이다.
- 다음에 이 저장소에서 같은 모양(응답 뒤에 찍히는 서버 로그와 같은 프로세스의 stdout 읽기)을 짓는 시험은 `log_capture`로 로그를 먼저 기다린다.