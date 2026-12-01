# 03: 운영자 계정의 표와 관리 명령 둘

**What to build:** 시스템 관리자가 서버 기계에서 `rag-engine create-system-admin <계정 이름>`을 쳐 첫 운영자 계정을 만들고, 비밀번호를 잊었으면 같은 명령으로 다시 정한다(스토리 3, 5). `rag-engine rotate-signing-key`가 로그인 증표의 서명 키를 새로 바꾼다. `rag-engine migrate`가 이 기능의 표를 모두 만들고 서명 키를 넣어 둔다. 로그인 경로는 아직 없어 계정으로 로그인하는 것은 04부터다.

**Blocked by:** 01

**Status:** done

- [x] 마이그레이션 하나에 이 기능의 스키마를 모두 담는다(명세 "데이터 모델과 스키마", "티켓을 나눌 때 함께 둘 것"). 로그인 쪽 표 여섯(`operator_accounts`, `login_sessions`, `refresh_tokens`, `password_links`, `signing_keys`, `login_events`)과 `search_timings`, 동기화 기록의 `cancel_requested_at`과 `processed`, 시스템 관리자인 줄에만 거는 부분 유일 색인, `search_timings`의 시각 색인이다. 로그인 기록에서 계정으로 가는 외래 키는 두지 않는다. 마이그레이션은 줄을 넣거나 바꾸지 않는다. 번호는 dev의 마지막 마이그레이션 다음이다(티켓을 쓸 때 dev의 마지막은 0005라 0006이다). 형제 브랜치나 열린 PR이 같은 번호를 쓰면 그다음 번호로 비켜 간다. 내리기도 쓴다. 표 정의가 마이그레이션과 어긋나지 않는지 보는 시험(`tests/adapters/test_migrations.py`)이 초록이다.
- [x] 어댑터가 적는 시각은 모두 주입한 시계에서 읽고 SQL의 `now()`와 칸의 기본값을 쓰지 않는다. 저장하는 시각은 UTC다(명세 "데이터 모델과 스키마", ADR 0015).
- [x] 계정의 엔티티, 이름 규칙(영문 대문자만 소문자로 바꾼 뒤 3~32자 규칙), 비밀번호 규칙(NFKC로 정규화한 뒤 코드 포인트로 세어 8~128자, 영문 대문자·숫자·특수문자 각 1자 이상, 한글은 특수문자, 제어 문자와 짝 없는 서로게이트는 거절)을 `domain`에 둔다(명세 "운영자 계정과 비밀번호"). 규칙마다 어긋나는 입력과 맞는 입력을 시험으로 본다.
- [x] 포트 `OperatorStore`(이 티켓은 계정, 서명 키, 로그인 기록, 로그인을 모두 끊는 일까지)와 `PasswordHasher`를 `domain`에 두고, PostgreSQL 저장과 Argon2id(m=19456, t=2, p=1) 해시의 구현을 `adapters`에 둔다(명세 "층과 의존성"). 다시 해시가 필요한지를 해셔(비밀번호의 해시를 만들고 견주는 부품)가 답한다.
- [x] `argon2-cffi`와 PyJWT를 의존성으로 더한다. PyJWT의 암호 부가 묶음(`cryptography`)은 들이지 않는다(명세 "층과 의존성"). `pyproject.toml`의 import 금지 목록에 `argon2`와 `jwt`를 더하고, 목록이 열여덟에서 스물이 되므로 그 수를 적은 자리(계약의 이름과 그 위의 주석, `CLAUDE.md` 레이어 절)를 함께 고친다.
- [x] `migrate`가 스키마를 올린 뒤 기본 레코드를 보장하는 단계에서 서명 키(32바이트 난수)를 넣는다. 있으면 그대로 둔다(명세 "서명 키와 로그인을 끊는 일"). `migrate`를 두 번 돌려도 키가 그대로인 것을 시험으로 본다.
- [x] `create-system-admin <계정 이름>`의 동작은 명세 "관리 명령"대로다. 시스템 관리자가 없으면 만들고, 같은 이름의 시스템 관리자가 있으면 비밀번호를 다시 정하며 잠금과 틀린 횟수를 지우고 그 계정의 로그인을 모두 끊는다. 그 이름의 관리자가 있거나 다른 이름의 시스템 관리자가 있으면 바꾸지 않고 종료 코드 1이다. 비밀번호는 터미널이면 보이지 않게 두 번 묻고, 아니면 표준 입력의 첫 줄을 읽는다. 로그인 기록에 `system_admin_set` 한 줄을 남기고 한 계정과 접속 주소는 비운다.
- [x] `rotate-signing-key`는 새 키를 저장하고 "도는 서버는 키를 다시 읽으면 길어야 10초 안에 새 키를 씁니다. 다시 읽지 못하는 동안은 옛 키를 쓰고 서버 로그에 경고를 남깁니다"를 찍으며 `signing_key_rotated` 한 줄을 남긴다. 두 명령은 표가 없으면 "`rag-engine migrate`를 먼저 돌린다"를 찍고 종료 코드 1이다.
- [x] ②(관리 명령을 실제로 실행한다)에서 명세 Testing Decisions의 ② 항목 가운데 이 티켓의 것을 본다. 표준 입력의 비밀번호로 계정이 생긴다(로그인은 04가 본다). 같은 이름으로 다시 치면 저장소 포트로 읽은 계정의 해시가 새 비밀번호와 맞고 옛 비밀번호와 맞지 않는다. 다른 이름이면 종료 코드 1이다. 규칙에 안 맞는 비밀번호는 종료 코드 1이고 계정이 생기지 않는다. 명령의 출력에 비밀번호가 없다. `migrate`를 두 번 돌려도 서명 키가 그대로다. 두 명령이 남긴 로그인 기록의 줄(`system_admin_set`, `signing_key_rotated`)은 표에서 읽어 종류와 비운 칸(한 계정, 접속 주소)을 본다(명세 "로그인 기록". 표의 줄을 직접 읽는 시험은 어댑터 시험과 로그인 기록을 보는 시험뿐이다).
- [x] 관리 명령의 목록을 적은 자리를 고친다. `docs/constitution/tech.md`의 "관리 명령" 칸, 용어집의 "관리 명령" 항목, `.scratch/plan-head.md`의 `main.py` 줄, `README.md`의 `main.py` 줄이다(명세 "규약 문서와 낡은 문장"). `tech.md`에는 계정과 로그인의 칸(Argon2, PyJWT, 쿠키 둘 `__Host-rag_at`와 `__Host-rag_rt`)도 더하고 설치한 버전과 라이선스 원문을 확인해 적는다(명세 "규약 문서와 낡은 문장"). 헌법과 용어집과 `plan-head.md`를 고치는 초안을 사용자에게 보이고 **멈춘다**. 승인 뒤에 고치고 그 답을 Comments에 적는다. 헌법 버전을 올리기 전에 `uv run python tools/sibling_overlap.py`를 친다.
- [x] 시작할 때와 병합 직전에 두 번, `git fetch origin` 뒤 `origin/dev`의 `.scratch/backup-upgrade/plan.md`에 `**끝:**` 줄이 있는지 본다. 있으면 그 기능이 지은 백업 안내와 시험에 이 티켓의 표(비밀번호 해시, 서명 키, 접속 주소가 든 로그인 기록)를 더한다. 병합 직전에도 없으면 backup-upgrade가 뒤에 끝나는 쪽이고, 그 기능의 계획 본문이 이 표들을 이미 넘겨받아 적었으므로 그쪽이 맞춘다. 두 번 본 결과를 Comments에 적는다(명세 "티켓을 나눌 때 함께 둘 것", 기능 계획). 시작할 때 없던 `끝` 줄이 이 티켓이 도는 사이에 생기면, 그 기능의 마지막 티켓은 아직 없던 이 표들을 맞추지 못했으므로 이 티켓이 맞춘다.
- [x] 이 티켓의 PR 제목에는 느낌표를 붙인다(마이그레이션이 든 PR, ADR 0020).
- [x] 검사 넷이 초록이다.

## Comments

- 2026-12-01 **시작할 때 backup-upgrade 확인.** `git fetch origin` 뒤 `origin/dev`의 `.scratch/backup-upgrade/plan.md`에 `**끝:**` 줄이 없다(0줄). 병합 직전에 다시 본다.
- 2026-12-01 **병합 직전 backup-upgrade 확인.** 푸시 직전에 `git fetch origin` 뒤 `git grep -c -E '^\*\*끝:\*\*' origin/dev -- .scratch/backup-upgrade/plan.md`를 쳤더니 맞는 줄이 없다(0줄, 출력 없음). 시작할 때도 없었으므로 backup-upgrade가 뒤에 끝나는 쪽이고, 그 기능의 계획 본문이 이 표들을 넘겨받아 적었으므로 그쪽이 맞춘다. 병합 명령 직전에 한 번 더 쳐서 달라지면 이 줄을 고친다.
- 2026-12-01 **헌법·용어집·plan-head 승인.** 초안(tech.md의 "관리 명령" 칸에 두 명령 더하기, "운영자 계정과 로그인" 행 더하기, 용어집 "관리 명령" 항목, plan-head의 `main.py` 줄)을 보이자 사용자가 "승인, 2.0.2로"라고 답했다. `uv run python tools/sibling_overlap.py`는 형제가 쓴 가장 높은 헌법 버전을 2.0.1(02-openapi-contract-and-api-client 워크트리)로 알렸고 번호 겹침은 없었다. 그래서 헌법을 2.0.2로 올렸다(`Last Amended` 2026-12-01). 설치한 argon2-cffi 25.1.0, argon2-cffi-bindings 26.2.0, PyJWT 2.15.1은 `dist-info`의 `LICENSE` 원문과 `METADATA`가 모두 MIT다.
