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
| 푸시 | 02:00쯤 | 훅이 막았다. `origin/dev`가 한 커밋(`b9b65e0`, 문서만 든 PR 233) 앞서 있었다 |
| `origin/dev`(`b9b65e0`) 합치기 | 02:03쯤 | 충돌 한 곳. 대기열 `cloud-session-manual-setup`의 승인 줄에 두 세션이 같은 2회차를 적었다. 이 세션의 것을 3회차로 고쳐 풀었다 |

러너가 끝난 뒤 변이 표를 한 번 더 돌렸다(`PYTHONUTF8=1 uv run python tools/mutate.py .scratch/harness/probes/rewrap_write_failure_mutations.toml`). 기준선은 초록이고 변이 2 모두 기대대로 빨강이었으며 종료 0이었다.

## 갈린 곳

- 브랜치 이름. 세션이 받은 브랜치는 `claude/brave-brahmagupta-f2njrm`이었다. 저장소 규약과 커밋 검사(`tools/check_ticket.py`)가 티켓 stem을 요구해 `chore/rewrap-write-failure-test-as-root`로 이름을 바꿨다.
- git 훅. 첫 커밋이 몇 초 만에 아무 출력 없이 끝나서 `.git/hooks`를 보니 sample뿐이었다. `uv run pre-commit install`로 깔았다. 첫 커밋이 건너뛴 검사는 러너를 손으로 돌려 본다(위 표의 마지막 줄).
- Docker. 컨테이너에 데몬이 떠 있지 않아 `dockerd`를 백그라운드 작업으로 띄웠다. 테스트 PostgreSQL 이미지(`pgvector/pgvector:0.8.7-pg18-trixie`)는 Docker Hub가 두 번 429(Too Many Requests)로 거절해, 구글의 Docker Hub 미러(`mirror.gcr.io/pgvector/pgvector:0.8.7-pg18-trixie`)에서 받아 같은 이름표를 붙였다. 백그라운드 작업의 기본 시간 제한(30분)에 데몬이 꺼져 러너의 pytest가 한 번 무효가 됐고, 제한을 2시간으로 주어 다시 띄웠다.
- 대기열. `origin/dev`를 합치니 같은 문제를 적은 대기열 `readonly-permission-test-fails-as-root`가 들어왔다(PR 232가 이 세션이 시작될 즈음 병합됐다). 티켓의 대기열 줄을 그 항목으로 고치고 항목을 닫았다.
- 일지 이름. 컨테이너의 `date`(UTC)로 지은 이름 `2026-12-22-1555-…`가 같은 날의 다른 일지(한국 시각)보다 앞에 놓여, 한국 시각 `2026-12-23-0055-…`로 바꿨다.

## 회고

낸 후보 9, 승인 5, 기각 4, 넘김 0. 만료할 항목은 없었다. 아홉째 후보(같은 회차의 충돌)는 회고를 적은 뒤 푸시 직전에 `origin/dev`를 두 번째로 합치다 나서 더했다.

- 승인(회차 누적): 나란히 병합되는 두 PR이 같은 대기열 항목의 승인 줄에 같은 회차를 적어 합칠 때 충돌했다. 대기열 `queue-round-collision-after-expiry`의 5회차다. 사건은 위 "커밋 시도"의 마지막 줄이고, 충돌은 git이 알렸고 잃은 작업이 없어 손상이 아니다. 열린 항목이 이미 처방한 사건이라 회차를 센다. 다섯 번째에 이르렀지만 처방(`tools/sibling_overlap.py`)이 이 티켓의 범위 밖이라 다음 chore에 싣는다.

- 승인(회차 누적): 클라우드 컨테이너에서 손으로 맞춘 것. 대기열 `cloud-session-manual-setup`의 3회차다(처음에는 2회차로 적었다. 같은 날 병합된 PR 233의 doc-freshness 설계 세션이 2회차를 먼저 적어, `origin/dev`를 두 번째로 합치며 3회차로 고쳤다). 열린 항목이 이미 처방한 사건이라 회차를 센다. 더하는 것이고 다섯 번째 전이라 이번에는 반영하지 않는다. 그 항목의 넷 가운데 셋이 다시 났다. 커밋 훅이 없어 첫 커밋이 검사 없이 만들어졌고, 데몬이 30분 제한에 꺼져 20분 넘게 돈 pytest를 버렸고, `origin/HEAD`가 없었다. 새로 난 것은 Docker Hub의 429와 미러다(위 "갈린 곳").
- 승인(대기열): 일지 이름이 UTC로 지어졌다. `journal-name-from-container-utc` 1회차. 사건은 위 "갈린 곳"의 일지 이름이고, 고침이지만 시험 하나를 고치는 이 티켓의 범위 밖이라 다음 chore에 싣는다.
- 승인(대기열): 표지로 단언 풀이 줄의 가운데 토막을 골라도 `tools/mutate.py --check`를 지났다. `mutate-marker-where-line-fragment`이고 닫힌 `mutate-check-new-table-marker-quality`의 19회차로 잇는다. 구현 때 읽는 도구 독스트링의 지침(단언에 싣는 메시지로 고른다)을 어겨 셀프 리뷰가 잡은 사건이라 회차를 센다. 층은 검사(`tools/mutate.py`)다.
- 승인(대기열): `tests/tools/test_mutate.py`의 독스트링이 이 저장소에 없는 프로브를 근거로 든다. `test-mutate-docstring-missing-probe` 1회차. 셀프 리뷰 표준 축이 diff 밖에서 본 깨진 경로이고, 고침이지만 이 티켓의 범위 밖이다.
- 기각: 넓게 쓴 사실 문장 둘("root는 읽기 전용 파일에도 쓴다", "코드가 든 커밋이 모두 막힌다"). 셀프 리뷰의 주장 검증이 반례로 잡았다. 리뷰가 제 몫을 했다.
- 기각: 티켓에 프로브 파일 이름이 없었다. 티켓의 Comments를 쓰기 전의 상태를 리뷰가 봤고 커밋 전에 적었다.
- 기각: 훅이 그 자리에서 막거나 알린 넷(파이프 뒤의 판정, 40줄을 넘는 heredoc, 체크아웃 밖으로 가는 `cd`, 100자를 넘는 독스트링 줄).
- 기각: 브랜치 이름. 첫 턴 훅과 커밋 검사가 이미 `chore/<티켓 stem>`으로 이끈다.

일지에만 남기는 것: `tools/hook_report.py`는 돌리지 않았다. 회차가 기준에 이른 `mutate-marker-where-line-fragment`와 `queue-round-collision-after-expiry`는 새 훅이 아니라 있는 검사와 도구를 넓히는 것이고, 이 컨테이너에는 이 세션의 기록뿐이라 그 도구가 훅을 가를 자료가 없다.

## 다음

- PR의 봇 회차와 병합은 사용자의 답을 기다린다. 답이 오면 `next-session`의 `merge.md` 2(봇 회차)부터 잇는다.
- 대기열 `mutate-marker-where-line-fragment`(19회차)와 `queue-round-collision-after-expiry`(5회차)가 chore 배치 조건(회차 5 이상)에 든다.
- 클라우드 세션은 첫 커밋 전에 `.git/hooks/pre-commit`이 있는지 본다. 없으면 커밋이 검사 없이 만들어진다(대기열 `cloud-session-manual-setup`).
- 다음 차례 티켓은 앞 일지 `2026-12-22-2301-group-kb-15-group-screen-text-matches-behavior.md`의 "다음"이 적는다.
