# 주석 감기 도구의 쓰기 실패 시험이 root로 돌아도 통과하게 고쳤다 (harness rewrap-write-failure-test-as-root)

## 한 일

- `tests/tools/test_rewrap_comments.py`의 `test_고쳐_쓰지_못하면_2로_알리고_다음_파일로_간다`를 고쳤다. 파일을 읽기 전용으로 바꾸던 `locked.chmod(stat.S_IREAD)`를 걷고, 도구가 파일을 쓰는 호출(`Path.write_bytes`)을 `monkeypatch`로 바꿔 끼워 그 파일에서만 `PermissionError`를 내게 했다. 도구(`tools/rewrap_comments.py`)에서 파일을 쓰는 자리는 `_rewrap_file`의 그 호출 하나다. 넷째 단언에는 메시지(`막힌 파일 뒤의 파일을 감지 않았다`)를 달았다. 도구와 제품 코드는 바꾸지 않았다.
- 변이 표 `.scratch/harness/probes/rewrap_write_failure_mutations.toml`을 더하고 README 표에 행을 더했다. 변이는 둘이다. 쓰기를 try 밖으로 뺀 옛 버그와, 고쳐 쓰지 못한 파일에서 멈추는 버그다.
- 2026-12-23(한국 시각) 클라우드 컨테이너(root)에서 손으로 봤다. 고치기 전의 시험은 root에서 `assert 0 == 2`로 실패했고 uid 1000에서는 통과했다. 고친 시험은 root 그대로, 파일 권한을 무시하는 능력을 뺀 실행(`setpriv --bounding-set=-dac_override,-dac_read_search --inh-caps=-dac_override,-dac_read_search uv run pytest -q -p no:cacheprovider "<시험>"`), uid 1000(`setpriv --reuid=1000 --regid=1000 --clear-groups`)에서 모두 `1 passed`였다.
- 같은 꼴(읽기 전용 권한으로 쓰기를 막는 시험)을 `git grep -n -E 'chmod|S_IREAD|S_IWRITE' -- tests`로 찾았다. 이 시험 하나뿐이었다. 줄마다 읽은 결과는 티켓의 Comments에 있다.

## 셀프 리뷰

두 축(표준, 명세). 범위는 base `5bf1c0d0`, 고친 파일 5개(전부 스테이징), 미추적 0개, 커밋 0개였다.

### 표준 축의 보고

Critical, Major, Minor는 없었고 Nit이 넷이었다.

1. 사실 주장. 시험 독스트링의 "root(uid 0)는 쓰기가 통해"와 티켓의 "root는 읽기 전용 파일에도 쓰므로"에 반례가 있다. `setpriv`로 `dac_override`를 뺀 uid 0은 읽기 전용 파일에 쓰다가 `Permission denied`가 났다(리뷰가 스크래치 스크립트로 손으로 봤다).
2. 판단. 둘째 변이의 표지 `other.py').read_bytes`는 pytest가 단언을 풀어 쓴 `where` 줄의 한 토막이다. `tools/mutate.py` 독스트링의 표지의 품질 절은 단언에 싣는 메시지나 원인 문구를 고르라고 한다. 검사는 줄 머리만 봐서 지나간다. 리뷰가 다른 까닭의 빨강 셋(안 씀, 문구 바뀜, 종료 1)을 스크래치 사본으로 만들어 보니 두 표지는 찍히지 않았다.
3. README 행은 티켓과 일지가 이 표를 든다고 적는데 티켓에 프로브 파일 이름이 없다(`docs/agents/issue-tracker.md`의 "근거를 드는 자리는 프로브를 파일 이름으로 가리키고").
4. 냄새(Duplicated Code, 판단). 시험 안의 `막힌_쓰기`가 `tests/tools/test_mutate.py`의 `_쓰기를_막는다`와 같은 꼴이다.

리뷰가 맞다고 확인한 것: `tools/rewrap_comments.py`에서 파일을 쓰는 곳은 `write_bytes` 하나다. `DOC_STATE_TESTS` 여섯에 이 시험은 없다. `_쓰기를_막는다`는 같은 까닭(root)으로 `Path.write_bytes`를 바꿔 끼운다. 변이 표는 `--check`를 지났다. 옛 시험은 root에서 `assert 0 == 2`였고 두 변이는 스크래치 사본에서 각자의 표지만 찍으며 빨갰다.

diff 밖에서 본 것: `tests/tools/test_mutate.py`의 `_쓰기를_막는다` 독스트링이 드는 `.scratch/harness/probes/mutate_as_root.sh`가 이 저장소에 없다(agent-os에서 옮겨 온 인용으로 보인다. 이 PR이 만든 것이 아니라 고치지 않았다).

### 명세 축의 보고

Critical, Major, Minor는 없었고 Nit이 셋이었다. 빠졌거나 덜 된 요구는 없었다.

1. 요구 밖의 것. 둘째 변이(고쳐 쓰지 못한 파일에서 멈춘다)는 사용자가 든 옛 버그 자체가 아니다. 옛 버그에서 뒤의 파일을 건너뛴 것은 예외의 결과였다. 다만 첫 변이는 단언에 닿기 전에 예외로 끝나서, 넷째 단언(`other`가 바뀜)을 지키는 변이는 이것뿐이다. 남기되 표 머리 주석의 "그 절반"을 고치라고 했다.
2. 티켓의 "코드가 든 커밋이 모두 커밋 훅의 pytest에서 막힌다"는 경계가 어긋난다. 리뷰가 `tools/run_checks.py`의 `checks_for`를 불러 보니 `.toml`만 든 커밋과 `.claude/settings.json`만 든 커밋도 전체 pytest로 간다. 경계는 "문서만 든 커밋이 아니면"이다.
3. 표준 축의 1, 2와 같은 지적(root의 반례, 둘째 변이의 표지)을 따로 확인했다. 표지는 넷째 단언에 메시지를 싣고 그 문구로 바꾸면 닫힌다고 했다.

리뷰가 스크래치 사본으로 손으로 본 것(지적 아님): 고친 시험은 root, `dac_override`를 뺀 uid 0, uid 1000에서 모두 통과했다. Windows는 돌리지 못했고 코드를 읽었다. 도구가 쓰는 방법을 바꾸면(`open("wb")`, `write_text`, 임시 파일 뒤 `replace`) 이 시험은 조용한 초록이 아니라 `assert 0 == 2`로 빨갛다. `path.resolve().write_bytes`로 바꾸면 초록이다. 단언 넷은 각각 다른 것을 잡는다. `status == 2`는 1로 알리거나 실패를 삼키는 것을, 출력 단언은 까닭 없이 2만 내는 것을, `other` 단언은 멈추는 것을, `locked` 단언은 막힌 뒤 다른 호출로 쓰는 것을 잡는다. `except OSError`를 `PermissionError`로 좁혀도 초록이고 이것은 고치기 전과 같다. 읽기 전용 권한으로 쓰기를 막는 시험은 `tests/` 아래에 더 없다.

### 고친 것

- 표준 1, 명세 3(root의 반례). 시험 독스트링을 "권한(`chmod` 읽기 전용)으로 막으면 파일 권한을 무시하는 사용자(클라우드 컨테이너의 root)는 쓰기가 통해, 그 컨테이너에서 이 시험이 종료 0 을 받아 빨갰다"로, 티켓을 "파일 권한을 무시하는 root는 읽기 전용 파일에도 쓰므로, 그런 root로 도는 환경(Claude Code 클라우드 세션의 컨테이너)에서는"으로 좁혔다.
- 표준 2, 명세 3(둘째 변이의 표지). 넷째 단언에 메시지 `막힌 파일 뒤의 파일을 감지 않았다`를 싣고 표지를 `AssertionError: 막힌 파일 뒤의 파일을 감지 않았다`로 바꿨다. 바꾼 뒤 `tools/mutate.py --check`와 변이 표 실행을 다시 돌려 둘 다 종료 0이었다(변이 2 모두 기대대로).
- 표준 3. 티켓의 Comments에 프로브 파일 이름 `rewrap_write_failure_mutations.toml`과 손으로 돌린 명령과 결과를 적었다.
- 명세 1. 표 머리 주석의 "그 절반"을 걷고 "그 변이는 단언에 닿기 전에 예외로 끝나므로, 같은 증상(뒤의 파일을 건너뛴다)을 내는 다른 버그(막힌 파일에서 멈춘다)도 넣어 뒤의 파일을 보는 단언이 빨개지는지 따로 본다"로 썼다.
- 명세 2. 티켓의 경계를 "문서만 든 커밋이 아니면 모두 커밋 훅의 pytest에서 막힌다"로 고쳤다.

### 남긴 것

- 표준 4(Duplicated Code, 판단). `막힌_쓰기`를 `tests/tools/test_mutate.py`의 `_쓰기를_막는다`와 한 헬퍼로 모으지 않았다. 여섯 줄이고, 그 헬퍼는 다른 시험 파일의 비공개 함수이며 받는 인자(막을 파일들의 이름)도 다르다. 둘을 모으면 `tests/support/`에 새 모듈이 생기는데 이 티켓의 범위는 시험 하나다.
- diff 밖의 `mutate_as_root.sh` 인용은 이 PR이 쓴 문장이 아니라 고치지 않았고, 티켓의 Comments에 적어 두었다.

### 다시 돌린 명령

고친 나무에서 손으로 돌렸다. 시험 하나는 세 가지 실행(root, 능력을 뺀 실행, uid 1000) 모두 `1 passed`였다. `uv run ruff check .`과 `uv run ruff format --check .`은 종료 0이었다. 테스트 전체와 타입 검사와 import 경계는 커밋이 부르는 pre-commit의 결과로 갈음하려 했다. 첫 커밋에서 훅이 돌지 않아 갈음하지 못했고, 검사 러너를 손으로 돌린 결과가 아래 "커밋 시도"에 있다.

## PR 직전 리뷰 (bug-perf-review)

CodeRabbit CLI가 이 컨테이너에 없어(`which coderabbit`이 종료 1) `bug-perf-review` 서브에이전트가 버그·성능 축을 봤다. 범위는 base `5bf1c0d0`, 스테이징한 파일 5개, 미추적 0개, 커밋 0개였고 호출은 26번이었다. 보안 축(내장 `/security-review`)은 커밋한 뒤에 돈다.

지적은 없었다(Critical, Major, Minor, Nit 모두 0건).

리뷰가 손으로 돌려 본 것: 옛 방식(`chmod` 읽기 전용)은 root에서 `assert 0 == 2`로 실패했다(스크래치 사본으로 줄여 재현했다). 고친 시험은 root, `dac_override`와 `dac_read_search`를 뺀 실행, uid 1000에서 모두 `1 passed`였다. `tools/mutate.py --check`가 통과했고 표 실행은 "변이 2 모두 기대대로"였다. `tests/tools/test_rewrap_comments.py`를 `-n 4`로 돌려 37 passed였고, 고친 시험은 약 0.1초라 느려진 것이 없었다. Python 3.12.3과 pytest 9.2.0이 README 행과 같았다. 끝난 뒤 `git status`는 시작 때와 같았다.

리뷰가 코드를 읽어 본 것: 옛 시험이 지키던 네 가지(2로 알림, 까닭 출력, 막힌 파일 그대로, 뒤의 파일 감기)가 그대로 단언된다. 조용히 초록이 되는 길은 찾지 못했다. 바꿔 끼운 함수가 걸리지 않으면 쓰기가 성공해 `status == 2`에서 빨갛다. `self == locked`는 양쪽이 `str(locked)`에서 온 `Path`라 Windows에서도 맞는다고 읽었다(돌려 보지는 못했다). 바꿔 끼우는 시점은 준비 쓰기 뒤이고, `monkeypatch`는 워커 프로세스 안에서 시험 뒤에 되돌려져 xdist 부작용이 없다. 도구에서 파일을 쓰는 자리는 `tools/rewrap_comments.py`의 528행 하나다. 티켓의 "문서만 든 커밋이 아니면"은 `checks_for`, `is_doc_path`, `DOC_STATE_TESTS`와 맞는다. 같은 꼴은 `os.open`의 모드, `touch(mode=)`, `0o4xx`, `icacls`, `attrib`, 읽기 전용 마운트까지 넓혀 찾았고 반례가 없었다.

리뷰가 확인하지 않은 것: 옛 시험이 uid 1000에서 통과했다는 문장(이 세션이 손으로 봤다), Windows 실행, 전체 pytest.

고친 것과 남긴 것은 없다.

## PR 직전 리뷰 (내장 /security-review)

첫 커밋 뒤 `origin/dev`(`fbac957`)를 합치고 돌렸다. 이 클론에 `origin/HEAD`가 없어 `gh api`로 원격의 기본 브랜치(dev)를 본 뒤 `git remote set-head origin dev`로 맞췄다. 범위는 `git diff origin/HEAD...HEAD`의 파일 6개였다(시험 파일 하나, 변이 표 하나, 마크다운 넷).

지적은 없었다(HIGH, MEDIUM 모두 0건). 찾기 단계의 서브에이전트가 읽은 것은 셋이다. 시험 파일의 변경은 시험 안에서만 `Path.write_bytes`를 바꿔 끼우고 다른 경로는 원래 함수로 넘긴다. 변이 표는 개발 도구 `tools/mutate.py`가 읽는 고정된 입력이고 `tools/rewrap_comments.py`만 정해진 글로 바꾸며, 믿을 수 없는 입력이 닿는 길이 없다. 바뀐 글(일지, 티켓)에는 비밀, 토큰, 내부 호스트 이름, 개인 정보가 없다. 코드를 읽은 리뷰이고 시험이나 변이를 돌리지 않았다. 지적이 없어 거짓 양성을 거르는 단계는 돌 것이 없었다.

고친 것과 남긴 것은 없다.

## 커밋 시도

시각은 한국 시각이다.

| 무엇 | 끝난 때 | 결과 |
|---|---|---|
| 검사 러너 손 실행(커밋 전) | 01:20쯤 | 끝을 보지 못했다. 검사 아홉은 Passed였고 pytest가 20분 넘게 돌던 중에 Docker 데몬이 꺼져 멈췄다 |
| 첫 커밋 `7fd6e8e` | 01:29 | 만들어졌지만 검사가 돌지 않았다. 이 클론에 git 훅이 깔려 있지 않았다 |
| `origin/dev`(`fbac957`) 합치기 `e609c20` | 01:31 | 충돌 없음 |
| 둘째 커밋 `2a6c9af`(문서) | 01:32 | 성공. 훅이 pytest를 문서 시험 여섯으로 좁혀 돌았다(검사 러너 67.7초) |
| 검사 러너 손 실행(둘째 커밋 뒤, `uv run python tools/run_checks.py`) | 01:57 | 성공. 검사 열(test-db, check-ticket, zizmor, check-notes, lint-imports, check-instructions, check-type-escapes, run-hooks, pyright, pytest)이 모두 Passed였다. pytest는 1431.2초였다 |
| 셋째 커밋 `b2c27c5`(문서) | 01:59 | 성공. 훅이 pytest를 문서 시험 여섯으로 좁혀 돌았다 |
| 푸시 | 02:00쯤 | 훅이 막았다. `origin/dev`가 한 커밋(`b9b65e0`, 문서만 든 PR 234) 앞서 있었다 |
| `origin/dev`(`b9b65e0`) 합치기 | 02:03쯤 | 충돌 한 곳. 대기열 `cloud-session-manual-setup`의 승인 줄에 두 세션이 같은 2회차를 적었다. 이 세션의 것을 3회차로 고쳐 풀었다 |

러너가 끝난 뒤 변이 표를 한 번 더 돌렸다(`PYTHONUTF8=1 uv run python tools/mutate.py .scratch/harness/probes/rewrap_write_failure_mutations.toml`). 기준선은 초록이고 변이 2 모두 기대대로 빨강이었으며 종료 0이었다.

## 갈린 곳

- 브랜치 이름. 세션이 받은 브랜치는 `claude/brave-brahmagupta-f2njrm`이었다. 저장소 규약과 커밋 검사(`tools/check_ticket.py`)가 티켓 stem을 요구해 `chore/rewrap-write-failure-test-as-root`로 이름을 바꿨다.
- git 훅. 첫 커밋이 몇 초 만에 아무 출력 없이 끝나서 `.git/hooks`를 보니 sample뿐이었다. `uv run pre-commit install`로 깔았다. 첫 커밋이 건너뛴 검사는 러너를 손으로 돌려 본다(위 표의 마지막 줄).
- Docker. 컨테이너에 데몬이 떠 있지 않아 `dockerd`를 백그라운드 작업으로 띄웠다. 테스트 PostgreSQL 이미지(`pgvector/pgvector:0.8.7-pg18-trixie`)는 Docker Hub가 두 번 429(Too Many Requests)로 거절해, 구글의 Docker Hub 미러(`mirror.gcr.io/pgvector/pgvector:0.8.7-pg18-trixie`)에서 받아 같은 이름표를 붙였다. 백그라운드 작업의 기본 시간 제한(30분)에 데몬이 꺼져 러너의 pytest가 한 번 무효가 됐고, 제한을 2시간으로 주어 다시 띄웠다.
- 대기열. `origin/dev`를 합치니 같은 문제를 적은 대기열 `readonly-permission-test-fails-as-root`가 들어왔다(PR 232가 이 세션이 시작될 즈음 병합됐다). 티켓의 대기열 줄을 그 항목으로 고치고 항목을 닫았다.
- 일지 이름. 컨테이너의 `date`(UTC)로 지은 이름 `2026-12-22-1555-…`가 같은 날의 다른 일지(한국 시각)보다 앞에 놓여, 한국 시각 `2026-12-23-0055-…`로 바꿨다.

## 병합

시각은 한국 시각이다. 클라우드 세션에서는 `gh pr …`가 막혀 PR을 읽고 병합하는 일을 `gh api`의 REST로 했다.

- PR 235를 머리 `e813bb1`로 02:03에 열었다. 사용자에게 지켜볼지와 병합을 물었고(아래 "회고 (병합 뒤)"의 일지에만 남기는 것), 사용자가 "응"이라고 답한 뒤 PR을 구독하고 `merge.md` 2(봇 회차)부터 이었다.
- claude-review는 지적이 없었다. CodeRabbit의 첫 리뷰 요청(02:07)은 무료 OSS 리뷰 한도에 걸렸고 48분 뒤에 풀린다고 답했다. PR 233과 PR 234가 01:56에 리뷰를 요청한 뒤였고, CodeRabbit은 그 가운데 PR 233의 리뷰를 02:03에 냈다(두 PR의 코멘트와 리뷰를 `gh api`로 읽었다).
- `python` 잡이 pytest 단계에서 제한 15분에 걸려 02:19에 취소됐고 필수 검사 `verify`가 빨갰다(실행 51117768214). 취소될 때 pytest는 99%였고 진행 표시에 실패(F)나 오류(E)는 없었다(잡 로그를 읽었다). 실패한 잡을 한 번 다시 돌리자(`gh api -X POST …/actions/runs/51117768214/rerun-failed-jobs`) `python` 잡이 13분 9초에 통과했고 `verify`가 초록이 됐다. 무엇이 왜 취소됐는지는 PR 코멘트로 남겼다.
- 02:58에 CodeRabbit 리뷰를 다시 요청했고 03:03에 머리 `e813bb1`의 리뷰가 왔다. 지적은 하나(Minor, Low value)다. `막힌_쓰기`가 `locked`에서 불렸는지를 먼저 단언하면, 도구가 쓰는 방법을 바꿔 이 시험이 빨개졌을 때 까닭을 찾기 쉽다는 것이다. 고치지 않았다. 지적이 적은 대로 그때도 `assert status == 2`가 빨개져 검증이 조용히 빠지지 않고, 이 단언 하나로 푸시하면 전체 CI와 두 봇의 리뷰가 한 번 더 돈다. 보류한 까닭은 PR 코멘트에 남겼고, 뒤의 작업으로 넘긴 것은 아니다.
- 03:05에 squash로 병합했다(`gh api -X PUT …/pulls/235/merge`에 머리 SHA를 `sha`로 주었다. 병합 커밋 `ab0fba6`). 병합 직전에 `origin/dev`가 이 브랜치의 조상이고, PR 머리가 로컬 `HEAD`와 같고, 성공이 아닌 검사가 없는 것을 봤다.
- `원격 브랜치 남음: chore/rewrap-write-failure-test-as-root (git push origin --delete가 HTTP 403으로 거절됐다)`.
- 병합 커밋의 dev 푸시 실행(51131318494)은 모든 잡이 초록으로 끝났다(`python` 잡 12분 20초).
- 병합 뒤 `next-session`의 결정표는 harness 티켓 PR의 줄(프론티어)이다. 프론티어는 `group-kb`이고, 막힌 것이 없는 `ready-for-agent` 티켓은 11번 하나인데 다른 세션이 PR 236으로 하고 있었다. 14번은 11번에 막혀 있다. 그래서 지시문을 내지 않았다.
- 이 절과 아래 "회고 (병합 뒤)"는 병합 뒤에 새 브랜치 `docs/rewrap-write-failure-test-as-root-retro`로 적었다. 봇 회차에서 난 일인데 그 회차에 고친 것이 없어 함께 실을 커밋이 없었고, 일지만 푸시하면 CI와 claude-review가 한 번 더 돈다(`merge.md` 2의 "뒤로 넘긴 일"). 병합 뒤 이 세션이 낼 지시문도 없어 "이어받을 상태"에 적을 자리가 없었다. 이 브랜치는 일지를 더하지 않아 `uv run python tools/sibling_overlap.py --journal`이 종료 1로 끝난다. 새 일지를 만들지 않고 이 세션의 병합된 일지에 절을 더한 것은, 같은 세션의 기록을 한 파일에 두려는 것이고 PR 210(`docs/diag-bundle-07-retro`)이 병합 뒤의 회고를 같은 길로 실었기 때문이다. 적으면서 위 "커밋 시도"와 "회고"가 doc-freshness 설계 PR을 PR 233으로 적은 두 곳을 PR 234로 고쳤다(`b9b65e0`은 PR 234의 병합 커밋이고 PR 233은 doc-permission 설계다).

## 회고

낸 후보 9, 승인 5, 기각 4, 넘김 0. 만료할 항목은 없었다. 아홉째 후보(같은 회차의 충돌)는 회고를 적은 뒤 푸시 직전에 `origin/dev`를 두 번째로 합치다 나서 더했다.

- 승인(회차 누적): 나란히 병합되는 두 PR이 같은 대기열 항목의 승인 줄에 같은 회차를 적어 합칠 때 충돌했다. 대기열 `queue-round-collision-after-expiry`의 5회차다. 사건은 위 "커밋 시도"의 마지막 줄이고, 충돌은 git이 알렸고 잃은 작업이 없어 손상이 아니다. 열린 항목이 이미 처방한 사건이라 회차를 센다. 다섯 번째에 이르렀지만 처방(`tools/sibling_overlap.py`)이 이 티켓의 범위 밖이라 다음 chore에 싣는다.

- 승인(회차 누적): 클라우드 컨테이너에서 손으로 맞춘 것. 대기열 `cloud-session-manual-setup`의 3회차다(처음에는 2회차로 적었다. 같은 날 병합된 PR 234의 doc-freshness 설계 세션이 2회차를 먼저 적어, `origin/dev`를 두 번째로 합치며 3회차로 고쳤다). 열린 항목이 이미 처방한 사건이라 회차를 센다. 더하는 것이고 다섯 번째 전이라 이번에는 반영하지 않는다. 그 항목의 넷 가운데 셋이 다시 났다. 커밋 훅이 없어 첫 커밋이 검사 없이 만들어졌고, 데몬이 30분 제한에 꺼져 20분 넘게 돈 pytest를 버렸고, `origin/HEAD`가 없었다. 새로 난 것은 Docker Hub의 429와 미러다(위 "갈린 곳").
- 승인(대기열): 일지 이름이 UTC로 지어졌다. `journal-name-from-container-utc` 1회차. 사건은 위 "갈린 곳"의 일지 이름이고, 고침이지만 시험 하나를 고치는 이 티켓의 범위 밖이라 다음 chore에 싣는다.
- 승인(대기열): 표지로 단언 풀이 줄의 가운데 토막을 골라도 `tools/mutate.py --check`를 지났다. `mutate-marker-where-line-fragment`이고 닫힌 `mutate-check-new-table-marker-quality`의 19회차로 잇는다. 구현 때 읽는 도구 독스트링의 지침(단언에 싣는 메시지로 고른다)을 어겨 셀프 리뷰가 잡은 사건이라 회차를 센다. 층은 검사(`tools/mutate.py`)다.
- 승인(대기열): `tests/tools/test_mutate.py`의 독스트링이 이 저장소에 없는 프로브를 근거로 든다. `test-mutate-docstring-missing-probe` 1회차. 셀프 리뷰 표준 축이 diff 밖에서 본 깨진 경로이고, 고침이지만 이 티켓의 범위 밖이다.
- 기각: 넓게 쓴 사실 문장 둘("root는 읽기 전용 파일에도 쓴다", "코드가 든 커밋이 모두 막힌다"). 셀프 리뷰의 주장 검증이 반례로 잡았다. 리뷰가 제 몫을 했다.
- 기각: 티켓에 프로브 파일 이름이 없었다. 티켓의 Comments를 쓰기 전의 상태를 리뷰가 봤고 커밋 전에 적었다.
- 기각: 훅이 그 자리에서 막거나 알린 넷(파이프 뒤의 판정, 40줄을 넘는 heredoc, 체크아웃 밖으로 가는 `cd`, 100자를 넘는 독스트링 줄).
- 기각: 브랜치 이름. 첫 턴 훅과 커밋 검사가 이미 `chore/<티켓 stem>`으로 이끈다.

일지에만 남기는 것: `tools/hook_report.py`는 돌리지 않았다. 회차가 기준에 이른 `mutate-marker-where-line-fragment`와 `queue-round-collision-after-expiry`는 새 훅이 아니라 있는 검사와 도구를 넓히는 것이고, 이 컨테이너에는 이 세션의 기록뿐이라 그 도구가 훅을 가를 자료가 없다.

## 회고 (병합 뒤)

병합 뒤의 일로 후보 셋을 더 냈다. 승인 둘(둘 다 회차 누적), 기각 하나, 넘김 없음이다. 만료할 항목은 없었다(`uv run python tools/queue_open_rows.py`).

- 승인(회차 누적): CI의 `python` 잡이 제한 15분에 걸려 취소됐다(위 "병합"). 대기열 `python-job-timeout-thin-margin`의 2회차다. 그 항목은 doc-permission 설계 세션(PR 233)이 썼고 PR 235보다 뒤에 dev에 들어왔으며, 본문이 PR 235의 이 취소를 이미 적는다. 열린 항목이 이미 처방한 사건이라 회차를 센다. 사건은 이 세션의 실행(51117768214)에서 난 취소이고, 본문이 이미 적은 사건이라 본문에는 더하지 않았다. 고침이라 회차를 기다리지 않고 반영할 수 있다. 다만 `next-session` 결정표의 chore 배치는 회차 5 이상이거나 사용자가 순서를 올린 항목이 있어야 열리므로, 이 항목은 저절로 반영되지 않는다. 이 세션은 사용자에게 CI 설정은 고치지 않고 기록만 하겠다고 말해 반영하지 않았다.
- 승인(회차 누적): CodeRabbit의 시간당 한도를 다른 PR이 먼저 써서, PR 235의 첫 리뷰가 요청(02:07)에서 56분 뒤(03:03)에 왔다. 대기열 `coderabbit-limit-leaves-reflect-commit-unreviewed`의 11회차다. 열린 항목이 이미 처방한 사건이라 회차를 센다. 이번에는 한도가 풀릴 때까지 51분을 기다려 다시 요청했고, 그 리뷰가 Minor 하나를 냈다.
- 기각: 원격 브랜치를 지우는 푸시가 HTTP 403으로 거절됐다. `merge.md` "워크트리에서 병합할 때" 3이 그 자리에서 남음 한 줄을 쓰게 안내했다. 든 것은 실패한 명령 하나와, 남은 브랜치를 사람이 지우는 일이다.

일지에만 남기는 것: PR을 연 뒤의 계기 훅과 `next-session`의 `merge.md`는 이 세션이 묻지 않고 봇 회차와 병합까지 마치라고 한다. 이 클라우드 세션의 규칙은 PR을 지켜볼지와 병합을 사용자에게 먼저 묻게 한다. 앞의 두 클라우드 세션(일지 `2026-12-22-2301-group-kb-15-group-screen-text-matches-behavior.md`, `2026-12-23-0034-doc-freshness-design.md`)과 같이 먼저 물었고, 사용자가 그러라고 답한 뒤에 이었다. 병합 뒤의 기록을 싣는 문서 PR의 작업도 사용자에게 물은 뒤에 시작했다.

## 셀프 리뷰 (병합 뒤 기록)

병합 뒤 기록을 싣는 브랜치의 커밋 전 셀프 리뷰다. 두 축(표준, 명세). 범위는 base `7e7b992`, 고친 파일 3개(일지, 대기열 항목 둘), 미추적 0개, 커밋 0개였다.

### 표준 축의 보고

Critical과 Major는 없었고 Minor 셋, Nit 둘이었다.

1. Minor. `coderabbit-limit-leaves-reflect-commit-unreviewed`의 승인 줄에 11회차의 서술 세 문장을 더했다. `retro` 5단계는 기존 항목에 회차를 더할 때 승인 줄에 회차 수와 일지 파일명만 더하라고 하고, 대기열 README는 회차의 서술을 일지 회고 절에 두라고 한다. 같은 줄의 앞 회차들도 서술을 달았지만 `(11회차: PR 235)`면 된다.
2. Minor. 일지 "다음"의 `queue-round-collision-after-expiry`(5회차)는 지금 6회차다(PR 233이 더했다). diff가 바꾸지 않은 줄이지만 이번에 고친 절 안에 있다. "회고"의 5회차는 그때의 기록이라 괜찮다.
3. Minor(판단). "고침이라 chore가 반영한다"는 저절로 처리되는 것처럼 읽힌다. `next-session` 결정표의 chore 배치는 회차 5 이상이거나 사용자가 순서를 올린 항목이 있어야 열리고, `ci.yml`을 대상으로 한 그런 열린 항목은 없다.
4. Nit. "문서 PR도 사용자에게 물은 뒤에 열었다"는 아직 열리지 않은 PR이다. 승인은 받았다.
5. Nit. "회고 (병합 뒤)"의 "이 PR"은 PR 235를 가리키는데 이 글은 다른 PR에 실린다.

리뷰가 맞다고 확인한 것(REST 기록, 잡 기록과 로그로 봤다): PR 235의 시각과 머리와 병합 커밋, PR 233과 PR 234의 01:56 요청과 02:03 리뷰, 02:19의 취소와 13분 9초, dev 푸시 실행 51131318494의 초록과 12분 20초, 취소 때의 99%와 실패·오류 표시 없음, 02:58과 03:03과 Minor 하나, 56분과 51분. `merge.md` "워크트리에서 병합할 때" 3의 남음 줄, 앞의 두 클라우드 일지가 먼저 물은 것, 14번이 11번에 막힌 것도 맞았다. `python-job-timeout-thin-margin`의 2회차는 맞다고 판단했다(PR 233의 세션은 1회차로만 셌고 다른 PR의 별도 실행이다). "48분", 사용자의 "응", 지우는 푸시의 HTTP 403은 GitHub에서 확인되지 않아(48분 코멘트는 덮어써졌다) 이 기계의 세션 기록에서 확인했다. 병합 직전의 세 가지 확인과 `sha` 인자는 재지 않았다.

### 명세 축의 보고

Critical, Major, Minor는 없었고 Nit이 넷이었다. 빠졌거나 덜 된 요구는 없었다. 바뀐 파일 셋은 커밋 검사(`tools/check_ticket.py`)의 `exempt()`가 모두 참이었다(리뷰가 그 함수를 불러 봤다).

1. Nit(요구 밖). 옛 절의 PR 233을 234로 고친 두 곳. 요구에 없지만 기록 안의 사실 고침이고 일지가 밝혔다. 남기고 PR 본문에 한 줄 적으라고 했다.
2. Nit(요구 밖). `retro` 5단계는 `sibling_overlap.py --journal`이 종료 1이면 어느 일지에 적을지 물으라고 한다. 사용자에게 말한 "새 대기열 항목 하나"와 "짧은 일지"가 회차 추가와 병합된 일지의 절로 바뀌었다. 둘 다 규약에는 맞다. 새 일지를 만들지 않은 까닭을 일지에 적고 달라진 둘을 사용자 보고에 적으라고 했다.
3. Nit. "새 사건을 더한 것이 아니다"는 사건 없이 회차를 센 것처럼 읽힌다. 2회차 자체는 맞다(취소가 이 세션의 실행에서 났다). 그 줄에 `retro` 5단계가 요구하는 4단계의 조건(열린 항목이 이미 처방한 사건)도 없었다.
4. Nit(판단). 기각 줄의 "든 것은 실패한 명령 하나다"가 "다음"의 "사람이 지운다"와 어긋난다. 저장소 설정 `delete_branch_on_merge`가 false라 병합마다 사람 손이 든다. 기각 자체는 맞다.

리뷰가 맞다고 확인한 것(REST 기록, 잡 로그, 도구 출력으로 봤다): 후보 셋과 판정 수, 도구가 읽은 2회차와 11회차, 만료할 항목 없음, `queue-round-collision-after-expiry`의 6회차, "병합"의 시각과 커밋, 병합 직전 `origin/dev`가 조상이고 검사 13개가 성공인 것, 남은 원격 브랜치, PR 236이 열려 있는 것. CodeRabbit의 지적을 보류한 까닭은 거절이지 뒤의 작업으로 넘김이 아니라 `merge.md` 2의 "뒤로 넘긴 일"과 맞는다고 했다. 확인하지 못한 것은 "48분", 사용자의 "응", HTTP 403, `sha` 인자다.

### 고친 것

- 표준 1. 대기열 항목의 11회차를 `(11회차: PR 235)`로 줄이고, 서술은 "회고 (병합 뒤)"의 둘째 줄에 두었다("한도가 풀릴 때까지 51분을 기다려 다시 요청했고, 그 리뷰가 Minor 하나를 냈다").
- 표준 2. "다음"의 줄을 "`queue-round-collision-after-expiry`(6회차. 이 세션이 5회차를 적은 뒤 doc-permission 설계 세션이 한 회차를 더했다)"로 고쳤다. 근거는 그 항목의 승인 줄이다(`2026-12-22-2330-doc-permission-design.md(6회차: …)`).
- 표준 3. "chore가 반영한다"를 걷고 "고침이라 회차를 기다리지 않고 반영할 수 있다. 다만 `next-session` 결정표의 chore 배치는 회차 5 이상이거나 사용자가 순서를 올린 항목이 있어야 열리므로, 이 항목은 저절로 반영되지 않는다."로 썼다. "다음"의 줄도 같은 뜻으로 고쳤다. 근거는 `.claude/skills/next-session/SKILL.md` 결정표의 하네스 chore 배치 줄이다.
- 표준 4, 5. "열었다"를 "시작했다"로, "이 PR"을 "PR 235"로 고쳤다.
- 명세 2. "병합"의 끝 줄에 새 일지를 만들지 않은 까닭을 적었다.
- 명세 3. 회차 줄을 "열린 항목이 이미 처방한 사건이라 회차를 센다. 사건은 이 세션의 실행(51117768214)에서 난 취소이고, 본문이 이미 적은 사건이라 본문에는 더하지 않았다."로 고쳤다.
- 명세 4. 기각 줄을 "든 것은 실패한 명령 하나와, 남은 브랜치를 사람이 지우는 일이다."로 고쳤다.

### 남긴 것

- 명세 1(PR 번호 고침)은 그대로 두고 PR 본문에 적는다.
- 명세 4가 든 저장소 설정(`delete_branch_on_merge`가 false이고 dev와 main은 보호 브랜치다. `gh api`로 읽었다)을 켜는 일은 사람만 할 수 있다. 사건이 기각한 거절 하나라 회고 후보로 올리지 않았고, 사용자 보고에 한 번 적는다.

### 다시 돌린 명령

고친 나무에서 `uv run ruff check .`과 `uv run ruff format --check .`을 손으로 돌렸고 둘 다 종료 0이었다. 나머지는 커밋이 부르는 pre-commit의 결과로 갈음한다(문서만 든 커밋이라 러너가 pytest를 문서 시험 여섯으로 좁힌다).

커밋 `92f5881`의 pre-commit은 통과했다. 검사 러너의 검사가 모두 Passed였고(pytest 80.7초) 인용 대조가 경고 하나를 냈다. 위 표준 축의 보고가 고치기 전의 문장("…물은 뒤에 열었다")을 옮긴 줄이고, 그 문장은 고쳐서 저장소에 더는 없다. 경고는 막지 않는다.

## PR 직전 리뷰 (병합 뒤 기록)

커밋 `92f5881` 뒤, PR을 열기 전에 돌렸다. CodeRabbit CLI는 이 컨테이너에 없어서(`which coderabbit`이 종료 1) 저장소 규칙대로 `bug-perf-review` 서브에이전트(버그·성능 축)와 내장 `/security-review`(보안 축)를 돌렸다.

### 버그·성능 축의 보고 (bug-perf-review)

범위는 base `7e7b992`, 파일 3개, 미추적 0개였고 호출은 35번이었다. 지적은 하나(Minor)였고 Critical과 Major는 없었다.

1. Minor(유효). "다음"의 마지막 줄이 다음 티켓을 이미 낡은 앞 일지의 "다음"에 맡긴다. 다음 세션이 그 줄대로 `2026-12-22-2301-group-kb-15-group-screen-text-matches-behavior.md`의 "다음"을 따라가면 11번 티켓이 다음 차례라고 읽는데, 11번은 PR 236이 열려 있어 같은 티켓을 겹쳐 시작할 수 있다. 그 일지의 "PR 232의 남은 봇 회차와 병합은 사용자의 답을 기다린다"와 root 시험이 훅에서 막힌다는 줄도 이미 끝난 일이다. diff가 바꾸지 않은 줄이지만 이번에 다시 쓴 절 안에 있다.

밀 주장 일곱은 어긋난 문장이 없었다(리뷰가 스킬 파일, 항목 파일, REST 기록을 열고 도구를 돌려 대 봤다). chore 배치 조건은 `retro` 스킬과 `next-session` 결정표에 맞았다. `queue-round-collision-after-expiry`의 6회차는 승인 줄과 도구 출력이 같았다. 실행 51117768214의 첫 시도에서 `python` 잡이 취소였다. 요청은 17:07:23Z, 다시 요청은 17:58:57Z(51분 34초)였다. `sibling_overlap.py --journal`은 종료 1이었고 PR 210은 병합된 일지를 고쳐 실었다. `delete_branch_on_merge`는 false이고 dev와 main은 보호 브랜치였다. `ruff check`와 `ruff format --check`는 리뷰가 다시 돌려 둘 다 통과했다. 대기열 항목 둘은 `tools/queue_open_rows.py`가 2회차와 11회차로 읽었고 만료할 항목이 없었다. 일지가 가리키는 파일과 절은 모두 있었다.

리뷰가 확인하지 않은 것: "48분 뒤에 풀린다"는 답, 사용자의 "응", 지우는 푸시의 HTTP 403, 병합 호출의 `sha` 인자, PR 233과 PR 234의 01:56 요청과 02:03 리뷰, 13분 9초와 12분 20초.

고친 것: "다음"의 마지막 줄을 지금 상태로 바꿨다("다음 차례인 group-kb 11번 티켓은 다른 세션이 PR 236(`feature/11-move-source-group`)으로 하고 있다(위 "병합"). 14번은 11번에 막혀 있다."). 남긴 것은 없다.

### 보안 축의 보고 (내장 `/security-review`)

내장 `/security-review`를 Skill 도구로 불렀다. 이 클론의 `origin/HEAD`는 `origin/dev`라 범위가 이 브랜치의 기준과 같다. 그 스킬의 절차대로 취약점을 찾는 하위 작업 하나를 돌렸다. 확신 8 이상의 지적은 없었고 그보다 낮은 지적도 없어, 지적마다 거짓 양성을 거르는 둘째 단계는 돌 것이 없었다.

하위 작업이 읽은 것: `git diff 7e7b992 HEAD` 전체(커밋 하나, 파일 셋)와 커밋 정보. 바뀐 것은 마크다운 기록 셋뿐이고 파일 모드도 그대로였다. 더한 줄에서 토큰·키·비밀번호의 꼴, 긴 무작위 문자열, 이메일·URL·IP·내부 호스트 이름, 숨긴 문자와 HTML을 정규식으로 찾았고 걸린 것이 없었다. 커밋의 작성자와 커미터에 개인 이메일이 없었다.

따져 보고 지적으로 올리지 않은 것: 실행 번호와 커밋 해시와 PR 번호는 공개 저장소에서 누구나 보는 값이다. `gh pr …`가 막혀 `gh api`의 REST로 병합했다는 기록은 `.claude/rules/tools.md`가 이미 적는 길이고, 병합 요청에 머리 SHA를 함께 보냈으며 병합 전에 사용자에게 물었다고 적어 가드레일을 약하게 한 것이 아니다. 취소된 잡을 다시 돌린 기록은 잡 로그로 취소인 것을 먼저 본 뒤 한 번만 돌렸다는 조건을 함께 적고, 다시 돌려도 `verify`는 그대로 통과해야 한다. 원격 브랜치 삭제가 거절된 기록은 "사람이 지운다"로 끝나고 다른 길로 지우라는 말이 없다. 글에 든 명령 가운데 적힌 그대로 쳐서 위험한 것은 없었다. 헌법 원칙 V가 기록에 남기지 말라는 셋(질문 내용, 연결 정보, 원본 문서의 내용)도 없었다.

고친 것과 남긴 것은 없다.

## 다음

- PR 235는 병합됐고 이 세션은 지시문을 내지 않았다(위 "병합"). `원격 브랜치 남음: chore/rewrap-write-failure-test-as-root`은 사람이 지운다. 클라우드 세션의 git 프록시가 지우는 푸시를 거절한다.
- CI의 `python` 잡은 평소 실행이 제한 15분에 닿아 있다(대기열 `python-job-timeout-thin-margin`). 고침이지만 `next-session` 결정표의 chore 배치 조건(회차 5 이상이거나 사용자가 순서를 올린 항목)에 들지 않아 저절로 열리지 않는다. 이 세션은 사용자에게 CI 설정은 고치지 않고 기록만 하겠다고 말해 반영하지 않았다. 이 세션은 `verify`가 빨갰을 때 `python` 잡의 결론이 실패가 아니라 취소인 것을 잡 로그로 본 뒤 실패한 잡만 한 번 다시 돌렸다(위 "병합").
- 대기열 `mutate-marker-where-line-fragment`(19회차)와 `queue-round-collision-after-expiry`(6회차. 이 세션이 5회차를 적은 뒤 doc-permission 설계 세션이 한 회차를 더했다)가 chore 배치 조건(회차 5 이상)에 든다.
- 클라우드 세션은 첫 커밋 전에 `.git/hooks/pre-commit`이 있는지 본다. 없으면 커밋이 검사 없이 만들어진다(대기열 `cloud-session-manual-setup`).
- 다음 차례인 group-kb 11번 티켓은 다른 세션이 PR 236(`feature/11-move-source-group`)으로 하고 있다(위 "병합"). 14번은 11번에 막혀 있다. 앞 일지 `2026-12-22-2301-group-kb-15-group-screen-text-matches-behavior.md`의 "다음"은 그 전의 상태라 그대로 따르지 않는다.
