# 2026-12-29 qdrant-search 08: 검색 사본 포트와 Qdrant 어댑터, 프록시 차단

## 한 일

- `SearchCopy` 포트(일 여덟)와 그 값(`domain/search_copy.py`), 실패 까닭 여섯과 `SearchCopyError`(`domain/errors.py`), Qdrant REST 어댑터(`adapters/qdrant.py`)를 두었다. 새 의존성은 없다(ADR 0046대로 httpx로 부른다).
- `VectorIndex.list_copy_chunks`를 더했다. 티켓의 "낱말은 조각 표의 키워드 칸에서 읽어 쓴다"를 읽는 쪽이며, 200개씩 끊어 넣는 일은 11의 몫이다.
- 임베딩 서버와 리랭커의 클라이언트 네 곳을 `model_server_client` 하나로 모아 환경 변수의 프록시를 끊었다. `trust_env=False`는 `SSL_CERT_FILE`과 `SSL_CERT_DIR`도 끄므로 `httpx.create_ssl_context()`를 따로 넘긴다.
- httpx의 요청 로그를 버리는 막을 `adapters/request_log.py`로 옮겨 `service_reach.py`와 어댑터가 함께 쓴다.
- 뒤 티켓의 시험이 쓸 대역 `FaultySearchCopy`(`tests/support/search_copy.py`)와 앞머리의 컬렉션을 지우는 `make_search_copy` 픽스처를 두었다.
- 업그레이드 안내 `docs/release-notes/upgrade/model-server-proxy.md`를 썼다.

## 고치며 정한 것

- 실패 까닭의 목록 `CopyFailureReason`은 `errors.py`에 둔다. `errors.py`의 예외가 까닭을 쓰므로 `search_copy.py`에 두면 `errors → search_copy → entities → errors`로 import가 한 바퀴 돈다.
- 구현 전에 빨강을 따로 돌려 보지 않았다. 새 시험은 아직 없는 모듈이나 메서드를 써 반드시 실패하므로, 시험 실행의 차례를 아끼려고 건너뛰었다. 대신 변이 표 `.scratch/qdrant-search/probes/search_copy_mutations.toml`로 빨강을 본다.
- `service_reach.py`의 로그 막을 옮기자 `.scratch/diag-bundle/probes/reach_port_mutations.toml`의 변이 셋이 바꿀 원문을 잃었다. 새 자리 `request_log.py`의 원문으로 옮겼다(`mutate.py --check`로 원문 28곳을 확인했다).

## 첫 시험 실행(2026-12-29)

새 시험과 영향받는 시험 파일을 전용 포트의 컨테이너에서 한 번 돌렸다. 195개 통과, 3개 실패. 셋 다 제품 코드가 아니라 시험의 준비가 틀렸다. 원칙 I에 따라 시험은 고치지 않고 사용자에게 보고했다.

- `test_Qdrant의_https_주소는_SSL_CERT_FILE을_읽는다`, `test_모델_서버의_클라이언트도_SSL_CERT_FILE을_읽는다`: `SSL_CERT_FILE`에 `tmp_path` 아래 경로를 주는데, pytest가 시험 이름으로 폴더를 지어 경로에 한글이 든다. Windows의 `ssl`은 그 경로에서 `FileNotFoundError`가 아니라 `OSError: [Errno 42] Illegal byte sequence`를 냈다.
- `test_진짜_Qdrant의_답을_까닭으로_가른다[zero_dimensions-invalid-422]`: 크기 0인 컬렉션이 422일 것이라고 확인 없이 적었다. Qdrant 1.20.0은 400을 냈다(`Format error in JSON body`). 같은 컨테이너에 크기 65537을 보내니 422(`Validation error in JSON body`)였다(손으로 봤다).

변이는 위 세 시험과 무관한 16개를 돌렸다(3, 4번은 실패하는 시험을 겨눠 뺐다). 14개는 적은 표지로 빨갛고, 2개는 어긋났다. 7번은 빨간 까닭은 맞고 표지 문구가 틀렸다. 14번은 변이가 Qdrant에 없는 조건 이름을 써서 400으로 빨개졌다. 둘 다 표를 고쳤고 아직 다시 돌리지 않았다.

사용자가 세 시험의 준비를 고치도록 승인했다. 기대하는 결과는 그대로 두었다. 인증서 시험 둘은 `tmp_path` 대신 영문 상대 경로 `no-such-certificate.pem`을 주고, 422 시험은 크기 0 대신 65537을 보낸다(이름도 `too_many_dimensions`로 바꿨다).

고친 뒤 그 시험들(세부 경우까지 10개)이 통과했고, 변이 3, 4, 7, 14번이 적은 표지로 빨갰다. 이로써 변이 18개를 모두 확인했다. 14번은 남길 목록을 비우는 변이로 바꿨다.

## 셀프 리뷰

고정점 `4055edbc`, 커밋 0개. 작업 트리에서 두 축을 나란히 띄웠다. 두 축 모두 시험과 도커는 돌리지 않았다.

### 표준 축(Critical 0, Major 1, Minor 4, Nit 묶음)

- [Major] 업그레이드 안내가 지식베이스에 적힌 끝점 주소를 바꾸라고 했는데 바꿀 화면도 API도 없다. 고쳤다. 새 주소를 설정에 적고 `rag-engine migrate`를 돌리면 바뀐다고 적었다(`app/default_records.py`의 `_match_installation_values`를 읽었다). 평가 설정 `RAG_EVAL_EMBEDDING_URL`, `RAG_EVAL_RERANKER_URL`도 적었다.
- [Minor] `_send`의 `wait: bool` 인자. 고쳤다. `params`를 넘긴다. 시간 제한 인자 이름 `limit`은 `limit_seconds`로 바꿨다.
- [Minor] 대역 시험이 까닭을 단언하지 않았다. 고쳤다.
- [Minor] 시험과 대역의 설명이 "진짜 Qdrant가 낼 수 없는 답만" 지어낸다고 했다. 고쳤다.
- [Minor] `SearchCopy` 설명이 아직 없는 표시 메서드를 말했다. 그 문장을 지웠다.
- [판단] 프록시의 정적 검사가 `httpx.get()`과 `from httpx import`를 놓쳤다. 고쳤다.
- [Nit] `trust_env=False`와 `verify=`가 `tei.py`, `qdrant.py` 두 곳에 있다. 남겼다. 두 클라이언트는 머리와 기준 주소가 달라 두 줄을 위해 모듈을 늘리지 않고, 정적 검사가 `trust_env`를 본다.
- [Nit] "지식 베이스"를 용어집대로 "지식베이스"로, "끝의 시험"을 "아래 시험"으로 고쳤다.

### 명세 축(Critical 0, Major 2, Minor 2, Nit 묶음)

- [Major] 업그레이드 안내(표준 축 Major와 같은 곳). 고쳤다.
- [Major] 로그 막을 옮겨 옛 변이 표의 원문이 사라져 커밋 훅이 막힌다. 고쳤다(위 "고치며 정한 것").
- [Minor] 비밀 시험이 비밀 낱말의 번호를 보지 않고(`821478093`은 "휴가"의 번호였다) `rejected`로 거절당하는 장면이 없었다. 고쳤다.
- [Minor] 색인까지 만든 컬렉션에 다시 만들기를 부르는 시험이 없었다. 더했다.
- [Nit] 명세의 절 이름을 잘못 댔다("`SearchCopy`의 실패"는 "따르는 것과 범위"의 한 항목이다). 고쳤다. 일지의 import 고리와 빨강 문장도 고쳤다.
- 동시에 일어나는 일: 같은 문서의 넣기와 지우기를 두 작업자가 겹쳐 하면 문서가 사본에서 빠질 수 있다. 어댑터의 몫이 아니라 사본 잠금을 두는 11의 몫이다(티켓 11에 사본 잠금이 있다).

## 다른 PR의 CI 실패

PR [njh6803/rag-engine#301](https://github.com/njh6803/rag-engine/pull/301)의 CI 실행 52414252317 첫 시도에서 `python` 잡이 `tests/tools/test_hook_push_behind_main.py`의 `test_dev의_유무를_조회하다_시간을_넘기면_재지_않는다`로 빨갰다(`dev 조회가 시간을 넘긴 뒤 고른 기준: dev`, 1 failed, 9722 passed). 이 세션이 `gh run view 52414252317 --attempt 1 --log-failed`로 읽었다. 두 번째 시도는 통과했다. 대기열 `git-timeout-test-race`의 4회차로 적었다.

## PR 직전 리뷰(커밋 전)

`coderabbit-review` 서브에이전트가 CodeRabbit CLI 0.7.5(`--include-untracked --base-commit 744bfb21`)를 돌렸고 끝까지 돌았다(`Seat: not assigned`). 27개 파일을 봤고 빠진 것은 없다. 시험과 도커는 돌리지 않았다. 지적 2건, Critical과 Major는 0건이다.

- [Minor, 고침] `httpx.Timeout`은 단계마다 시간을 재 `check_access()`의 1초가 요청 전체의 1초가 아니다. 명세는 "닿는지만 물을 때는 1초"이고 부르는 쪽에 넘긴 문장이 없어 어댑터에서 고친다. 답을 0.1초마다 한 바이트씩 보내는 서버로 시험을 먼저 써 빨강(`DID NOT RAISE`)을 보고, 모든 요청에 `asyncio.timeout`을 걸어 초록(같은 파일 46개 통과)을 봤다.
- [Minor, 오탐] `tests/conftest.py`의 정리 루프에서 `aclose()`를 `finally`로 보장하라는 지적. 픽스처의 사본은 모두 진짜 시험 Qdrant의 키를 써 Qdrant가 고장 났을 때만 정리가 실패하고, 컬렉션 앞머리가 시험마다 달라 남아도 섞이지 않는다.

커밋 직전에 `origin/dev`(c372c89b)까지 따라잡았다. 충돌은 대기열 `review-report-journal-lag`의 회차 한 줄뿐이었다.

## 커밋 검사와 PR 봇(PR 317, 헤드 e0157ee)

- 커밋의 pre-commit은 18:11부터 18:33까지 22분이 걸렸고 모든 검사가 통과했다(`pytest` 1328초). CI도 모든 잡이 초록이었다.
- claude-review: Critical, Major, Minor 지적이 없었다. [Nit, 남김] `trust_env=False`와 `verify=`가 `tei.py`와 `qdrant.py` 두 곳에 있다. 검토도 세 번째 부르는 곳이 생기면 모으라고 했다(아래 "다음").
- CodeRabbit: 무료 리뷰 한도에 걸려 PR에서는 리뷰하지 않았다. 커밋 전에 돌린 CodeRabbit CLI가 1초 제한을 고치기 전의 같은 파일들을 봤다.

## 회고

후보 여섯. 승인(회차 더하기) 2, 기각 4, 넘김 0. 새 대기열 항목은 없다. 만료할 항목은 작업 폴더와 `origin/dev` 두 곳 모두 없었다.

- 승인: 셀프 리뷰 보고를 받은 턴에 일지로 옮기지 않았다. 대기열 `review-report-journal-lag` 32회차(이미 있는 지침을 어긴 사건. 31회차는 먼저 병합된 eval-screen 10이 적었다).
- 승인: 업그레이드 안내가 코드를 따라가 보지 않은 절차를 적었다. 대기열 `guide-outcome-claimed-without-running` 2회차(열린 항목이 처방한 사건). 새 문장은 `_match_installation_values`를 읽고 썼다.
- 기각: 크기 0 컬렉션이 422라고 확인 없이 적은 시험, 한글 임시 경로를 Windows의 `ssl`이 못 연 시험. 둘 다 시험 실행이 그 자리에서 알렸다.
- 기각: 변이 표의 표지 하나와 변이 하나를 잘못 적었다. `mutate.py`의 표지 점검이 잡았다.
- 기각: 로그 막을 옮겨 옛 변이 표의 원문이 사라졌다. 커밋 훅(`mutate.py --staged`)이 막는 것이다.
- 기각: 구현 전에 빨강을 돌려 보지 않았다. 이로 생긴 실수나 비용이 없었다.

## 다음

- 08이 병합되면 `qdrant-search`에서 막힌 것이 없는 티켓은 02, 04, 09인데 셋 다 이미 다른 세션이 하고 있다(2026-12-29에 `git worktree list`와 `gh pr list`로 봤다. 02는 워크트리, 04는 PR 316, 09는 PR 311). 11은 10이, 10은 09가 남아 막혀 있다.
- 11을 하는 세션: 조각을 200개씩 끊어 넣는 것과, 두 작업자의 넣기와 지우기가 겹치지 않게 하는 사본 잠금은 11의 몫이다.
- `httpx` 클라이언트를 세 번째 자리에서 만드는 티켓은 `trust_env=False`와 `verify=`를 `tei.py`, `qdrant.py`와 함께 한 곳으로 모은다.
- 사용자가 다음 작업은 새 세션을 열지 말고 클라우드 세션에서 진행할 지시문으로 달라고 했다.

