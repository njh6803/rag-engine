# 검색과 평가가 Qdrant에서 후보를 찾는다 (qdrant-search 18)

시각은 한국 시각이다.

## 한 일

- 검색(`app/search.py`)이 조각 표의 SQL 대신 15의 코드(`app/find_candidates.py`)로 Qdrant에 묻는다. 사본에 물을 수 없으면 `search_unavailable`이고, 까닭 셋의 글은 관리 API의 `detail`에만 실린다.
- 평가의 `diagnose`도 같은 코드로 묻는다. 거르는 조건이 있는 색인 벡터 검색에는 ACORN을 켠다.
- `search_timings`에 `qdrant_ms`를 더했다(마이그레이션 0017). 업그레이드 원고 `docs/release-notes/upgrade/search-from-qdrant.md`를 새로 실었다.
- 사용자의 선택에 따라, 화면에서 돌린 평가가 Qdrant를 쓸 수 없으면 일시 실패 `search_copy_unavailable`로 뒤로 미뤄 다시 한다. 관리 API의 코드 값이 하나 늘어 `openapi.json`과 화면의 API 코드를 다시 만들었다.

## 시험

- 전체 시험의 첫 실행에서 124개가 실패하고 10,643개가 통과했다. 시험 작업 프로세스 하나가 `test_cancel_evaluation`의 시험에서 멈춰, 그 프로세스를 죽여 끝냈다. 실패는 사본이 비어 있던 시험과, 마이그레이션 번호나 칸 목록을 단언한 시험이었다.
- 사본이 비어 실패한 시험에는 티켓이 허락한 준비 줄(`copy_world`, `reflect`)과 인자만 더했다. 작업자 명령 시험의 작업자는 시험용 Qdrant를 쓰게 했다. 시험 설정의 기본 Qdrant 주소는 `RAG_TEST_QDRANT_URL`이 있으면 그것이다.
- 마이그레이션 시험의 기대값(0016을 0017로, 검색 시간 표의 칸에 `qdrant_ms`)은 사용자에게 묻고 고쳤다. 오류 코드를 세는 시험(서른아홉에서 마흔)은 사용자가 고른 새 코드에 따른다.
- 변이 표 `probes/switch_search_mutations.toml`의 변이 여섯이 모두 빨개졌다. 처음에는 둘이 초록이어서(저장소에 `qdrant_ms`를 쓰지 않아도, 후보 수를 넘겨 내도 통과) 시험을 고쳤다. 원문이 옮겨 간 옛 변이 넷(`core`의 둘, `find_candidates`의 하나, `admin`의 하나)도 고쳤다.

## 셀프 리뷰

범위: base `bdc287cc`, 커밋 0개, 미추적 0개(새 파일 다섯은 `git add -N`으로 diff에 들었다). 표준 축은 sonnet·high, 명세 축은 본 세션의 모델이다.

### 표준 축 보고와 판정

Critical·Major는 없었다.

1. (Minor) `find_candidates`의 `spent`가 출력 인자다. 판정: 맞다, 시간을 답(`SearchDiagnosis.qdrant_ms`)과 `CopyMissing`에 싣게 고친다.
2. (Minor) 새 로그 시험이 실패의 까닭을 단언하지 않는다. 판정: 맞다, 까닭의 글을 단언한다.
3. (Minor) 거짓이 된 문장(`settings.py`의 후보 수 상한, `vector_index.py`의 확인 문장, `eval_breakdown.py`, `admin` 명세의 검색 시간 표, `test_errors.py`의 수). 판정: 맞다, 고친다.
4. (Minor) `admin`의 변이 표 `dashboard_mutations.toml`의 원문이 사라졌다. 판정: 맞다, 고친다. 원문 확인을 `core`와 `qdrant-search`에만 돌려 놓쳤다. 모든 기능의 표에 다시 돌린다.
5. (냄새) 같은 픽스처의 되풀이. 판정: 고친다. `unready_round_trip`은 `conftest.py`로 옮기고 `_search_copy`는 `pytestmark` 한 줄로 바꾼다.
6. (냄새) `_QueryReading.read()`가 질의를 내며 상태도 바꾸고 `picked()`가 셋 묶음을 낸다. 판정: 남김. 다시 찾을 때 마지막에 읽은 것을 쓰는 꼴이고, 쓰는 곳이 한 곳이다.
7. (Minor) 업그레이드 원고가 `backup create`를 단서 없이 안내한다. 판정: 맞다, 고친다.
8. (Nit) `diagnose` 독스트링의 `TimeoutError`, 훅 안의 단언이 비지 않았는지. 판정: 고친다.
9. (Nit) `search` 로그에 `qdrant_ms`가 없다. 판정: 남김. 티켓과 명세가 요구하지 않고, 로그 칸의 집합을 단언하는 계약 시험이 있다.

### 명세 축 보고와 판정

Critical·Major는 없었다.

1. (Minor) `judge`가 `CopyUnavailable`을 잡지 않고, Qdrant의 무응답은 까닭 없이 끝난다. 판정: 맞다, 고친다.
2. (Minor) 나눠 보내기의 색인 작업 장면 문서가 조각 하나라 나뉘지 않는다. 판정: 맞다, 조각이 200개를 넘는 문서로 고친다.
3. (Minor) 검색 길의 로그 시험이 Qdrant가 보낸 글을 보지 않는다. 판정: 맞다, 글의 표식을 내는 서버를 더한다.
4. (Minor) "두 번 돌려도 보고서의 수가 같다"를 보는 시험이 없고 `test_search_eval_copy.py`의 머리글이 남았다. 판정: 맞다, 시험을 더한다.
5. (Minor) `search-eval` 명세의 진단 후보 SQL에 표시가 없다. 판정: 맞다, 단다.
6. (Nit) 준비 줄의 허락 밖 변경(`conftest.py` 기본 주소, 작업자 명령 시험의 환경, 오류 코드 수). 판정: 단언은 바꾸지 않았고 오류 코드 수는 사용자가 고른 코드에 따른다. 사용자에게 알린다.
7. (Minor) `run_evaluation`의 일시 실패 설명과 `eval-screen` 명세의 "새로 생기는 코드 넷"에 표시가 없다. 판정: 맞다, 고친다.
8. (Nit) 일지의 변이 수, 업그레이드 원고에 Qdrant가 멈추면 검색이 오류라는 말이 없다. 판정: 맞다, 고친다.
9. (Minor) 화면 평가는 반영 대기 표시를 보지 않아, 디스크가 차거나 거절당해 사본에 빠진 문서를 "놓침"으로 세고 끝낸다. 명령줄 `run`은 이때 멈춘다. 판정: 남김. 명세가 정하지 않은 동작이라 사용자에게 알린다.
10. (Nit) 평가 중 버전이 바뀌어 컬렉션이 없으면 `index_version_changed`가 아니라 일시 실패다. 판정: 맞다, 고친다.

### 반영

- 고친 것: 표준 축의 1~5, 7, 8과 명세 축의 1~5, 7, 8, 10. 시험을 먼저 써서 빨강을 본 것은 `judge`의 까닭 메시지와 버전 전환 중의 컬렉션 없음이다. `eval-screen`의 변이 표 원문 하나도 옮겨 갔던 것을 고치고 빨강을 봤다.
- 남긴 것: 표준 축 6, 9와 명세 축 6, 9. 까닭은 위 판정에 적었다.
- 다시 돌린 것: 린트, 서식, 타입 검사, 경계가 통과했다. 모든 기능의 변이 표 원문 확인이 통과했고, 새 변이 표의 여섯과 원문을 고친 옛 변이 다섯이 모두 빨갛다. 전체 시험은 커밋의 pre-commit으로 갈음한다.

## 평가

- 평가 전용 컨테이너에서 `index`와 `run --through fused --records read`를 두 번 돌렸다. 두 보고서는 실행 시각(`meta`)만 다르다.
- `compare --gate fast`는 통과했고, 기준 보고서보다 올랐다(5위 안 적중률: 문장형 83.2%에서 91.6%, 키워드형 80.6%에서 92.3%). ADR 0046이 미리 잰 값과 같다. 벡터만의 줄은 그대로고 키워드만과 합친 뒤의 줄이 달라졌다.
- 이 클라우드 환경에서는 임베딩 컨테이너가 프록시의 인증서를 믿지 못해, 저장소 밖의 덧붙임 파일로 인증서를 넣고 돌렸다.
