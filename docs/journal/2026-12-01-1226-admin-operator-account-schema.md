# admin 03: 운영자 계정의 표와 관리 명령 둘 · 2026-12-01

`admin-web-skeleton`을 병합한 뒤 `next-session`이 낸 지시문으로 연 세션의 기록이다(Sonnet 5.5 / high). 시작 프롬프트는 `/implement .scratch/admin/issues/03-operator-account-schema-and-commands.md`이고, 브랜치는 `feature/03-operator-account-schema-and-commands`, 작업은 같은 이름의 워크트리다. 나란히 도는 티켓은 02(openapi 계약)다.

## 한 것

- 마이그레이션 0006 하나에 로그인 쪽 표 여섯(`operator_accounts`, `login_sessions`, `refresh_tokens`, `password_links`, `signing_keys`, `login_events`)과 `search_timings`, `sync_records`의 `cancel_requested_at`·`processed`를 담았다. 시스템 관리자인 줄에만 거는 부분 유일 색인이 있고, 시각은 칸의 기본값 없이 어댑터가 주입한 시계에서 읽는다. 내리기도 썼다.
- `domain`에 엔티티, 이름 규칙, 비밀번호 규칙(`operators.py`)과 포트 `OperatorStore`·`PasswordHasher`를 두고, `adapters`에 Postgres 저장(`operator_store.py`)과 Argon2id 해시(`password_hasher.py`)를 두었다. 유스케이스는 `app/system_admin.py`와 `app/signing_key.py`다.
- `migrate`가 서명 키를 넣고(있으면 그대로 둔다), `create-system-admin <이름>`과 `rotate-signing-key`를 `main.py`에 더했다. 표가 없으면 "`rag-engine migrate`를 먼저 돌린다"를 찍고 종료 코드 1이다.
- `argon2-cffi`와 PyJWT를 더하고 import 금지 목록을 열여덟에서 스물로 넓혔다(`pyproject.toml`, `CLAUDE.md`).
- 승인받은 문서 고침: `tech.md`의 "관리 명령" 칸과 새 "운영자 계정과 로그인" 행, 용어집의 "관리 명령", `plan-head.md`, `README.md`, 헌법 2.0.2. 사용자가 초안을 보고 "승인, 2.0.2로"라고 답했다. 업그레이드 원고 `upgrade/operator-account-schema.md`도 썼다.
- backup-upgrade 확인(시작): `origin/dev`의 그 기능 계획에 `**끝:**` 줄이 없었다. 병합 직전에 다시 본다.

## 셀프 리뷰(`/code-review`, 기준 dd8517b, 수정 16개·미추적 13개·커밋 0개)

### 표준 축 보고(Critical·Major 없음)

- Minor, 불리언 플래그 인자: `operator_store._read_account(..., lock=)`.
- Minor, 실패 분기마다 같은 `print`와 `return 1`을 되풀이하는 `main.py`.
- Minor, 실패 시험이 까닭까지 단언하지 않는 곳 둘.
- Minor, `add_account`의 `except IntegrityError`가 독스트링의 "유일 제약 위반"보다 넓다(CHECK·NOT NULL 위반도 충돌로 읽는다).
- Nit, 업그레이드 원고가 `processed`를 "처리한 문서 수"로 적었다(명세는 "처리를 마친 파일의 수").
- Minor, `README.md` 구조 목록이 낡았다(alembic 판 목록이 0004까지이고 새 모듈 다섯이 없다).
- 냄새(판단): `LoginEvent` 생성 되풀이, `generate=` 인자를 쓰는 곳이 없음(Speculative Generality), `_PASSWORD_RULE_TEXT`가 8자·128자를 직접 적음, `bootstrap.py`의 표 점검 SQL, 이름 `_nothing`, 시험 도우미 중복(`_run` 세 파일).
- 이상 없음: 금지 목록 20개와 "스물" 문구, 표 수 20, 인용 문장 글자 그대로, 라이선스 MIT 셋(`dist-info`).

### 명세 축 보고(Critical 없음, Major 1)

- **Major** `Argon2PasswordHasher.verify`가 짝 없는 서로게이트가 든 글에서 `UnicodeEncodeError`를 낸다. 명세는 "견줌에서 난 인코딩 오류도 틀린 비밀번호로 다룬다"이다. 04의 로그인 본문은 규칙 검사를 거치지 않으니 500이 될 수 있다.
- (d) 두 `create-system-admin`이 시스템 관리자가 없을 때 동시에 돌면 뒤진 쪽이 부분 유일 색인에서 충돌해 종료 코드 1이다(계정이 둘 생기지는 않는다). 같은 이름으로 동시에 돌면 뒤진 쪽이 "다른 계정이 만들어졌다"고 알린다.
- (d) `end_logins_of`는 계정 줄 잠금을 스스로 잡지 않는다. 포트 독스트링에 그 전제가 없다.
- (d) 시각을 해시와 잠금 대기 앞에서 한 번 찍으므로 기록 시각이 커밋보다 앞설 수 있다.
- (b) 티켓에 없는 `CHECK` 넷(`kind`, `tier`, `key_length`, `single_row`)과 색인 셋, 명령 시험이 표를 직접 읽는 곳(명세 542줄은 직접 읽기를 어댑터 시험과 로그인 기록 시험으로 한정한다).

### 판정과 반영

**고친 것**

- Major, 서로게이트: `verify`가 `UnicodeEncodeError`도 `False`로 돌린다. 시험 `test_짝_없는_서로게이트가_든_비밀번호와_견주면_오류가_아니라_거짓이다`를 먼저 쓰고 빨간 것을 본 뒤 고쳤다.
- `add_account`는 `psycopg.errors.UniqueViolation`일 때만 충돌로 읽고 CHECK·NOT NULL 위반은 그대로 올린다(독스트링과 맞춘다).
- 불리언 플래그 `_read_account(lock=)`를 없애고 `get_account`·`lock_account`·`lock_system_admin`이 각자 문장을 짓고 `_one_account`만 공용으로 둔다.
- `main.py`의 `_PASSWORD_RULE_TEXT`가 길이를 `PASSWORD_MIN_LENGTH`·`PASSWORD_MAX_LENGTH`에서 읽는다.
- 포트 `end_logins_of`의 독스트링에 "계정 줄 잠금을 스스로 잡지 않으니 부르는 쪽이 같은 트랜잭션에서 잠근다"를 적었다.
- 업그레이드 원고의 `processed`를 "처리를 마친 파일의 수"로 고쳤다. `README.md` 구조 목록에 0006과 새 모듈 다섯을 더했다.

**남긴 것과 이유**

- 같은 이름으로 `create-system-admin` 둘이 동시에 돌 때 뒤진 쪽의 안내가 "다른 계정이 만들어졌다"로 나온다. 계정이 둘 생기지는 않고 다시 치면 재설정으로 끝나며, 동시 실행은 시스템 관리자가 서버 기계에서 한 명이 치는 명령이라 드물다. 시험은 두지 않았다.
- 시각을 해시와 잠금 대기 앞에서 한 번 찍는 것: 막히는 전환이 없고 비교할 시각이 서로 모순되는 읽는 쪽이 아직 없다(로그인은 04부터). 04가 `revoked_at`과 `logged_in_at`을 견주는 자리를 쓸 때 다시 본다.
- `main.py`의 실패 분기 `print`와 `return 1` 되풀이, 시험이 까닭까지 단언하지 않는 곳 둘, `LoginEvent` 생성 되풀이, `generate=` 인자(시험이 난수 대신 고정 값을 넣으려 둔 틈이라 둔다), `_nothing` 이름, 시험 도우미 중복(`_run` 세 파일): Minor·Nit이고 같은 실수의 다섯 번째가 아니라 대기열 회차로 세지 않았다.
- 티켓과 명세에 없는 `CHECK` 넷(`kind`, `tier`, `key_length`, `single_row`)과 색인 셋(`login_sessions.account_name`, `refresh_tokens.session_id`, `password_links.account_name`): 명세는 표와 칸과 색인을 만든다고만 하고(320줄) 이 둘을 따로 정하지 않는다. 구현 판단으로 두었다. `CHECK`는 명세의 표 설명(단계 둘, 서명 키 한 줄)을 데이터베이스에서 지키려는 것이고, 색인 셋은 로그인 한 건과 계정으로 줄을 찾는 칸이다. 로그인 기록의 종류 `CHECK`는 열네 가지를 고정하므로 15번째 종류가 생기면 마이그레이션이 든다. 사용자가 범위 넘침으로 보면 뺀다.
- 명령 시험이 `signing_keys`·`login_sessions`·`operator_accounts`를 직접 읽거나 심는 곳(명세 542줄은 직접 읽기를 어댑터 시험과 로그인 기록 시험으로 한정한다): 줄 수와 끊김을 세는 메서드가 포트에 없다. 시험만 쓰는 메서드를 포트에 더하지 않으려고 직접 읽었고, 로그인 한 건의 표를 쓰는 티켓이 그 포트를 더하면 이 시험을 포트로 옮길 수 있다.
- 용어집이 피하라는 "관리자 계정"이라는 말을 명령 출력의 "그 이름의 관리자 계정이 이미 있다"에서 쓴다: 티켓의 문장이 "그 이름의 관리자"이므로 출력만 "그 이름의 관리자"로 맞추려면 시험과 출력을 함께 바꿔야 한다. 다음 회고 후보로 넘긴다.
- 고친 `add_account`의 CHECK 위반을 그대로 올리는 가지는 시험이 없다. `OperatorTier` 열거형이 CHECK에 걸리는 값을 못 만들게 막아, 포트로는 그 위반을 만들 수 없다.

**다시 돌린 것**

- 리뷰 반영 뒤 `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`, `uv run lint-imports`가 모두 종료 코드 0이다. 손으로 친 시험(해셔, 저장소, 마이그레이션 둘, 도메인, 관리 명령 둘, 전체 계획표)이 초록이다.
- 리뷰 전에 돈 전체 검사 러너(`tools/run_checks.py`)는 시험 6138개 가운데 둘이 빨갰다. 하나는 `.scratch/plan.md`가 티켓 상태(`done`)와 어긋난 것이라 `tools/plan_table.py`로 다시 만들어 고쳤다. 다른 하나(`test_admin_pull_source_stuck_calls`의 `test_답하지_않는_것으로_기억된_원천과는_기다리지_않고_글자로_견준다`)는 xdist로 나눠 돈 부하 아래의 시간 단언이고, 홀로 돌리면 모두 초록이다. 이 변경이 닿지 않는 파일이다.
- 커밋의 pre-commit이 전체 러너를 다시 돌린다. 그 결과는 커밋 뒤에 적는다.

## PR 직전 리뷰(커밋 b52eb70)

- **CodeRabbit CLI는 돌지 못했다.** 설치(0.7.5)와 로그인은 되어 있고 좌석은 `Seat: not assigned`(Free)다. `coderabbit review --agent --include-untracked --base origin/dev` 실행을 Claude Code 권한 분류기가 `Sensitive Information Leakage`로 막았다(코드를 외부 서비스로 보내는 일이다). 우회하지 않았고 다시 시도하지 않았다. CLI의 지적은 0건이 아니라 없음이다. 그래서 규정의 대체인 `bug-perf-review`와 내장 `/security-review`를 돌린다. CLI를 쓰려면 사용자가 `Bash(coderabbit review:*)` 허용 규칙을 더해야 한다.
- 같은 에이전트가 이번에 새로 쓴 세 문장을 코드로 대 봤고 모두 맞았다.
  - `end_logins_of`는 `app/system_admin.py:86` 한 곳에서만 불리고, 그 호출은 `lock_system_admin()`이 같은 이름의 줄을 돌려준 가지의 같은 트랜잭션 안에 있다(`FOR UPDATE`).
  - `verify`는 짝 없는 서로게이트(`a\ud800b`, `\udc80`), NUL, 1천만 자, 빈 글, 깨진 해시에서 예외 없이 `False`다. `hash("a\ud800b")`는 `UnicodeEncodeError`지만 `validate_password`가 먼저 막아 `set_system_admin`에서는 닿지 않는다. 해시의 매개변수를 비정상으로 고친 경우는 재지 못했다.
  - `add_account`: 같은 이름과 둘째 시스템 관리자는 `OperatorAccountConflict`이고, CHECK(`tier="x"`)와 NOT NULL(`created_at=None`)은 어댑터를 거치지 않은 직접 삽입에서 `error.orig`가 각각 `CheckViolation`·`NotNullViolation`인 것을 쟀다(`UniqueViolation`이 아니다). 어댑터 가지가 그 오류를 그대로 올리는 것은 코드를 읽어 확인했다. 이름에 NUL이 들면 `DataError`가 올라오지만 `validate_account_name`이 먼저 걸러 정상 경로에는 닿지 않는다.
- 지적은 Critical·Major·Minor 모두 0건이다. 에이전트가 짚은 참고: 잠금이 새 로그인을 막으려면 로그인 쪽도 같은 줄을 잠가야 하고(04가 짚을 일), 로그인 본문의 비밀번호에 길이 상한이 필요한지 04에서 본다(이번 변경의 결함은 아니다).

- **`/security-review`(취약점 찾기 하위 작업 하나): 지적 없음.** 거짓 양성 걸러내기 하위 작업은 걸러낼 지적이 없어 띄우지 않았다. 읽은 범위는 `main.py`·`bootstrap.py`·`tables.py`·`unit_of_work.py`·`ports.py`의 diff 구간과 새 파일 일곱(`system_admin.py`, `signing_key.py`, `operators.py`, `password_hasher.py`, `operator_store.py`, 마이그레이션 0006)이다. 시험·문서·`uv.lock`·`pyproject.toml`은 읽지 않았고 `engine.py`·`env.py`는 `hide_parameters`를 grep으로만 봤다. 확인한 것: 모든 SQL이 바인딩 값이고 f-string SQL은 `_operator_tables_ready` 하나인데 모듈 상수만 끼운다. 계정 이름은 `fullmatch`로 걸러진다. 시스템 관리자 하나는 부분 유일 색인과 `FOR UPDATE`가 지킨다. 서명 키는 `secrets.token_bytes(32)`이고 출력·기록·예외 글에 실리지 않는다. 엔진이 `hide_parameters=True`라 DB 오류 글에 해시나 키가 실리지 않는다.

- **`bug-perf-review`(커밋 b52eb70, 파일 30개): Critical·Major 없음, Minor 둘과 Nit 둘.** 시험 DB에 임시 데이터베이스를 만들어 대 봤다. 동시 실행(같은 이름, 다른 이름 모두 하나만 만들어지고 진 쪽이 `OperatorAccountConflict`, 계정은 하나), 서명 키의 `ensure` 둘과 `rotate`의 교차(한 줄 `(id=1, 32바이트)`로 모임), 0006의 내리기와 다시 올리기(계정 줄이 있어도 된다), 제약 이름 규약, 종류 `CHECK` 열네 값이 `LoginEventKind`와 같음을 확인했다. 표 정의와 DB의 `compare_metadata` 맞대기와 터미널에서 `getpass` 두 번 묻는 길은 대 보지 못했다. 밀 주장 세 문장은 이 에이전트의 호출문에 적지 않아 문장별로 재지 못했다(본 세션의 빠뜨림이다). 그 세 문장은 CodeRabbit 에이전트가 이미 대 봤다.
  - **고쳤다. Minor, 표준 입력의 인코딩.** `PYTHONUTF8`을 끈 윈도 한글판은 표준 입력을 cp949로 읽어 UTF-8 비밀번호(`Passw0rd한글`)를 "제어 문자와 짝 없는 서로게이트" 위반으로 거절했고, 규칙을 통과하는 글이면 다른 비밀번호로 저장될 수 있다. 표준 입력이 `io.TextIOWrapper`이면 UTF-8로 맞춰 읽는다. 시험 `test_표준_입력의_인코딩이_UTF_8이_아니어도_비밀번호를_UTF_8로_읽는다`를 먼저 쓰고 빨간 것을 본 뒤 고쳤다.
  - **고쳤다. Minor, 빈 표준 입력의 안내.** `docker compose exec -T`처럼 입력이 없을 때 "8자 이상, 대문자…" 규칙 네 줄이 나왔다. 읽은 글이 빈 문자열(EOF)이면 "표준 입력에서 비밀번호를 읽지 못했다. 아무것도 바꾸지 않았다"를 찍고 종료 코드 1이다. 빈 줄(`"\n"`)은 비밀번호 규칙 위반으로 그대로 둔다. 시험을 바꿔 안내 문구와 "규칙" 문구가 없는 것을 단언하고 빨간 것을 본 뒤 고쳤다.
  - **고쳤다. Nit, `signing_keys.id`가 SMALLSERIAL.** 마이그레이션과 `tables.py`에 `autoincrement=False`를 걸고, 시험 `test_서명_키의_번호는_시퀀스가_아니라_부르는_쪽이_넣는다`를 더했다(옛 모양에서 빨간 것을 본 뒤 되돌렸다).
  - **남긴다. Nit, 안내문의 `~ㅂ니다` 체.** 이 문장은 명세와 티켓이 글자 그대로 정했다(rotate의 "도는 서버는 키를 다시 읽으면…"). 고치려면 명세와 티켓 05를 함께 고친다.
  - **남긴다(참고).** 터미널의 `getpass`에서 EOF나 Ctrl-C가 트레이스백으로 끝난다. 비밀번호가 글에 실리는 경로는 아니고 쓰는 일이 드물다. 시각을 해시 앞에서 찍는 것(위에서 남긴 것과 같다).

**PR 직전 리뷰에 밀 주장(이번에 새로 쓴 사실 문장)**

- "이 메서드는 계정 줄의 잠금을 스스로 잡지 않는다. 비밀번호를 다시 정하며 부르는 쪽은 `lock_account`나 `lock_system_admin`으로 그 줄을 잠근 같은 트랜잭션 안에서 불러, 끊는 도중에 새 로그인이 끼어들지 못하게 한다"(`ports.py`의 `end_logins_of`).
- "그 글은 UTF-8로 바꾸지 못하므로(`UnicodeEncodeError`) 틀린 비밀번호로 다룬다"(`password_hasher.py`의 `verify`).
- "유일 제약(이름이 기본 키, 시스템 관리자 부분 유일 색인)의 위반만 충돌이다. CHECK나 NOT NULL 위반은 코드의 잘못이라 그대로 올린다"(`operator_store.py`).
- 표준 입력 인코딩을 고치며 새로 쓴 문장(`main.py`의 `_read_new_password` 독스트링): 표준 입력은 UTF-8로 읽는다. 브라우저가 비밀번호를 UTF-8로 보내므로 시스템 기본 인코딩(PYTHONUTF8을 끈 윈도 한글판의 cp949)으로 읽으면 같은 글이 다른 비밀번호로 저장된다.
- 마이그레이션의 주석: "한 줄뿐이라 `id`는 부르는 쪽이 1로 넣는다. 기본 키가 시퀀스(SMALLSERIAL)가 되지 않게 한다"(`0006`의 `signing_keys.id`).

## 승인

`tech.md`의 "관리 명령" 칸과 새 "운영자 계정과 로그인" 행, 용어집의 "관리 명령", `plan-head.md`의 `main.py` 줄, 헌법 버전의 초안을 보이고 멈췄다. 사용자의 답은 "승인, 2.0.2로"다. `sibling_overlap.py`는 형제(02 워크트리)가 쓴 가장 높은 헌법 버전을 2.0.1로 알려 2.0.2로 올렸다. 두 PR이 헌법 `README.md`와 `tech.md`를 함께 고치므로 나중에 병합하는 쪽이 글자 충돌을 푼다.

## PR 132의 검사와 봇

- PR 132(기준 브랜치 dev)의 검사는 `python`, `web`, `image`, `standalone`, `eval-fast`, `eval-full`, `ticket`, `verify`, `claude-review`가 모두 성공이었다. 커밋의 pre-commit은 둘째 커밋의 첫 시도에서 부하 아래의 시간 단언 시험 다섯(`test_admin_pull_source_stuck_calls` 넷, `test_first_round_trip` 하나)이 빨갰고, 홀로 돌리면 21개가 모두 초록이라 같은 커밋을 다시 쳐 통과했다. 그때 파이썬 프로세스가 27개 떠 있었다.
- CodeRabbit은 한도(`Review rate limited`)로 리뷰하지 않았다. 이 PR의 CodeRabbit 판정은 PR 직전의 CLI 리뷰가 아니라(그것도 권한 분류기가 막았다) 대체 둘(`bug-perf-review`, `/security-review`)이다.
- claude-review 첫 회차: Minor 하나, Nit 하나(코멘트 하나, 인라인 0개).
  - Minor, `rotate-signing-key`의 안내가 서버의 동작("길어야 10초 안에 새 키를 씁니다", "서버 로그에 경고")을 약속하는데 서버 쪽은 이 PR에 없다. 보류한다. 그 문장은 티켓 03이 글자 그대로 정했고 서버가 키를 다시 읽는 일은 같은 기능의 05(`05-login-refresh-and-signing-key-reload`)가 짓는다. 받는 쪽인 05의 수락 기준이 이미 서버의 다시 읽기(10초)와 실패했을 때의 경고 로그를 짓고 시험으로 보므로(12·13번째 칸) 따로 항목을 더하지 않았다. 05가 병합되기 전에 이 기능만 릴리스되면 그 사이의 안내문은 거짓이다. 05 전에 릴리스가 나가는 것을 막는 장치는 찾지 못했다.
  - Nit, `_set_system_admin`의 `except` 셋이 같은 출력과 종료 코드를 되풀이한다. 위 표준 축에서 같은 지적을 Minor로 남겼다(둘째 회차부터는 Critical·Major만 고친다).

## 회고

후보 여섯을 냈다. 승인 하나, 넘김 하나, 기각 넷이다. 승인과 넘김은 둘 다 대기열에 새 항목으로 적었다. 대기열은 `uv run python tools/queue_open_rows.py`를 로컬과 `--ref origin/dev` 둘로 돌렸고 만료할 항목은 둘 다 없다.

- **후보 1. CodeRabbit CLI 실행을 권한 분류기가 막았다. 판정: 넘김.** 해결하려면 `Bash(coderabbit review:*)` 허용 규칙을 더해야 하는데, 권한 허용을 넓히는 일과 사람만 할 수 있는 일(권한 부여)에 든다. 이 저장소의 `.claude/settings.json`에는 `coderabbit` 허용 규칙이 없다(grep으로 확인했다). 항목 `coderabbit-cli-allow-rule-missing`(`사람 몫:`)을 새로 썼고 1회차다. 이 세션은 사용자에게 되묻지 않는 이어가기였으므로 질문은 병합 뒤 마지막 보고에서 한 번 한다. 사용자의 답은 아직 없다.
- **후보 2. 셀프 리뷰를 반영하며 새로 쓴 사실 문장을 `bug-perf-review` 호출문에 나열하지 않았다. 판정: 승인.** 사건은 위 "PR 직전 리뷰"에 적은 대로다. `code-review` 6단계 1이 이미 시키는 일을 빠뜨렸으므로 회차로 센다. 층은 지침을 더하는 것이 아니라 에이전트 정의가 호출문에 밀 주장 절이 없음을 보고 첫 줄에 드러내게 하는 쪽이다. 더하는 것이라 다섯 번째에 반영한다. 항목 `pre-pr-review-brief-omits-pushed-claims`를 새로 썼고 1회차다. 같은 길의 CLI 쪽 빈틈인 `pre-pr-review-cli-gaps`(2회차)와는 처방이 달라 잇지 않고 서로 가리킨다.
- **후보 3. 부하 아래의 시간 단언 시험이 두 번 빨갰다(`test_admin_pull_source_stuck_calls`, `test_first_round_trip`). 판정: 기각.** 사용자가 2026-11-15에 이 종류를 닫힌 채 두기로 했다(메모 `project-load-time-test-class-left-closed`). 새 사례는 일지에만 적고 대기열에 잇지 않는다. 이번 사례는 위 "PR 132의 검사와 봇"에 적었다.
- **후보 4. 훅이 heredoc 40줄 초과, 맨 `python`, 워크트리 가드를 막았다. 판정: 기각.** 훅이 그 자리에서 막았고 안내대로 `Write`·`uv run python`·단순 명령으로 바꿔 돌았다. 가드가 제 일을 했다.
- **후보 5. 손으로 친 `pytest`가 시험 DB 환경 변수가 없어 실패했다. 판정: 기각.** `CLAUDE.md` 검증 명령 줄이 그 준비를 이미 안내한다. 지침을 읽지 않고 쳐서 생긴 일이고, 같은 실수가 쌓였다는 사건이 이 세션에 없다.
- **후보 6. 일지 문장이 명세가 정하지 않은 `CHECK`·색인을 명세가 정한 것처럼 적었고, 05가 새 항목을 필요로 한다고 잘못 적었다. 판정: 기각.** 리뷰가 잡기 전에 본 세션이 근거를 열어 읽다가 알아채 고쳤다(티켓 05가 서버의 다시 읽기와 경고 로그를 이미 짓는다). 근거를 끝까지 열고 쓰라는 지침(`code-review` 6단계 1)이 이미 있고 이번에는 리뷰에 닿기 전에 스스로 잡았다.

대기열에 잇거나 더한 것: `coderabbit-cli-allow-rule-missing`(새 항목, 1회차, 사람 몫), `pre-pr-review-brief-omits-pushed-claims`(새 항목, 1회차). `review-report-journal-lag`는 이번 세션에서 보고를 받은 턴에 일지로 옮기지 못한 사건이 없어 회차를 더하지 않았다.

## 다음

- 이 PR(132)은 검사가 모두 초록이다. 이 다음 단계는 병합이고, 병합은 `merge.md` "워크트리에서 병합할 때"대로 이 세션이 한다(`git fetch origin` 뒤 `origin/dev`가 이 브랜치에 들었는지 보고, backup-upgrade의 `끝` 줄을 다시 본다).
- 02(PR 131, 브랜치 `feature/02-openapi-contract-and-api-client`)는 이 기록을 쓰는 지금 열려 있다. 이 PR이 먼저 병합되면 `.scratch/plan.md`와 헌법 `README.md`·`tech.md`의 글자 충돌은 02 쪽이 푼다. 02가 먼저 병합되면 이 PR이 풀고 `uv run pytest tests/test_plan_status.py`를 다시 돈다.
- 다음 티켓은 02와 03이 모두 병합된 뒤에 나란히 연다. `04-cookie-login-and-request-checks`(막힘: 02, 03)와 `07-sync-cancel-and-progress`(막힘: 02, 03)는 둘 다 병합된 뒤이고, `08-document-overall-status-and-list-filters`와 `09-folder-list-and-group-names`(막힘: 02)는 02만 병합되면 열린다. 05는 04 뒤다. 02가 아직 병합되지 않았으면 지시문을 내지 않고 그 사실을 보고한다.
- 04가 알아야 할 것: `end_logins_of`는 계정 줄 잠금을 스스로 잡지 않으니 로그인 쪽도 같은 줄을 `FOR UPDATE`로 잠가야 비밀번호 재설정 도중 새 로그인이 끼어들지 못한다. 로그인 본문의 비밀번호에는 규칙 검사가 걸리지 않으므로 길이 상한이 필요한지 본다. `verify`는 짝 없는 서로게이트가 든 글도 예외 없이 `False`다. 시각을 해시 앞에서 한 번 찍는 것은 `revoked_at`과 `logged_in_at`을 견주는 자리에서 다시 본다.
- 05가 알아야 할 것: `rotate-signing-key`의 안내문("길어야 10초 안에 새 키를 씁니다", "서버 로그에 경고")이 약속하는 서버 동작은 05가 짓는다. 05가 병합되기 전에 이 기능만 릴리스되면 그 사이의 안내문은 거짓이다. 막는 장치는 찾지 못했다.
- 남긴 것: 명령 출력 "그 이름의 관리자 계정이 이미 있다"의 "관리자 계정"은 용어집이 피하라는 말이다. 티켓 문장이 "그 이름의 관리자"라서 시험과 출력을 함께 바꿔야 해 이번에는 두었다. 용어집의 말로 맞추는 작은 고침이 필요하다.
- 사용자에게 한 번 물을 것: `Bash(coderabbit review:*)` 허용 규칙을 더할지(`coderabbit-cli-allow-rule-missing`).
- 주 체크아웃(`C:/project/rag-engine`)은 `git worktree list`에서 dev의 `dd8517b`로 이 PR을 병합하기 전이다. 병합한 뒤에도 주 체크아웃은 갱신하지 않는다(워크트리에서 병합할 때의 규약).
