# admin-release-test-log-race: 릴리스 정보 시험이 서버의 늦은 로그 줄에 흔들리지 않게 한다

**What to build:** `tests/server/test_admin_release.py::test_응답의_값과_차례가_version_명령의_출력과_같다`(diag-bundle 티켓 02가 더했다)가 CI의 `python` 잡에서 간헐로 빨갛다. `dev`의 `cf40271` 푸시 실행(실행 49354618127, `python` 잡이 2026-12-14 18:12Z에 끝났다)이 7539개 통과에 이 시험 하나 실패였고, 열린 PR 196의 실행 49373911862는 7543개 통과에 이 시험 하나 실패라 필수 검사 `verify`가 빨갰다(두 실행의 수는 셀프 리뷰가 `gh run`으로 읽어 알렸다).

시험은 응답을 받은 뒤 도우미 `_version_output`에서 `main(["--version"])`을 부르고 `capsys.readouterr().out.splitlines()`로 읽는다. 시험 클라이언트와 실제 uvicorn 서버가 한 프로세스라 서버 로그와 `--version`의 출력이 같은 stdout에 섞인다. 요청 문맥 미들웨어는 응답을 보낸 뒤 `finally`에서 `http_request` 로그 한 줄을 찍는다(코드를 읽었다: `src/rag_engine/server/request_context.py` 83~95행, 읽은 커밋 `117583c`). 그래서 로그인과 릴리스 조회의 로그 줄이 `_version_output`이 출력을 비운 뒤에 늦게 도착하면 `--version`의 첫 줄로 섞이고, `lines[0]` 단언이 `명령의 첫 줄이 다르다`로 실패한다. 이 원인은 코드를 읽은 해석이고, 고치기 전에 로그 줄을 일부러 늦춰 같은 실패가 나는지 손으로 본다(아래 Comments).

고치는 곳은 시험 파일 하나다. 제품 코드는 고치지 않는다. 응답을 받은 뒤 `--version`을 부르기 전에, 이 시험이 보낸 두 요청(로그인과 릴리스 조회)의 `http_request` 로그가 올 때까지 이 저장소의 `LogCapture`(`tests/harness.py`, 픽스처 `log_capture`)로 기다린다. 다른 시험이 같은 문제를 푸는 방식이다(`tests/server/test_admin_search.py` 등). 단언은 약하게 만들지 않는다. 응답의 값과 차례가 `rag-engine --version`의 출력과 같은지를 줄 단위로 그대로 본다.

**대기열:** admin-release-test-log-line-race

**Status:** done

- [x] 고치기 전에 같은 실패를 만든다: 서버의 `http_request` 로그를 일부러 늦추면(제품 코드를 임시로 고쳐 시험만 돌리고 되돌린다) 고치기 전 시험이 `명령의 첫 줄이 다르다`로 빨갛다
- [x] 같은 지연에서 고친 시험이 초록이다
- [x] 고친 시험 파일을 여러 번 반복해서 돌려 모두 초록이다
- [x] 손으로 치는 검사 다섯(테스트, 린트, 포맷 검사, 타입체크, import 경계)이 초록이다
- [x] 대기열 항목 `admin-release-test-log-line-race`(`.scratch/retro-queue/`)의 상태가 닫힘으로 바뀐다

## Comments

- **원인을 손으로 확인했다(프로브 없음).** `request_context.py`의 `finally`에서 `log_event` 앞에 `await asyncio.sleep(<환경 변수 값>)`을 임시로 넣고(확인 뒤 `git checkout`으로 되돌렸다) 이 PC의 테스트 PostgreSQL(`compose.test.yml`의 컨테이너, `RAG_TEST_DATABASE_URL`) 위에서 지연은 환경 변수 `TMP_DELAY=<초>`로 주고(임시 수정이 읽던 이름이다) `uv run pytest tests/server/test_admin_release.py -q -p no:cacheprovider -k version_명령`을 돌렸다. 고치기 전 시험은 지연 0.005초에서 `명령의 첫 줄이 다르다`로 빨갰고, 첫 줄이 `{"time": …, "event": "http_request", … "path": "/api/v1/admin/release", "status": 200}`였다. CI에서 본 증상과 같다. 지연 0.02초와 0.05초에서는 초록이었다(지연마다 한 번 돌렸다. 그 줄이 `--version`을 읽은 뒤에 도착해서라는 것은 출력으로 본 것이 아니라 해석이다). 지연을 넣지 않은 고치기 전 시험은 `uv run pytest tests/server/test_admin_release.py -q -p no:cacheprovider -x`를 여덟 번 돌려 모두 초록이었다. 경쟁이 드물게만 나는 것과 맞는다.
- **고친 시험.** 같은 명령에 `TMP_DELAY`를 0, 0.002, 0.005, 0.01, 0.02초로 주어 한 번씩 돌려 모두 초록이었고, 지연 없이 `uv run pytest tests/server/test_admin_release.py -q -p no:cacheprovider`로 시험 파일 전체를 열 번 돌려 모두 초록이었다. 손으로 치는 검사 `ruff check .`, `ruff format --check .`, `pyright`, `lint-imports`도 초록이다. 전체 `pytest`는 커밋의 pre-commit이 갈음한다(결과는 일지에 적는다).
- **고친 방식.** `log_capture` 픽스처로 `http_request` 이벤트 두 개(로그인과 릴리스 조회)가 올 때까지 기다리고, 온 줄의 경로가 그 두 요청의 것인지 단언한 뒤 `--version`을 부른다(앞선 요청의 줄이 모자란 몫을 채우면 조용히 비지 않고 실패한다). `--version`의 출력에 대한 단언은 그대로다. 이 시험이 보낸 요청은 둘뿐이라 둘이 오면 응답 뒤에 늦게 찍히는 줄이 더 남지 않는다. 이것은 코드를 읽은 것이다(읽은 커밋 `117583c`): 시험 파일, `tests/support/login_world.py`의 `logged_in_cookie`(로그인 요청 하나), 서버를 띄우는 `tests/conftest.py`의 `run_server`(기동을 기다릴 뿐 HTTP를 치지 않는다), `src/rag_engine/server/request_context.py`(응답 뒤에 찍는 줄은 `http_request` 하나)다. 그 밖의 서버 로그(`request_failed` 등)는 실패할 때만 찍힌다.
- **대기열 항목과 다른 길.** 항목은 로그 줄을 거르거나 명령 출력의 첫 줄을 찾아 그 뒤만 읽자고 했다. 이 티켓은 로그가 올 때까지 기다리는 길을 골랐다. 거르면 `--version`의 출력이 통째로 같다는 시험의 뜻이 느슨해지고, 기다리면 `_version_output`이 읽는 출력이 명령이 찍은 줄뿐이라 단언이 그대로 서기 때문이다. 항목은 PR 195의 푸시 `bef51c6`에서 한 번 났다고 적고, 이 티켓이 본 `cf40271`의 실행과 합쳐 같은 시험이 두 번 빨갰다(둘 다 CI 출력을 읽은 것이다).
