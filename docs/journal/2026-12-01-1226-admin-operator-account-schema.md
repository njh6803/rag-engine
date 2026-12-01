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

**PR 직전 리뷰에 밀 주장(이번에 새로 쓴 사실 문장)**

- "이 메서드는 계정 줄의 잠금을 스스로 잡지 않는다. 비밀번호를 다시 정하며 부르는 쪽은 `lock_account`나 `lock_system_admin`으로 그 줄을 잠근 같은 트랜잭션 안에서 불러, 끊는 도중에 새 로그인이 끼어들지 못하게 한다"(`ports.py`의 `end_logins_of`).
- "그 글은 UTF-8로 바꾸지 못하므로(`UnicodeEncodeError`) 틀린 비밀번호로 다룬다"(`password_hasher.py`의 `verify`).
- "유일 제약(이름이 기본 키, 시스템 관리자 부분 유일 색인)의 위반만 충돌이다. CHECK나 NOT NULL 위반은 코드의 잘못이라 그대로 올린다"(`operator_store.py`).
