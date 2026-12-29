# evidence-check-log-test-flake: 평가 근거 확인의 로그 시험이 가끔 실패하지 않게 한다

**What to build:** `tests/server/test_admin_evidence_check.py::test_거절_응답과_로그에_적은_글귀가_남지_않는다`가 가끔 `http_request 이벤트가 4개 오지 않았다(3개)`로 실패한다. 원인을 재현으로 확인하고 고친다. 거절 응답과 로그에 적은 글귀가 남지 않는다는 단언은 약하게 만들지 않는다.

**대기열:** 없음

**Status:** done

- [x] 고치기 전에 같은 실패를 되풀이해 내는 수단이 있고, 원인을 그 수단으로 확인한다
- [x] 그 시험을 100번 반복해도 실패하지 않는다
- [x] 글귀가 응답과 로그에 남지 않는다는 단언이 고치기 전보다 약하지 않다

## Comments

**원인.** pytest는 단계가 끝날 때 `capsys`를 닫고 다음 단계에서 다시 연다(pytest 9.2.0의 `_pytest/capture.py`, `CaptureManager.item_capture`와 `CaptureFixture.close`를 읽었다). 서버는 응답을 보낸 뒤에 `http_request` 줄을 찍는다. 준비 픽스처 `evidence_world`의 마지막 요청(평가 세트 생성)의 줄이 준비 단계와 실행 단계 사이에 찍히면 `LogCapture`가 읽지 못한다. 시험은 그 줄까지 넷을 세고 있어 셋에서 멈췄다. 로그인 줄이 아니라 세트 생성 줄이고, 줄이 늦는 것이 아니라 읽지 못하는 곳으로 나가므로 기다리는 시간을 늘려도 소용없다.

**재현과 확인.** 프로브는 `.scratch/harness/probes/capsys_phase_gap/`의 `gap_plugin.py`(조건과 반복)와 `run.py`(고치기 전과 뒤를 다섯 번씩)다. 아래의 `$P`는 그 폴더, `$T`는 `tests/server/test_admin_evidence_check.py`다. 명령은 저장소 루트에서 테스트 PostgreSQL을 띄우고 쳤다.

- `uv run python $P/run.py`(출력 `gap_out.txt`): `late=50ms gap=200ms`에서 고치기 전 시험은 5번 모두 `4개 오지 않았다(3개)`로 실패, 고친 시험은 5번 모두 통과했다. 조건을 넣지 않은 `late=0ms gap=0ms`에서도 고치기 전 시험은 5번 가운데 1번 실패했다.
- 고치기 전의 시험 파일에 `REPEAT=100 PYTHONPATH=$P uv run pytest -p gap_plugin $T -k 남지_않는다`를 치면 2번, `REPEAT=200`이면 4번 실패했다(손으로 봤다. 그때의 반복은 `REPEAT`와 같은 `metafunc.parametrize`를 쓰는 커밋하지 않은 플러그인이었다).
- 그 200회에서는 로그를 찍는 순간의 `sys.stdout`과 `capsys`가 닫히고 열리는 순간을 커밋하지 않은 플러그인으로 적었다. 세트 생성 줄이 `capsys` 밖으로 나간 회차 4개와 실패한 회차 4개가 같았고, 나머지 196회는 둘 다 아니었다(손으로 봤다).

**고친 것.** 시험 파일 하나다. 줄의 수를 세지 않고, 거절한 요청의 `X-Request-Id`를 가진 `http_request` 줄이 올 때까지 기다린 뒤 `marker not in log_capture.text()`를 본다. 제품 코드는 그대로다.

**확인.**

- `REPEAT=300 PYTHONPATH=$P uv run pytest -p gap_plugin $T -k 남지_않는다`: 300개 모두 통과(손으로 봤다).
- 단언이 유출을 잡는지: `src/rag_engine/app/evaluation_queries.py`의 `_refuse_new_problems`에서 `raise` 앞에 `evidence`를 `logging`으로 남기는 줄을 임시로 넣고 그 시험을 3번 돌리자 모두 `marker not in log_capture.text()`에서 실패했다. 넣은 줄은 `git checkout`으로 되돌렸다(손으로 봤다).
- 같은 모양의 다른 시험: `PHASE_GAP_MS=200 PYTHONPATH=$P uv run pytest -p gap_plugin -n 4 $(git grep -lE "LogCapture|log_capture" -- 'tests/*test_*.py')`로 49개 파일의 888개 시험이 모두 통과했다(손으로 봤다). 한 번씩 돌린 것이고 틈만으로는 매번 실패하지 않으므로, 이것만으로 같은 모양이 없다고 하지 못한다. 줄의 수를 세는 다른 호출은 준비 픽스처에서 요청을 보내지 않는 것을 코드로 읽었다(`tests/server/test_admin_evaluation_queries.py`, `test_admin_release.py`, `test_admin_source_folders.py`, `test_ingest_api.py`, `test_request_logging.py`, `test_judge_settings_on_server.py`, `tests/server/conftest.py`의 `world`).
