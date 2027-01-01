# 2027-01-01 eval-screen 26: 허용하지 않은 글이 나가지 않는 것을 브라우저로 확인하고 기능을 닫는다

- 이 세션은 앞 세션의 `open-session` 이 열지 않았다. 지시문을 사람이 손으로 붙여 넣어 열었고, 왜 `open-session` 으로 열리지 않았는지는 모른다(대기열 72).

## 셀프 리뷰

범위: base `6f8117da`, 커밋 전 작업 트리와 추적하지 않는 새 파일 5개, 커밋 0개. 표준 축(sonnet, high)과 명세 축을 병렬로 불렀다.

### 표준 축 보고

Critical·Major 없음. e2e, 변이 프로브, `docker compose config` 는 돌리지 않았다.

- Minor 1: 설치 안내 19절의 두 설정이 다른 경우를 한 문장으로 적은 말에 반례가 있다(작업자에만 설정이 있으면 단추가 잠기고, 모델만 다를 때 걸어 둔 판정은 작업자의 모델로 돌고, 주소나 키만 다르면 성공할 수 있다).
- Minor 2: 16절 "새 서버에 복원하는 차례" 1단계가 `judge_api_key` 와 `compose.override.yaml` 을 옮기라 하지 않는다.
- Nit 3: "uid 10001 그룹"은 gid 10001 이다.
- Nit 4: 기능 단락의 남는 평가 목록에 "판정이 대기 중이거나 도는 평가"가 없다.
- Minor 5(판단): 티켓 26 의 "CI의 `e2e` 잡이 초록"을 돌기 전에 닫았다.
- Minor 6: `ingestDocuments`, `uploadSet` 이 인자 `leftover` 를 변형한다("출력 인자를 쓰지 않는다").
- Minor 7(냄새): "평가 시작" 걸음이 두 장면에 겹친다.
- Nit 8: `cancelRuns` 는 판정도 취소한다.

고친 것: 1은 두 설정이 어긋나는 경우를 코드(`judge_evaluation.py`, `run_evaluation.py`)와 업그레이드 원고 `evaluation-judgment.md` 의 조건대로 셋으로 갈라 적었다(PR 직전 리뷰에 밀 주장). 2는 1단계에 비밀 파일 설치가 옮길 파일 둘과 권한을 다시 주는 것을 더했다. 3은 "그룹 번호 10001"로 바꿨다. 4는 기능 단락에 더했다. 6은 지울 것을 `EvaluationScene` 클래스가 자기 상태로 갖게 했다(인자를 변형하지 않고, 걸음이 중간에 실패해도 정리한다). 8은 `cancelRunsAndJudgments` 로 바꿨다.

남긴 것: 5는 `implement` 가 PR 을 열기 전에 티켓을 닫으라 하고 `e2e` 는 PR 에서야 CI 가 돌아 그대로 둔다. `e2e` 는 필수 검사 `verify` 에 들어 빨가면 병합되지 않고, 티켓의 Comments 에 돌기 전이라고 적었다. 7은 첫 장면이 대화 상자 안의 값을 단언하며 걸음을 이어 가 두 장면이 겹치는 줄이 몇 줄뿐이라 묶지 않는다.

### 명세 축 보고

Critical·Major 없음. 범위를 넘는 동작도 없다. 전체 pytest, e2e, 정합 시험은 돌리지 않았다.

- Minor 1: 설치 안내의 "두 곳이 다르면 …" 문장이 틀렸다(표준 축 Minor 1 과 같다).
- Minor 2: 새 서버 복원 차례에 비밀 파일이 빠졌다(표준 축 Minor 2 와 같다).
- Minor 3: 판정은 저절로 돌지 않고 걸어야 하는데, 설치 안내와 기능 단락이 설정만 하면 도는 것처럼 읽힌다.
- Minor 4: 둘째 장면의 "요청 0건"은 빨강을 본 적이 없고, 읽는 순간까지만 0 임을 본다.
- Minor 5: 티켓 26 의 e2e 항목 체크(표준 축 Minor 5 와 같다).
- Nit 6: 기능 단락의 남는 평가 목록(표준 축 Nit 4 와 같다).

고친 것: 1, 2, 6은 표준 축의 반영에 든다. 3은 설치 안내 19절에 판정을 거는 세 자리를 적고 기능 단락에 "판정을 걸면"을 넣었다. 4는 허용을 켜고 판정을 걸기 바로 전에 수가 0 인지 한 번 더 보게 했고, 거부하면서 가짜 끝점에 요청을 보내는 변이를 변이표에 더했다.

남긴 것: 5는 표준 축 Minor 5 와 같은 까닭이다.

### 반영 뒤 다시 돌린 것

- e2e 코드의 prettier, eslint, tsc 통과. `tools/check_notes.py` 통과.
- 검색 평가의 두 장면(`playwright test evaluation`, `LANG=C.UTF-8`) 2 passed.
- 새로 더한 변이 2(거부하면서 요청을 보낸다)가 `Expected: 0` 으로 빨강이다. 전체 변이표(5개)는 PR 직전 리뷰를 반영해 커밋한 뒤에 한 번 돈다.

## 검사

커밋 전에 돌린 것이다.

- `ruff check`, `ruff format --check`, `pyright`, `lint-imports` 통과.
- 전체 e2e 22 passed(`LANG=C.UTF-8`, 셀프 리뷰 전의 코드). POSIX 로케일에서는 `original.e2e.ts` 의 "원본 내려받기"가 파일 이름 "download" 로 실패한다. 이 변경과 닿지 않는 컨테이너의 로케일 문제다.
- `pnpm -C web verify` 통과(시험 2,829개). 정합 시험 11개(`tests/app/test_evaluation_parity.py` 등 23 passed) 초록.
- 변이표의 처음 넷이 모두 기대한 까닭으로 빨강이다. 변이 1 은 첫 실행에서 엉뚱한 까닭(수집을 기다리던 `expect.poll` 이 던진 오류에 바로 실패)으로 빨개져, `toPass` 로 바꾸고 다시 돌렸다.

## PR 직전 리뷰

CodeRabbit CLI가 이 컨테이너에 없어 `bug-perf-review` 와 내장 `/security-review` 로 본다.

### 버그·성능 축(`bug-perf-review`, 기준 `6f8117da`, 색인의 13파일)

Critical·Major 없음. Minor 3건(유효 2, 보류 1), 오탐 2건, 성능 지적 없음. 코드를 고치지 않았고 시험과 docker 는 돌리지 않았다. 밀 주장 5개는 코드와 일치한다.

- Minor 1(유효): 폐쇄망에서 새 서버에 복원할 때, 가져온 `compose.override.yaml` 을 12절대로 새로 만들면 `secrets` 블록이 사라지고, 그대로 두면 옛 이미지 태그를 가리킬 수 있다.
- Minor 2(보류 의견): 비밀 파일의 키를 바꾸는 법이 없고 `docker compose up -d` 로는 반영되지 않을 것이다(docker 를 돌리지 않아 확인하지 못했다).
- Minor 3(유효): 0.1.0 소개 글에 끼운 문장 때문에 뒤의 "이 평가"가 관리자 페이지의 평가로 읽힌다.

반영: 셋 다 고쳤다. 1은 16절 1단계에 가져온 `compose.override.yaml` 을 새로 만들지 말고 이미지 이름만 맞추고 `secrets` 는 남기라고 적었다. 2는 `.scratch/eval-screen/probes/judge-key-secret/` 로 재어 `up -d` 뒤에는 옛 키가, `restart` 뒤에는 새 키가 보이는 것을 확인하고 19절에 적었다. 같은 프로브가 0600 `root:root` 파일은 uid 10001 이 읽지 못하고 0640 `root:10001` 은 읽는 것도 낸다. 3은 "이 명령줄 도구로 재어"로 바꿨다.

### 커밋의 첫 시도

- 첫 커밋은 pre-commit 의 `web` 검사가 `ERR_PNPM_BAD_PM_VERSION` 으로 실패해 서지 않았다. 나머지 검사는 통과했다(pytest 2194.8초). 저장소 루트에서 부른 `pnpm` 은 12.31.0 이고 `web/package.json` 은 11.24.0 을 요구한다(`tools/run_checks.py` 의 `WEB_CHECK` 는 루트에서 `pnpm -C web verify` 를 친다). 코드나 검사를 고치지 않고, 스크래치패드의 `pnpm` 덮개(`corepack pnpm@11.24.0`)를 `PATH` 앞에 둔 채 다시 커밋했다.

### 보안 축(내장 `/security-review`)

범위는 `origin/dev` 를 합친 뒤의 `origin/dev...HEAD`(커밋 `bf3dd092` 의 16파일)다. HIGH·MEDIUM 취약점 0건. 제품 코드는 바뀌지 않았다. 더한 `.env.example` 줄은 모두 주석이고 키가 비어 있으며, 프로브는 가짜 값만 쓴다. 설치 안내 19절의 키 파일은 `root:10001` 640 이고 `server` 와 `worker` 에만 붙는다. 코드를 읽어 판정했다.

### `origin/dev` 합치기

푸시하려 할 때 `origin/dev` 가 3커밋 앞서 있어(#370, #371, #373) 합쳤다(`3cd23070`, 충돌 없음). 합친 상태에서 검사 러너를 돌고 이어서 변이표 전체를 돈다.

- 합친 상태(`3cd23070`)에서 검사 러너가 모두 초록이다(pytest 2130.3초, pyright, lint-imports 등). `ruff check`, `ruff format --check`, `tools/sibling_overlap.py` 도 지났다. web 검사는 이 실행에 들지 않았고, 합치기가 `web/` 을 고치지 않았으며 합치기 전 커밋의 pre-commit 에서 초록이다(345.5초).
- 같은 상태에서 변이표 전체(5개)를 돌았다. 기준선은 초록이고 5개 모두 기대한 대로 빨강이다.
- `origin/dev` 를 두 번 더 합쳤다. 요청 이름을 422 로 거절하는 #372 를 합친 상태(`58b2fd56`)에서 검색 평가의 두 장면이 2 passed 이고 검사 러너가 모두 초록이다(pytest 2275.5초). 그 뒤 시험만 고친 #375 를 합친 상태에서는 전체를 다시 돌지 않았다. 바뀐 `tests/test_backup_restore_command.py`(23 passed)와 ruff, pyright, lint-imports, `sibling_overlap.py` 만 돌았고, 전체 pytest 는 PR 의 CI 가 본다.
