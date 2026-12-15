# admin-release-test-log-line-race: 릴리스 정보 시험이 `--version` 출력을 읽을 때 같은 프로세스의 서버가 늦게 남긴 요청 로그 줄이 앞에 섞여 CI가 빨갛다

**상태:** 닫힘 (.scratch/harness/issues/admin-release-test-log-race.md, 2026-12-15, 시험이 `--version`을 부르기 전에 `log_capture`로 `http_request` 줄 둘이 올 때까지 기다리게 했다. 항목이 제안한 거르는 길이 아니라 기다리는 길이다)
**어디로:** `tests/server/test_admin_release.py`의 도우미 `_version_output`(명령이 찍은 줄만 읽는다. 서버가 같은 프로세스에서 응답 뒤에 남기는 요청 로그 줄이 섞여도 첫 줄 단언이 깨지지 않게, 로그 줄을 거르거나 명령 출력의 첫 줄을 찾아 그 뒤만 읽는다). 시험 도우미의 고침이라 검사나 지침으로 올리지 않는다
**승인:** 자체 승인 2026-12-15, 1회차(고침이라 문턱 없이 반영한다. 이 세션이 푸시한 PR 195의 티켓 범위 밖이어서 이 PR에서는 반영하지 않고 chore에 둔다), 일지 2026-12-14-2146-diag-bundle-reach-port.md, ADR 불필요

PR 195의 푸시 `bef51c6`을 돈 CI의 `python` 잡에서 `test_응답의_값과_차례가_version_명령의_출력과_같다`가 빨갰다(7594개 통과, 1개 실패). 실패 메시지의 첫 줄은 `--version`의 `rag-engine <번호>`가 아니라 `rag_engine.server.http`가 남긴 `http_request` 로그 줄(경로 `/api/v1/admin/release`, 상태 200)이었다. 같은 잡을 다시 돌리자 통과했다. 시험이 응답을 받고 `capsys.readouterr()`로 비운 뒤 `main(["--version"])`을 도는데, 같은 프로세스에서 도는 서버가 그 요청의 로그를 응답 뒤에 늦게 남기면 그 줄이 명령 출력 앞에 들어온다는 것이 원인으로 보인다(CI 실패 출력을 읽은 추정이고 재현하지 않았다). 이 시험은 diag-bundle 티켓 02가 만들었다.
