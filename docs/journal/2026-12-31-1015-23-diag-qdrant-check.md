# 2026-12-31 qdrant-search 23: 진단 묶음의 Qdrant 점검

- 이 세션은 open-session이 연 것이 아니다. 지시문의 첫 줄이 반각 `/implement`이고 작업 폴더에 `.claude/skills/implement/SKILL.md`가 있으므로, 사람이 새 클라우드 세션을 열고 지시문을 붙여 넣었다. 앞 세션의 open-session이 이 세션을 열지 못한 것인지 처음부터 쓰이지 않은 것인지는 모른다(대기열 72).

## 셀프 리뷰 (기준 0c3517a4, 커밋 전 작업 트리)

### 명세 축 보고

Critical·Major 없음. 원인 문장 여섯은 명세 표와 글자가 같고 `copy_usable`은 옛 `_usable_copy`와 같은 판정이다.

1. [Minor] 15의 메모 "그 함수를 고친다"와 달리 `find_copy_block`은 독스트링만 바뀌었고, 고르는 규칙 `choose_copy_block`만 함께 쓴다.
2. [Minor] diag-bundle 명세의 47행("일곱 줄"), 197행(색인 점검의 둘), 314행(지연 단계 넷)에 바뀜 표시가 없다.
3. [Minor] 비밀 키가 실제로 전송된 묶음에서 키의 글자가 없는지 단언하는 시험이 없다.
4. [Nit] 기존 시험의 변경 둘(`test_diag_checks.py`의 `ValueError` 조건, `test_search_copy_marks.py`의 목록)이 "인자만 더한다" 밖이다.
5. [Minor] `adapters/qdrant.py`의 "버전이 아닌 글은 싣지 않는다"가 거짓이다. 정규식이 아무 낱말이나 받는다.
6. [Nit] `index_check` 독스트링이 조건 둘만 적는다.
7. [Nit] `probe`의 "예외를 올리지 않고"의 반례: `http://xn--a:1`은 `InvalidCodepoint`를 올린다.
8. [Nit] 독스트링이 대시보드와 같은 `choose_copy_block`을 쓴다고 적었는데, 대시보드 티켓 20은 아직 짓지 않았다.

### 표준 축 보고

Critical·Major 없음. 변이 표는 저장소 사본에서 돌려 11개 모두 기대대로였다.

1. [Minor] `with_search_copy: bool`(과 시험의 `silent_after_health: bool`)이 "불리언 플래그 인자를 만들지 않는다"에 걸린다.
2. [Minor] 보고를 읽는 곳이 셋이 됐는데 `create_diag_bundle.py`와 `diag_index.py`의 글은 두 곳만 적는다.
3. [Minor] diag-bundle 명세 314행과 47행의 표시 누락(명세 축 2와 같다).
4. [Minor] `probe`의 뒤 두 요청은 httpx가 이름을 다시 푼다. 첫 조회만 답하는 DNS에서는 결과가 2초에 나와도 Runner가 12초에 닫혔다.
5. [Minor] `diag_qdrant.py` 모듈 독스트링: 키 다름은 적힌 까닭으로도 낸다. "대시보드와 같은"은 티켓 20이 아직 없다.
6. [Minor] 버전 정규식(명세 축 5와 같다).
7. [Nit] `check_qdrant`의 `shield` 설명을 밟는 시험이 없다.
8. [Nit] `tests/support/search_copy.py`의 주석은 그 시험이 `ProbedSearchCopy`를 쓴다고 적었는데, 서버·명령 시험에는 맞지 않는다.

냄새(판단): [Minor] `_UnreadableSearchCopy`의 상속(Refused Bequest), [Nit] `(current, building)` 순회의 반복, [Nit] `copy_usable`의 세 인자.

### 반영

고친 것.

- 표준 1: `with_search_copy` 플래그를 없애고 `list_knowledge_base_reports_with_search_copy`를 따로 두었다. 시험의 `silent_after_health`는 답할 경로의 표로 바꿨다.
- 표준 2: 보고를 나눠 쓰는 곳 셋을 `create_diag_bundle.py`와 `diag_index.py`의 글에 적었다.
- 표준 3, 명세 2: diag-bundle 명세 47행, 197행, 314행에 바뀜 표시를 달았다.
- 표준 4: `probe` 독스트링의 약속을 이름 풀기가 아예 멈춘 설치의 경우로 좁히고, 첫 조회에만 답하는 DNS의 경우를 적었다. 코드는 그대로다.
- 표준 5, 명세 8: `diag_qdrant.py` 독스트링에서 "대시보드와 같은"을 지우고 키 다름을 적힌 까닭으로도 안다고 적었다.
- 표준 6, 명세 5: 버전 정규식을 숫자 마디의 꼴로 좁혔다. 시험이 먼저 빨강이었다.
- 표준 7: 점검만 취소하는 시험을 더하고 `shield`를 빼는 변이(12번)로 빨강을 보았다.
- 표준 8: 지원 코드의 주석을 고쳤다.
- 명세 3: 키를 실제로 보내는 서버 시험과, 틀린 키로 진짜 Qdrant에 묻는 명령 시험에서 키의 글자가 없는지 본다.
- 명세 6: `index_check` 독스트링에 검색 사본 조건을 더했다.
- 명세 7: `probe`가 `idna`의 `ValueError`를 결과로 바꾼다. 시험이 먼저 빨강이었다.
- 냄새: `(current, building)` 순회를 `KnowledgeBaseCopy.versions`로 모았다.

남긴 것과 까닭.

- 명세 1(15의 메모): `find_copy_block`은 고치지 않았다. 티켓의 체크박스는 "결과 코드 넷과 고르는 차례"를 함께 쓰라고 하고 `choose_copy_block`을 부른다. 적힌 까닭은 색인 점검과 함께 한 번 읽는 보고에서 모은다.
- 명세 4: 기존 시험의 목록 둘에 새 코드와 새 메서드의 이름을 더했다. PR 본문에 적는다.
- `_UnreadableSearchCopy`의 상속: 주소를 읽지 못하는 설치 한 경우이고 `aclose`를 그대로 쓴다.
- `list_copy_failure_reasons`와 까닭 모으기가 두 벌인 것, `copy_usable`의 세 인자: 판단 항목이라 두었다.

다시 돌린 명령: `ruff check`, `ruff format --check`, `pyright`, `lint-imports`가 0으로 끝났다. `tests/standalone`을 뺀 관련 시험 파일 1707개 시험이 통과했고 변이 표 12개가 기대대로였다. 전체 시험은 커밋의 pre-commit이 돈다.

첫 커밋은 pre-commit의 변이 표 검사가 막았다. 다른 티켓의 표 셋(`diag_create`, `diag_index`, `find_candidates`)의 원문 넷이 이 티켓이 고친 줄을 가리켰다. 지금 코드에 맞춰 고치고 네 변이가 기대대로인 것을 다시 보았다. 전체 시험과 타입 검사는 그 커밋 시도에서 통과했다.

티켓은 점검의 차례를 단언하는 시험을 먼저 고치라고 했는데, 위치 번호로 확인하는 일부 시험은 코드를 고친 뒤 빨강을 보고 고쳤다.

## PR 직전 리뷰

CodeRabbit CLI가 이 환경에 설치돼 있지 않아 `bug-perf-review`와 내장 `/security-review`로 대신했다.

### bug-perf-review 보고 (기준 9a779ce0, PNG를 뺀 44개 파일. pytest는 돌리지 않음)

1. [Major, 유효] `adapters/diag_create_command.py`: `SSL_CERT_FILE`에 없는 경로나 PEM이 아닌 파일을 적은 설치에서 `diag create`가 `FileNotFoundError`나 `SSLError`로 끝나고 묶음을 쓰지 못한다. `QdrantSearchCopy` 생성자의 `httpx.create_ssl_context()`가 원인이고, 대체 객체 `_UnreadableSearchCopy`도 같은 생성자를 부른다.
2. [Minor, 유효] `app/admin_knowledge_bases.py`: 만드는 중인 버전의 조각 수를 세지만 읽는 곳이 없다.
3. [Minor, 보류] `adapters/postgres/vector_index.py`: 조각 세기의 `FILTER (WHERE document_id IN (하위 질의))`는 표시가 아주 많으면 느려질 수 있다(어림이고 재지 않았다).

새로 쓴 문장 여섯은 코드와 맞다고 판정했다. 다만 버전 정규식은 `1.0-SuperSecretKey1234` 꼴의 뒷말(20자까지)을 받는다. 보고는 이것을 오탐으로 분류했다(설정한 주소의 서버가 키를 일부러 버전에 되돌려야 한다).

### 반영

- 지적 1: 고쳤다. 시험 `test_인증서_설정이_깨진_설치에서도_묶음을_쓴다`(없는 파일, PEM이 아닌 파일)가 먼저 빨강이었다. 진단 묶음이 받는 포트를 `probe` 하나뿐인 `SearchCopyProbe`로 좁혀 대체 객체의 상속을 끊었고, 객체를 만들 때의 `OSError`도 받는다. 앞의 셀프 리뷰에서 상속을 남긴다고 한 판단은 이것으로 없어졌다.
- 지적 2와 3: 남겼다. 재지 않은 성능 걱정이라 티켓 24(23을 선행으로 둔다)의 '다시 재기'에 넘겼다.
- 버전 정규식의 뒷말: 고치지 않았다. 리뷰의 분류대로, 설정한 주소의 서버가 키를 일부러 버전에 되돌려야 하는 경우다.

`bug-perf-review`를 돌린 동안 두 번째 커밋의 pre-commit이 돌고 있었고, 지적 1을 고치려고 그 커밋을 끝나기 전에 멈췄다.


다시 돌린 명령: `ruff check`, `ruff format --check`, `pyright`, `lint-imports`가 0으로 끝났다. 검색 사본과 진단 묶음에 닿는 시험 1103개가 통과했고, 고친 코드에 맞춰 바꾼 변이 하나가 기대대로였다. 전체 시험은 커밋의 pre-commit이 돈다.

### /security-review 결과 (커밋 b4b8819d)

High와 Medium 지적은 없었다. 서브에이전트 하나가 코드를 읽기만 했고 시험이나 프로브는 돌리지 않았다. 본 것은 키가 가는 주소(리다이렉트와 프록시를 따르지 않고, 닿아 보는 요청에는 키를 싣지 않는다), 주소의 사용자 정보와 질의가 묶음에 실리는지, 오류 글, 서버가 준 버전 글(정규식에 맞는 것만 싣는다), 새 SQL, 권한이다. 지적이 없어 거르는 단계의 서브에이전트는 띄우지 않았다.

## 회고

낸 후보 6, 승인(회차로 셈) 3, 기각 3, 넘김 0. 이 세션에서 반영한 것은 없고 새 항목도 없다. 만료할 항목도 없었다.

1. 승인(회차). 전체 검사가 2393초를 돈 뒤에야 변이 표의 낡은 원문을 알렸다. `precommit-mutations-after-tests` 28회차. 커밋 전에 `tools/mutate.py --staged`를 치면 1초 안에 알 수 있었는데, `implement` 스킬이 시키는 대로 고친 코드를 겨누던 표를 모두 보지 않고 이 티켓의 표만 봤다.
2. 승인(회차). `merge.md`가 Read의 한 번 상한을 넘었다. `merge-md-exceeds-read-cap` 26회차.
3. 승인(회차). 느린 표면 시험 일부를 구현 뒤에 고쳤다. `surface-tests-after-implementation` 24회차.
4. 기각. 깨진 `SSL_CERT_FILE`에서 `diag create`가 죽는 결함: PR 직전 리뷰가 제 몫을 했고 시험을 더해 고쳤다. 더할 새 판단 기준은 아니다.
5. 기각. 일지의 인용 경고 3건: 이미 있는 검사가 그 자리에서 알렸고 고쳤다.
6. 기각. `git commit ...; echo` 꼴로 백그라운드에 걸어, 실패한 커밋의 알림이 종료 코드 0으로 왔다. 로그를 읽어 바로 알았고 잃은 것이 없다.

## 다음

- 이 티켓의 PR 병합은 사용자에게 먼저 묻는다.
- `qdrant-search`의 티켓 19, 20, 21, 22는 다른 세션에서 나란히 돌고 있다. 24는 19부터 23까지를 선행으로 둔다.
- 진단 묶음이 지식베이스 보고를 읽는 시간은 재지 않았다. 티켓 24의 `## Comments`에 넘겼다.
- `tests/standalone`(이미지를 지어 도는 시험)은 이 컨테이너에서 이미지 빌드가 실패해 확인하지 못했다. CI의 잡이 본다.
- 원격 브랜치 남음: `feature/14-switch-waits-for-copy`, `feature/18-switch-search-to-qdrant`(git 프록시가 삭제 푸시를 HTTP 403으로 거부했다).
- 중재 세션이 2026-12-31에 전한 말: 첫 정식 릴리스 0.1.0의 `release-0-1` 명세는 사용자의 PC 세션이 브랜치 `docs/release-0-1-spec`에서 쓰고 있고 아직 병합되지 않았다. 다음 작업을 고를 때 그 명세를 열지 말고, 이어지는 티켓 나누기도 그 명세가 병합되기 전에는 시작하지 않는다. 이 말은 다음 지시문이나 인계에도 그대로 옮긴다.
- 위 말에 덧붙인다. 그 명세는 이 브랜치를 작업하는 동안 `dev`에 병합됐다(커밋 3cad4e25, #357).
