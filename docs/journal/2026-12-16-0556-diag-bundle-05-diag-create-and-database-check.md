# diag-bundle 05: diag create 명령과 데이터베이스 연결 점검 · 2026-12-16

`diag-bundle` 티켓 묶음의 다섯째 티켓(`.scratch/diag-bundle/issues/05-diag-create-and-database-check.md`)을 `/implement`로 구현한 세션의 기록이다(Sonnet 5.5 / high). 브랜치는 `feature/05-diag-create-and-database-check`이고 작업은 같은 이름의 워크트리에서 했다. 일이 일어난 차례대로 절을 덧붙인다.

## 준비

- 주 체크아웃에서 시작해 지시문대로 `tidy-checkouts`를 먼저 돌고 `EnterWorktree`로 워크트리에 들어간 뒤 브랜치를 티켓 이름에 맞췄다. 04 일지 끝의 "다음" 절을 읽고 시작했다.
- 컨텍스트가 한 번 압축되어 중간부터는 요약을 이어받아 일했다.

## 한 일

- 도메인(`src/rag_engine/domain/diag_checks.py`): 점검 이름, 상태 넷(`ok`, `problem`, `unchecked`, `unused`), 결과 코드, 상태의 말, 점검의 화면 이름, 생성 전체의 한도(화면 20초, 명령 300초), 원인 문장을 만드는 `cause_sentence`를 한 자리에 두었다. `diag_bundles.py`에는 묶음 형식 번호 `DIAG_BUNDLE_FORMAT`과 UTC 시각 꼴을 만드는 `iso_utc`를 더했다.
- 유스케이스(`src/rag_engine/app/create_diag_bundle.py`): 점검마다 태스크로 돌리고 전체 한도에서 끊는다. 끝내지 못한 점검은 `timed_out`, 예외로 끝난 점검은 `internal_error`로 적고, 시작할 때 낡은 임시 파일을 치운 뒤 묶음을 쓴다. 서버의 생성 경로(12번 티켓)가 같은 함수를 부른다.
- 어댑터(`diag_create_command.py`, `diag_bundle_log.py`): 시작 문구, 점검마다 한 줄, 묶음 이름 한 줄(표준 출력)을 찍고 로그를 남긴다. `diag_manage_command.py`의 `_writable_folder`는 `writable_folder`로 공개했다.
- 입구(`main.py`): `diag create`를 더하고 끊기(Ctrl+C)를 잡아 1로 끝낸다.
- 문서: 헌법 `tech.md`의 관리 명령 줄과 `GLOSSARY.md`의 관리 명령 풀이에 `diag create`를 더하고 헌법 버전을 2.0.11에서 2.0.12(patch)로 올렸다. 업그레이드 원고 `diag-bundle-volume.md`에도 `diag create`를 더했다. 고치기 전에 `domain-modeling`을 불렀고 새 말은 더하지 않았다.
- 설계 결정(폴더 잠금을 더하지 않기, `details`의 빈 객체, 쓰기 실패의 고정 문장, 끊기의 의미)은 티켓의 `## Comments`에 적었다.

## 검증

- 시험은 구현보다 먼저 썼다(모듈이 없어 가져오기부터 빨갰다). 도메인 16개, 유스케이스 25개, 명령 19개다.
- 구현 뒤 빨강을 본 적 없는 시험은 변이 표 `.scratch/diag-bundle/probes/diag_create_mutations.toml`(변이 열네 개)로 확인했다. 처음 표는 시험 이름을 표지로 적어 도구가 거절했고(대기열 417), 실패 출력에서 표지를 다시 골랐다. 끊기를 다루는 변이는 `KeyboardInterrupt`가 pytest 밖으로 새면 빨강이 아닌 오류로 판정돼 잡은 뒤 0으로 끝내는 변이로 바꿨다. 마지막 전체 실행은 열네 개 모두 기대한 이유로 빨갰고 `--check`도 통과했다.
- 린트와 서식, `uv run pyright`(0 errors), `uv run lint-imports`(계약 둘 유지)는 초록이다.
- `uv run python tools/sibling_overlap.py`는 번호 겹침 없음이다. 형제 워크트리 `01-constitution-contract-version-exception`이 헌법 3.0.0을 쓰고 있어 병합 순서에 따라 `docs/constitution/README.md`와 `GLOSSARY.md`에서 글자 충돌이 날 수 있다.
- 전체 검사(`tools/run_checks.py`)는 모든 검사가 통과했다(pytest 953초).

## 셀프 리뷰

범위는 기준 SHA `596b4c5`(= `origin/dev`), 수정 8개, 미추적 9개, 커밋 0개다. 표준 축(sonnet·high)과 명세 축이 따로 봤다. 표준 축은 Critical과 Major가 없고 Minor 다섯, Nit 다섯을 냈다. 명세 축은 Major 하나(쓰는 도중에 끊는 갈래), Minor 셋을 냈다.

두 축이 모두 짚은 것:
- 쓰는 도중에 끊으면(`asyncio.to_thread`가 도는 동안의 SIGINT) 스레드가 끝까지 돌아 최종 이름의 묶음이 남는다. 둘 다 `asyncio.Runner`로 직접 재어 확인했다(1초짜리 쓰기를 0.3초에 끊었더니 `KeyboardInterrupt`는 1.0초에 올랐고 묶음이 남았다). 명세 "관리 명령"의 "최종 이름으로 바꾸기 전에 끊었으면 묶음을 남기지 않는다"와 어긋난다. 티켓 Comments 5번과 변이 표 머리 주석은 이 구간을 어림이라고만 적었고 어긋난다는 말이 없었다. 이 갈래는 시험도 없다(끊기 시험은 `run_in_selector_loop`를 가짜로 바꿔 `KeyboardInterrupt`를 던지는 것이다).
- 티켓 Comments 1번의 "컨테이너끼리 파일시스템 잠금을 나누지 못한다"는 잰 근거가 없다. 같은 호스트의 같은 볼륨이면 `flock`이 컨테이너 사이에서도 보일 수 있다. 잠금을 더하지 않는 이유는 명세가 겹치는 지우기를 용인한다는 한 가지로 선다.

표준 축만 낸 것:
- Minor: `_guarded`가 인자로 받은 목록에 `append`한다(`CODING_STANDARDS.md` "출력 인자를 쓰지 않는다"). `create_diag_bundle`의 `render`가 바깥 변수 `size_bytes`를 `nonlocal`로 바꾼다(같은 뜻, 이름이 겹쳐 여러 번 불리면 마지막 값만 남는다).
- Minor: `_timed_out_sentence`가 실제로 쓴 한도가 아니라 만든 길의 상수로 "N초"를 적는다(`total_limit=0.05`를 넣어도 "20초"). `cause_sentence`에 `ReachResult`의 칸을 풀어 넘기는 Data Clumps.
- Nit: `check_line`이 어댑터에 있는 Feature Envy, `interrupted()`와 `writable_folder`의 질의처럼 읽히는 이름, `_now()`의 네 번째 사본, `log_created(via=...)`가 이름의 `via`와 같은 값을 따로 받는 것, 새 테스트 `test_정상의_문장`과 `test_점검_하나의_칸`이 행동 명세 이름이 아닌 것.
- 주장 검증: Comments 6번이 로그 이벤트를 넷으로 닫아 적었으나 다섯째 `diag_partial_cleanup_failed`가 있다. `diag_bundle_log.py`가 "서로를 import하지 않는 형제라서 어댑터 층에 둔다"고 했는데 서버는 어댑터의 위 층이라 형제가 아니다.

명세 축만 낸 것:
- Minor: 쓰기가 실패하면 `DiagFolderError`가 올라와 `log_created`가 돌지 않으므로 점검별 상태 로그와 `diag_check_failed`가 사라진다.
- Minor: `cause_sentence`는 `OK`, `INTERNAL_ERROR`, `TIMED_OUT` 말고는 전부 데이터베이스 문장으로 떨어져, 새 코드를 더하고 문장을 빠뜨리면 엉뚱한 문장이 조용히 나온다.
- 범위 넘침으로 본 것: 끊김 안내문 `INTERRUPTED`와 `diag_partial_cleanup_failed` 이벤트(해롭지 않다고 봤다). `writable_folder` 공개와 `diag_bundle_log.py` 분리는 12번 티켓이 재사용하므로 정당하다고 봤다.
- 티켓 체크박스는 열일곱이 아니라 열넷이다(브리프의 수가 틀렸다). 열넷을 모두 대조했다.

고친 것:
- 쓰는 도중에 끊기는 갈래(두 축이 모두 짚은 Major): 포트 `DiagBundleFolder.write`에 선택 인자 `abandoned`(끊겼는지 묻는 함수)를 더했다. 유스케이스가 `asyncio.CancelledError`를 받으면 `threading.Event`를 세우고, 어댑터가 임시 파일을 열기 전과 최종 이름을 걸기 직전에 그 함수를 불러 참이면 임시 파일을 지우고 `DiagBundleAbandonedError`(`DiagFolderError`의 하위)로 그만둔다. 이름을 건 뒤에는 그만둘 수 없다. 시험은 유스케이스(쓰는 스레드를 붙잡아 두고 끊기, 끊기지 않으면 알리지 않기)와 어댑터(열기 전, 걸기 직전, 건 뒤)에 더했고, 변이 셋을 표에 더해(알림 빼기, 걸기 직전 확인 빼기, 열기 전 확인 빼기) 모두 기대한 이유로 빨개지는 것을 보았다. 변이 표 머리 주석과 티켓 Comments 5번, 명령과 유스케이스 독스트링을 코드에 맞췄다.
- `_guarded`의 출력 인자와 `render`의 `nonlocal`(표준 축 Minor 둘): `_guarded`는 `(결과, 실패 또는 None)`을 돌려주고, 크기는 쓴 이름의 시각으로 내용을 다시 지어 `len`으로 낸다(같은 입력에서 같은 바이트가 나오므로 이름이 겹쳐 시각이 늦춰진 경우도 맞다).
- `cause_sentence`의 마지막 갈래(명세 축 Minor): `DATABASE_UNREACHABLE`을 명시하고 끝에 `assert_never`를 두어, 결과 코드를 더하고 문장을 빠뜨리면 타입 검사가 걸린다.
- 티켓 Comments 1번의 잴 수 없는 문장(컨테이너끼리 파일시스템 잠금을 나누지 못한다)을 빼고 "재지 않았고 이 결정은 그 답에 기대지 않는다"로 고쳤다. 6번은 이벤트 다섯과 쓰지 못한 때 점검별 로그가 남지 않는 것을 적었다.
- `diag_bundle_log.py`의 "서로를 import하지 않는 형제" 문장을 서버 층이 어댑터 층을 import한다는 사실로 고쳤다.
- 시험 이름: `test_정상의_문장`을 `test_정상이면_정상입니다라고_쓴다`로 바꾸고, 생성자가 값을 담는지만 보던 `test_점검_하나의_칸`(도메인)은 지웠다(유스케이스 시험이 칸의 차례를 본다).

남긴 것과 이유:
- `_timed_out_sentence`가 실제 한도가 아니라 만든 길의 상수로 "N초"를 적는 것: 문장은 명세 "원인 문장"이 화면 20초와 명령 300초로 정한 것이고, `total_limit` 인자는 시험이 기다림을 줄이려는 자리다. 인자로 넣은 한도가 문장에 찍히면 시험 값(0.05초)이 사용자 문장에 새는 쪽이 더 나쁘다.
- `cause_sentence`에 `ReachResult`의 칸을 풀어 넘기는 Data Clumps: 도메인의 문장 표가 `ReachResult`(닿아 보는 포트의 결과 형식)에 기대지 않는 편이 낫다고 보고 두었다. 다른 점검이 늘면 그때 다시 본다. 판단 항목이다.
- 쓰기가 실패하면 점검별 로그가 남지 않는 것(명세 축 Minor): `diag_bundle_failed`는 남고, 점검 결과는 묶음이 없어 어디에도 실리지 않는다. 예외에 결과를 실어 나르려면 유스케이스의 오류 모양을 바꿔야 해서 12번 티켓이 서버 경로를 지을 때 함께 본다. Comments 6번에 적었다.
- Nit 셋(`check_line`을 도메인으로 옮기기, `interrupted()`와 `writable_folder`의 질의처럼 읽히는 이름, `_now()`의 네 번째 사본과 `log_created`의 `via` 인자): 이 티켓의 몫이 아니거나(`writable_folder`는 04에서 왔다, `_now()` 묶기는 백업 쪽 파일을 고친다) 판단 항목이라 회고 후보로 둔다.
- 범위 넘침으로 본 `INTERRUPTED` 안내문과 `diag_partial_cleanup_failed` 이벤트: 끊김을 사용자가 알아야 하고, 임시 파일 치우기가 실패한 것을 로그에 남기는 것은 티켓 16번째 줄(낡은 임시 파일 치우기)에 딸린 동작이라 두었다.

다시 돌린 명령(고친 뒤): 바뀐 시험 파일 91개 통과, `uv run pyright` 0 errors, `uv run ruff check .`와 `ruff format` 초록. 변이 열일곱 전체 실행과 `tools/run_checks.py` 전체는 아래 검증 절에 이어 적는다.

## 반영 뒤 검증

- 변이 열일곱 전체 실행: 모두 기대한 이유로 빨갰다(리팩터링으로 원문이 사라진 두 변이는 새 코드에 맞춰 고쳤다). `tools/mutate.py --check`도 통과했다.
- `tools/run_checks.py` 전체: 모든 검사가 통과했다(pytest 821초).

## PR 직전 리뷰

`coderabbit-review` 에이전트가 CodeRabbit CLI(`--base origin/dev`)로 돌렸다. CodeRabbit의 지적은 둘(유효 1, 오탐 1)이고 에이전트가 직접 손으로 잰 지적이 셋 더 있다. 보고 내용:

- Major: `@`가 인코딩되지 않은 비밀번호(`postgresql+psycopg://rag:pa@ss@db/rag`)에서 SQLAlchemy `make_url`이 `host='ss@db'`, `password='pa'`를 내고, `SocketServiceReach().reach_database()`가 그 `ss@db`를 호스트로 돌려줘 비밀번호 뒷부분이 묶음 파일과 표준 오류의 원인 문장에 실린다. 비밀번호에 `:`가 있는 꼴은 `make_url`이 `ValueError`를 내 호스트가 빈 글자라 새지 않는다. 연결이 실패하는 주소라서 진단 묶음을 만들 일이 바로 이 설정에서 생긴다. 로그에는 호스트가 없어 새지 않는다. 제안은 호스트에 호스트 이름과 IP에 쓰는 글자(영숫자, `.`, `-`, `:`, `%`)만 있는지 보고 아니면 호스트를 비우는 것이다.
- Minor: `tests/test_diag_create_command.py`의 권한 단언이 `mode in (0o600, 0o666)`라 Linux에서 0o666이 나와도 통과한다(CodeRabbit 지적, 유효).
- Minor: Windows에서는 Ctrl+C가 이벤트 루프가 다음에 깰 때까지 먹지 않는다(3초 대기 점검에 0.7초에 SIGINT를 줬더니 `KeyboardInterrupt`가 3.02초에 올랐다. Selector 루프가 Windows에서 시그널로 깨지 않는다). 점검의 한도가 5초라 최대 5초쯤 늦고, 쓰는 단계는 몇 밀리초라 영향이 없다. 명령은 서버의 Linux 컨테이너에서 도는 것이 주 경로다.
- Minor: 묶음 쓰기가 실패하면 `diag_partial_cleanup_failed`도 로그에 남지 않는다(`DiagBundleCreated`가 없어 `log_created`가 안 불린다). Comments 6번은 점검별 로그가 없다는 것만 적었다.
- 오탐: CodeRabbit의 "취소를 무시하는 점검을 `Runner`가 닫을 때 기다려 멈춘다"는 지적. 닿아 보는 이름 풀기는 기본 스레드 풀이 아니라 새로 띄운 daemon 스레드(`service_reach.py`의 `_call_in_thread`)에서 돌아 20초짜리 이름 풀기에 0.7초에 SIGINT를 줘도 0.77초에 끝났고 폴더는 비어 있었다.
- 겨눈 주장 다섯은 모두 맞았다. 쓰다 끊기는 갈래를 실제 `asyncio.Runner`로 SIGINT를 줘 밟았다(이름을 걸기 전에 끊긴 두 갈래는 폴더가 비었고, 링크 뒤 정리가 느린 갈래는 최종 이름만 남고 `.partial`은 없었다). `assert_never`는 복사본에 결과 코드만 더하자 pyright가 걸었다. 로그 이벤트 다섯과 크기 계산(이름이 겹친 경우도 613바이트로 같다)도 맞았다. Ctrl+C가 이름을 건 뒤 출력 직전에 닿으면 묶음은 있는데 종료 코드 1에 표준 출력이 빈다는 점도 짚었다. `INTERRUPTED` 문구가 `diag list`로 확인하라고 안내하니 문서와 어긋나지는 않는다.

PR 직전 리뷰에서 고친 것:
- Major(호스트 자리로 새는 비밀번호): 도메인에 `reportable_host`를 두어 호스트 이름이나 주소로 읽히는 글(`[\w.:%-]+`와 전체 일치)만 싣고 아니면 빈 글자로 닫았다. 유스케이스가 `details.host`와 원인 문장 모두에 이 값을 쓴다. 이 PC에서 `make_url("postgresql+psycopg://rag:pa@ss@db/rag")`를 쳐 `host='ss@db'`, `password='pa'`가 나오는 것을 직접 확인했다. 시험은 도메인(`@`, `:`, `/`, `?`, `#`, 공백, 줄바꿈이 든 호스트와 한글 호스트 포함 열다섯 입력)과 유스케이스(가짜가 `ss@db`를 돌려줘도 묶음에 없고 `details`가 `host: ""`이다)에 더했고, 호스트 거르기를 빼는 변이 하나를 표에 더해 빨개지는 것을 보았다(변이는 이제 열여덟).
- Minor(권한 단언): `mode in (0o600, 0o666)`를 `os.name == "nt"`로 갈라 Linux는 `0o600`만 받게 했다.
- Minor(Windows의 끊기 지연)과 Minor(쓰기 실패에서 `diag_partial_cleanup_failed`가 남지 않는 것): 고치지 않고 받아들였다. 앞의 것은 명령의 주 경로가 서버의 Linux 컨테이너이고 지연이 점검 한도(5초) 안이며, 쓰는 단계는 몇 밀리초라서다. 뒤의 것은 점검별 로그와 같은 뿌리라 12번 티켓이 서버 경로를 지을 때 함께 본다. 둘 다 티켓 Comments 5번과 6번과 명령 독스트링에 적었다.
- 오탐으로 판정한 것: CodeRabbit의 "취소를 무시하는 점검을 `Runner`가 닫을 때 기다려 멈춘다"는 지적. 닿아 보는 이름 풀기는 daemon 스레드에서 돌고 에이전트가 20초짜리 이름 풀기에 0.7초에 SIGINT를 줘 0.77초에 끝나는 것을 쟀다.

PR 직전 리뷰를 반영한 뒤 다시 돌린 것: 변이 열여덟 전체(모두 기대한 이유로 빨강, `--check` 통과), `ruff check`, `ruff format`, `pyright`(0 errors), `lint-imports`(계약 둘 유지), `tools/run_checks.py` 전체(모든 검사 통과, pytest 1039초).

## PR 열기와 보안 검토

- 브랜치를 푸시하고 PR 201(`https://github.com/njh6803/rag-engine/pull/201`, base dev)을 열었다. 푸시 직전 `tools/sibling_overlap.py`는 번호 겹침 없음이었다. 형제 워크트리 `01-constitution-contract-version-exception`(헌법 3.0.0)과 `glossary-release-number-names`가 `docs/constitution/README.md`와 `GLOSSARY.md`를 함께 고쳐, 병합 순서에 따라 글자 충돌이 날 수 있다.
- 푸시 뒤 보안 검토 플러그인이 `reportable_host`의 글자 모음 거르기(`[\w.:%-]+`)를 짚었다(Medium, 민감 정보 노출). 글자만 보면 `rag:pa@ss/x@db`처럼 `/`가 비밀번호 안에 있어 뒷부분이 `ss`라는 멀쩡한 호스트로 읽히는 꼴을 거르지 못한다는 지적이다. 맞다. 앞의 고침은 `@`가 호스트에 든 사례만 닫았고 같은 종류의 다른 사례를 닫지 못했다.
- 고친 것: `reportable_host(host, *, url)`로 바꿔, 질의와 조각(`?`, `#`) 앞의 주소에 인코딩하지 않은 `@`가 둘 이상이면 호스트를 비운다(인코딩한 `%40`은 세지 않는다. 이 범위는 아래 둘째 지적에서 주소 전체로 넓혔다). 글자 거르기는 그대로 두었다. 시험은 도메인(`@`가 둘 이상인 주소 셋은 비우고, 하나이거나 `%40`이거나 질의와 조각에만 있는 주소 넷은 싣는다)과 유스케이스(`/`가 낀 주소)에 더했고, 변이 하나를 표에 더해(`@` 개수 확인을 약하게 한다) 기대한 이유로 빨개지는 것을 보았다(변이는 이제 열아홉). 마지막 전체 검사는 푸시 앞에 돈다.
- 같은 지적이 둘째로 왔다(Medium). 질의와 조각 앞만 세는 확인은 `rag:p@ss?x@db`(`?`가 비밀번호 안에 있다)를 거르지 못해 호스트 `ss`가 실린다. 맞다. 첫 보강도 "어디서 끊어 읽는가"를 우리가 다시 짓는 사례 하나를 닫은 것이었다. 일반 조항으로 올려 주소 전체에 `@`가 둘 이상이면 비운다(`?`·`#` 뒤의 `@`도 센다). 질의에 `@`가 든 멀쩡한 주소도 비워지지만 호스트 칸만 비고 점검은 그대로라 받아들인다. 시험은 도메인에 `?`·`#` 꼴 주소 둘과 질의의 `@`를 더했고 유스케이스는 꼬리 셋(`/`, `?`, `#`)으로 나눴다. 변이 열아홉은 그대로 빨갛다.
- 남은 틈: `@`가 하나뿐인데 비밀번호의 일부가 호스트로 읽히는 주소(`rag:pa@ss/db`처럼 사용자가 호스트를 빠뜨린 주소)는 호스트 `ss`와 구분되지 않는다. 주소만으로는 정할 수 없어 받아들인다.

## 봇 회차 1(CodeRabbit)

푸시한 머리 `4c44555`와 `0a56a99`를 CodeRabbit이 리뷰했다(첫 회차). claude-review와 CI(`python`, `web`, `e2e`, `eval-*`, `image`, `standalone`, `ticket`, `visual`, `verify`)는 모두 초록이었고 claude-review는 지적 없음이었다. CodeRabbit의 지적은 셋이다.

- Critical(보안, 포트): 호스트를 싣지 못하는 모호한 주소(`rag:pa@ss:6543/x@db:5432/rag`)에서 비밀번호의 일부가 호스트 `ss`와 포트 `6543`으로 읽히는데, 호스트만 비우고 `details.port`는 `6543`을 그대로 싣는다. 맞다. 도메인 약속(호스트를 알 수 없으면 빈 글자와 0)을 따라 호스트가 비면 포트도 0으로 닫았다(`details.port`와 원인 문장 모두). 시험은 유스케이스에 이 주소를 더했고 앞의 두 시험의 기대 포트를 0으로 고쳤다. 변이를 하나 더해(스무 개) 기대한 이유로 빨개지는 것을 보았다.
- Major(보안, `?`·`#`): `4c44555` 시점의 질의 앞 거르기가 `rag:pa?ss@SECRET/x@db/rag`를 거르지 못한다는 지적이다. 그 뒤 `0a56a99`가 주소 전체에서 `@`를 세도록 바꿔 이미 닫혔다. 그 입력을 도메인 시험에 더해 `""`이 나오는 것을 확인했다. `rag:pa?ss@SECRET/db`처럼 `@`가 하나뿐인 주소는 `SECRET`이 진짜 호스트라 그대로 싣는다.
- Minor(동기화): 끊김 확인(`_give_up_if`)과 `os.link` 사이에 취소가 끼면 이름을 건 뒤 묶음이 남는다. 보류한다. 두 동작을 한 동기화 경계로 묶으려면 포트(`DiagBundleFolder.write`)를 함수 인자에서 잠금을 받는 모양으로 바꿔야 하고, 틈은 몇 마이크로초이며 남은 묶음은 `diag list`로 보이고 끊김 안내문이 그것을 알린다(CodeRabbit도 "영향은 좁다"고 적었다). 티켓 Comments 5번이 이미 이 틈을 적었다. 뒤의 티켓으로 넘기는 일이 아니라 받아들이는 것이다.

## 회고

낸 후보 넷, 판정은 승인 1, 기각 3, 넘김 0이다.

- 변이 표의 표지를 시험 이름으로 적어 도구가 거절한 것(대기열 `mutate-marker-discovery` 계열): 기각. 도구가 그 자리에서 막았다(4단계의 이미 있는 검사가 막은 것).
- 보안 검토가 낸 `reportable_host`의 사례 하나만 닫은 고침: 기각. 리뷰가 잡도록 둔 기준(`code-review` 6단계 1의 "반례만 덧붙이지 말고 일반 조항으로")을 어겨 리뷰가 잡았다. 리뷰가 제 몫을 한 것이라 회차에서 뺀다. 이 기준은 문서 목록이 아니라 코드의 거르기에도 같은 꼴로 닿는다는 점은 일지에만 적는다.
- Bash가 40줄 넘는 heredoc과 `cat >>` 꼴을 거부한 것: 기각. 앱의 워크트리 가드가 막은 것이고 Write 도구로 돌아가 해결했다.
- 편집 직후 편집기가 붙이는 pyright 진단이 낡아 `Unknown` 오류를 열 개씩 낸 것: 승인. 사건은 이 세션 내내(새 모듈을 만든 뒤 그 모듈을 쓰는 파일마다) 반복되어 실제 `uv run pyright`가 0 errors인 것을 매번 따로 확인하느라 시간을 썼다. 층은 지침이다(소음은 막지도 알리지도 못해 검사로 옮길 수 없다). 더하는 것이라 대기열 `stale-editor-pyright-diagnostics`에 1회차로 두었다. 되돌림은 PR 하나다.

만료한 항목 넷: `coderabbit-file-limit-request-wasted`, `pre-pr-review-brief-omits-pushed-claims`, `run-server-in-async-fixture`, `worktree-venv-half-installed-pywin32`(승인 줄의 가장 늦은 날짜가 모두 2026-12-01이라 14일을 넘겼다. `--ref origin/dev`로 다시 돌린 출력에도 같은 넷이 올랐다).

## 다음

diag-bundle의 다음 티켓: 05가 병합되면 `ready-for-agent`이고 막는 것이 없는 티켓이 둘이다.

- 06 `.scratch/diag-bundle/issues/06-migration-check-and-database-read-limit.md`(Blocked by 05). 마이그레이션 점검과 데이터베이스 읽기의 한도다. 07~10은 06을 기다린다.
- 12 `.scratch/diag-bundle/issues/12-diagnostic-bundle-routes.md`(Blocked by 02와 05). 진단 묶음의 관리 API 경로 넷이고, 이 티켓이 서버 경로에서 `create_diag_bundle`을 불러 쓴다. 두 티켓이 모두 `src/rag_engine/app/create_diag_bundle.py`를 건드릴 수 있으니, 나란히 열기 전에 두 티켓이 고칠 파일이 겹치는지 먼저 본다.

이 티켓이 12번으로 넘긴 것: 쓰기가 실패해 `DiagFolderError`가 올라올 때 점검별 로그와 `diag_partial_cleanup_failed`가 남지 않는 것(티켓 05 Comments 6번). 서버 경로를 지을 때 예외에 결과를 실을지 함께 본다.

이 PR에서 병합 전에 한 일의 상태는 PR 201의 코멘트와 아래 병합 절에서 이어진다.
