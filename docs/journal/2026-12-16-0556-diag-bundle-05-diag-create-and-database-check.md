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
