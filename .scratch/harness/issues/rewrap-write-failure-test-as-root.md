# rewrap-write-failure-test-as-root: 주석 감기 도구의 쓰기 실패 시험이 root로 돌아도 통과하게 한다

**What to build:** `tests/tools/test_rewrap_comments.py`의 `test_고쳐_쓰지_못하면_2로_알리고_다음_파일로_간다`는 파일을 읽기 전용으로 바꿔(`locked.chmod(stat.S_IREAD)`) `tools/rewrap_comments.py`가 그 파일을 고쳐 쓰지 못하게 만든다. 파일 권한을 무시하는 root는 읽기 전용 파일에도 쓰므로, 그런 root로 도는 환경(Claude Code 클라우드 세션의 컨테이너)에서는 쓰기가 성공해 `assert status == 2`가 `0 == 2`로 진다. 그래서 클라우드 세션에서는 문서만 든 커밋이 아니면 모두 커밋 훅의 pytest에서 막힌다(문서만 든 커밋은 검사 러너가 pytest를 좁혀 이 시험을 돌리지 않는다).

고치는 곳은 그 시험 하나다. 권한 비트 대신, 도구가 파일을 쓰는 호출(`Path.write_bytes`. 그 도구에서 파일을 쓰는 자리는 `_rewrap_file`의 이 호출 하나다)을 바꿔 끼워 그 파일에서만 `PermissionError`를 내게 한다. 같은 까닭으로 같은 이음매를 잡은 선례가 `tests/tools/test_mutate.py`의 `_쓰기를_막는다`다. 시험을 건너뛰게 만들지 않는다(원칙 I). `tools/rewrap_comments.py`와 제품 코드는 바꾸지 않는다.

**대기열:** readonly-permission-test-fails-as-root

**Status:** in-progress

- [ ] 고치기 전에 그 시험이 root로 빨갛다(`assert 0 == 2`)
- [ ] 고친 시험이 root로도, 파일 권한을 무시하는 능력을 뺀 실행으로도, root가 아닌 사용자로도 통과한다
- [ ] 쓰기를 try 밖으로 뺀 옛 버그를 `tools/mutate.py`로 넣으면 그 시험이 빨갛고, 변이 표가 `.scratch/harness/probes/`에 있으며 README 표에 행이 있다
- [ ] 읽기 전용 권한에 기대어 root로 지는 시험이 `tests/` 아래에 더 있는지 `chmod`, `S_IREAD`, `S_IWRITE`로 찾아본 결과를 적는다
- [ ] `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`, `uv run python tools/run_checks.py`가 통과한다

## Comments

- **변이.** 프로브 `rewrap_write_failure_mutations.toml`(`.scratch/harness/probes/`)이 변이 둘을 넣어 이 시험이 빨개지는지 본다. 첫째는 쓰기를 try 밖으로 뺀 옛 버그다. 둘째는 고쳐 쓰지 못한 파일에서 멈추는 버그다. 첫째가 단언에 닿기 전에 예외로 끝나서, 뒤의 파일을 보는 넷째 단언을 빨갛게 만드는 변이를 따로 뒀다.
- **세 가지 실행(2026-12-23 클라우드 컨테이너에서 손으로 봤다).** 시험 하나를 `uv run pytest -q -p no:cacheprovider "<시험>"`으로 돌렸다. 고치기 전에는 root에서 `assert 0 == 2`로 실패했고(`1 failed`), uid 1000에서는 통과했다. 고친 뒤에는 세 가지 모두 `1 passed`였다. root 그대로, 앞에 `setpriv --bounding-set=-dac_override,-dac_read_search --inh-caps=-dac_override,-dac_read_search`를 붙여 파일 권한을 무시하는 능력을 뺀 실행, `setpriv --reuid=1000 --regid=1000 --clear-groups`로 바꾼 uid 1000이다(uid 1000은 `.venv/bin/python -m pytest`로 돌렸다).
- **같은 꼴 찾기(손으로 봤다).** `git grep -n -E 'chmod|S_IREAD|S_IWRITE' -- tests`가 낸 줄을 하나씩 읽었다. 읽기 전용 권한으로 실패를 만들어 내는 시험은 이 시험 하나였다. 나머지는 쓰기가 막히기를 기대하지 않는다. `tests/tools/test_tidy_checkouts.py`의 `chmod(0o444)`는 읽기 전용 파일도 지워지는지를 보고, 같은 파일의 `chmod(0o755)`는 파일의 모드만 바꾼다. `tests/adapters/test_backup_writer.py`의 `S_IWRITE`는 만든 파일의 권한 값을 단언한다. `tests/tools/test_release.py`의 `chmod(0o666)`은 파일을 지우려고 권한을 넓힌다. `tests/standalone/`의 `chmod`는 시험이 쓸 파일과 폴더의 권한을 정하는 준비다. `tests/tools/`의 `test_check_ticket.py`, `test_mutate.py`(2639행), `test_run_checks.py`, `test_run_checks_database.py`의 것은 실행 권한을 준다. `tests/tools/test_deploy_guide.py`의 것은 안내 문서와 맞대는 문자열이다. `tests/tools/test_mutate.py`의 `_쓰기를_막는다`와 `tests/support/server_path_faults.py`는 이미 권한 대신 호출을 바꿔 끼운다.
- **고치지 않은 것.** `tests/tools/test_mutate.py`의 `_쓰기를_막는다` 독스트링이 드는 `.scratch/harness/probes/mutate_as_root.sh`가 이 저장소에 없다. 이 티켓이 만든 문장이 아니라 두었다.
