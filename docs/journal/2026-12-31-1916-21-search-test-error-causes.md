# 검색 시험 화면이 검색되지 않는 까닭을 말한다 (qdrant-search 21)

시각은 한국 시각이다.

이 세션은 open-session이 연 것이 아니라 사람이 손으로 열어 지시문을 붙여 넣었다. 앞 세션의 open-session이 쓰이지 않은 까닭은 모른다.

## 셀프 리뷰 표준 축 (20:19에 받음, `3cad4e25..3b51c027`, sonnet·high)

Critical·Major는 없다. 판정은 지적마다 적는다.

1. Minor `app/search.py` 모듈 독스트링: 모델이 맞지 않는 버전으로 임베딩에 실패하면 모두 `SearchUnavailable`이라고 읽혀, 차원만 다르고 서버가 멈춘 때까지 넓게 말한다. 고친다.
2. Minor `SearchFailureNotice.tsx` 머리 주석: 운영자가 할 일을 셋으로 닫아 `qdrant_refused`(알림과 로그 확인)가 빠졌다. 고친다.
3. Minor `SearchTestPage.tsx`: "지식베이스를 바꿔도 알림은 검색한 곳을 말한다"를 지키는 시험이 없다. 시험과 변이를 더한다.
4. Minor `admin_search_api.py` 503 설명: 까닭의 나열에 리랭커 실패, 색인 버전 전환, 리랭커 없는 최소 점수가 빠졌다. 고친다.
5. Nit `test_openapi_contract.py`의 `EXTENDED_PROBLEMS` 주석: 새 항목은 코드가 하나라 "코드에 따라"와 어긋난다. 고친다.
6. Nit `test_admin_search.py`의 `_set_knowledge_base` 독스트링: 최소 점수는 `migrate`가 고치는 칸이 아니다. 고친다.
7. Nit: 티켓의 "사진을 PR에 싣는다"는 PR을 열 때 싣는다.
8. Nit `probes/README.md`: 새 변이 표의 줄이 없다. 더한다.
9. 판단 Minor `_embed_query`: `except` 안에 까닭 판정이 쌓였다(`CODING_STANDARDS.md` 에러 처리). 함수로 뺀다.
10. 판단 Nit: `askedName`을 `useSearchRun`의 상태에 둘 만하다는 의견은 남긴다. 그 훅은 요청의 상태만 들고, 이름은 화면의 글에만 쓴다.

## 셀프 리뷰 명세 축 (20:22에 받음, `3cad4e25..3b51c027`)

Critical·Major는 없다. 범위를 넘은 동작은 없다고 봤다.

1. Minor 티켓 12행의 10e: 그림은 검색 조건을 접은 한 줄인데 화면은 다 펼친다. 남긴다. 접힘은 이 티켓 전부터 없던 모습이고, 화면 그림의 시작 프롬프트가 검색 시험은 "지금 실패를 알리는 자리를 그대로 쓴다"고 정했다. PR의 남긴 위험에 적는다.
2. Nit 티켓의 "사진을 PR에 싣는다": PR을 열 때 싣는다.
3. Minor `app/search.py` 독스트링: 표준 축 1번과 같다. 고쳤다.
4. Minor 503 설명: 표준 축 4번과 같다. 고쳤다.

## 셀프 리뷰 반영

- 고친 것: 표준 축 1, 2, 3, 4, 5, 6, 8, 9. `_embed_query`의 까닭 판정은 `_embedding_failure`로 뺐다.
- 남긴 것: 표준 축 10, 명세 축 1. 까닭은 위에 있다.
- 새로 쓴 사실 문장(PR 직전 리뷰가 밀어 볼 것): "버전이 지금 설치의 모델과 맞지 않아 질의를 임베딩하지 못한 것은 까닭과 글을 든 `SearchUnavailable`로 올린다"(`app/search.py`), "임베딩 서버, 리랭커, 데이터베이스, Qdrant를 쓸 수 없거나 검색 시간 한도를 넘긴 때 따위다"(`admin_search_api.py`), "검색 시험의 503은 코드가 하나지만 까닭을 가를 수 있으면 `cause`를 더 싣는다"(`test_openapi_contract.py`), "임베딩 모델과 차원은 `migrate`가 이 행에 적는다"(`test_admin_search.py`).

## PR 직전 리뷰: 버그·성능 (`bug-perf-review`, 기준 `3cad4e25`)

CodeRabbit CLI는 이 클라우드 환경에 설치돼 있지 않아 `bug-perf-review`와 `/security-review`로 대신한다.

지적 0건이다(오탐으로 닫은 것 1건). 범위 파일 21개(PNG 제외)를 모두 따라갔다고 보고했고, 셀프 리뷰를 반영하며 새로 쓴 사실 문장 넷은 어긋남이 없다고 봤다. 오탐 1건은 모델 이름이 다르면 임베딩 서버가 잠깐 멈춘 때도 모델이 바뀌었다고 답한다는 것인데, 명세가 이름이 다른 때를 맞지 않는 때로 정한 그대로다. 변이 실행, pytest, vitest는 그 리뷰가 돌리지 않았다.

## PR 직전 리뷰: 보안 (`/security-review`, `origin/dev`를 `9a779ce0`까지 합친 뒤)

지적 0건이다. 새 `cause`는 관리 API의 검색 시험에만 실리고 그 경로의 권한은 바뀌지 않았으며, MCP 도구의 오류에는 `cause`도 `detail`도 가지 않는다고 봤다. 새 응답의 글은 고정된 문장이라 Qdrant 주소, 컬렉션 이름, 키, 질의가 섞이지 않는다. 코드를 읽기만 했고 시험은 돌리지 않았다.

## PR 봇 회차 (njh6803/rag-engine#362)

- claude-review: 지적 없음.
- CodeRabbit: 연 직후의 요청이 저장소의 무료 리뷰 한도에 걸렸다. 안내는 42분 뒤에 풀린다고 했다. 이 절을 실은 커밋을 푸시한 뒤, 풀릴 때 다시 요청한다.

## 회고

후보 일곱: 승인 넷(모두 열린 항목의 회차 더하기), 기각 셋, 넘김 0. 만료할 항목은 없었다(로컬과 `origin/dev` 모두).

- 승인(회차 세기): 웹 시험 하나를 `web/apps/admin`에서 돌려 실패했다 → `web-single-test-run-from-package-dir` 3회차.
- 승인(회차 세기): 새 변이 표의 `probes/README.md` 줄을 빠뜨려 셀프 리뷰가 잡았다 → `probe-readme-row-missing` 2회차.
- 승인(회차 세기): 받은 리뷰 보고의 문장을 인용 경고를 피하려 풀어 고쳐 적었다 → `check-quotes-verbatim-paste` 38회차.
- 승인(회차 세기): `merge.md`가 Read 한 번에 다 읽히지 않았다 → `merge-md-exceeds-read-cap` 27회차(dev의 26회차 뒤에 잇는다).
- 기각: `cd`, 맨 `python3`, 긴 heredoc, 뒤처진 브랜치의 푸시는 이미 있는 훅이 막았고, 옮긴 코드의 변이 표 원문은 이미 있는 pre-commit 검사가 보는 자리다.
- 기각: 셀프 리뷰가 잡은 문장 셋(독스트링, 503 설명, 시험의 주석)과 빠진 시험 하나는 리뷰가 제 몫을 한 것이다.
- 기각: 백그라운드 커밋이 도는 중에 세션 밖의 Stop 훅이 커밋과 푸시를 요구해 턴이 두 번 더 들었다. 저장소의 훅이 아니라 여기서 고칠 자리가 없다.

## 다음

- 이 티켓은 끝났고, njh6803/rag-engine#362 의 병합은 사용자에게 먼저 묻는다.
- `qdrant-search`에 남은 티켓은 19, 20, 22, 23, 24다. 19, 20, 22, 23은 이 티켓과 나란히 연 형제이고, 24는 마지막 티켓이다.
- njh6803/rag-engine#359 가 `openapi.json`과 화면의 생성 코드를 함께 고친다. 나중에 병합하는 쪽이 두 파일을 다시 만든다.
- 중재 세션이 2026-12-31에 전한 말은 지시문에 그대로 옮긴다. 그 뒤에 달라진 것: `release-0-1` 명세는 njh6803/rag-engine#357 로 dev에 병합됐다.
