# qdrant-search 16: 명령줄 평가 도구가 평가용 Qdrant를 새로 채우고, 덜 찼으면 재지 않는다 · 2026-12-30

`next-session` 지시문으로 연 클라우드 세션이다. `origin/dev` 위에 `feature/16-eval-tool-fills-qdrant`를 땄다.

## 구현

- 새 모듈 `app/eval_copy.py`가 채우기(`refill_copies`)와 판정(`check_copy_ready`)을 맡고, 포트 `VectorIndex.count_copy_marks`를 더했다. 마이그레이션, 설정, 계약은 바뀌지 않는다.
- `index`는 끝에 사본을 버리고 새로 채우고, `run`·`inspect`·`judge`는 덜 찼으면 멈춘다.

## 셀프 리뷰

범위는 base `bcdefd41`, 커밋 0개, 고친 파일 14개, 미추적 3개다.

### 표준 축 (Critical·Major 없음)

| # | 지적 | 판정 |
|---|---|---|
| 1 | `eval_run.py`의 `_check_and_evaluate` 설명이 아직 "3과 4" | 고친다 |
| 2 | `eval_judge.py` 설명의 4단계에 검색 사본 판정이 없음 | 고친다 |
| 3·4 | `_refill_search_copy`가 일을 하며 참·거짓을 돌려주고, `try`에 조립이 섞임 | 고친다. 실패를 예외로 올린다 |
| 5 | 시험이 낱말 칸의 이름만 보고 값이 실렸다고 적음 | 고친다 |
| 6 | 주석이 까닭 없는 표시를 반영을 시도한 적 없는 것으로 적었으나, 까닭을 비우는 길이 있다 | 고친다 |
| 7 | "까닭과 남은 건수"가 건수 없는 갈래까지 말함 | 고친다 |
| 8 | 주석의 "보내지 못한", "다른 데이터베이스" | 고친다 |
| 누락 시험 | `judge`의 덜 찬 사본, 색인 실패 문서가 있어도 채움 | 시험을 더한다 |
| 냄새 | 까닭 사전 둘(Repeated Switches), 판정 조건이 `CopyTarget`의 속성감(Feature Envy) | 둔다. 문장이 서로 달라 사전 둘이 필요하고, 조건은 한 곳에서만 쓴다 |
| Nit | `tests/tools/`의 헬퍼 이름이 영어 | 고친다 |

### 명세 축 (핵심 요구는 구현됨)

| # | 지적 | 판정 |
|---|---|---|
| a1 | 사본의 줄이 없거나 형식이 다를 때 "다 채우지 못했다"만 말함 | 고친다. 까닭을 가려 말한다(남은 표시가 없어 건수는 없다) |
| b | `judge` 쪽 시험이 없음 | 시험을 더한다. `judge --prune`도 막히는 것은 둔다(색인이 덜 된 때에도 판정 뒤에 지운다) |
| b | `DOES_NOT_TOUCH_CHUNKS`에 더한 한 줄이 명세가 허락한 다섯에 없음 | 둔다. 새 포트 메서드를 올리는 등록 줄이고 PR에 적는다 |
| c2 | 값 거절은 `index`를 다시 쳐도 풀리지 않음 | 고친다. 안내에 그 사실을 적는다 |
| c3·c4 | 설명의 "까닭과 남은 건수", `eval_run.py`의 "3과 4" | 고친다(표준 축 1·7과 같다) |
| d5 | `--records write`에서 Qdrant가 없으면 문서만 남고 기록이 버려짐 | 고친다. 아무것도 쓰기 전에 Qdrant가 답하는지 본다 |
| d6 | 컬렉션 목록을 사본의 줄보다 먼저 읽음 | 고친다. 줄을 먼저 읽는다(`find_lost_copies`와 같은 차례) |
| d7 | 17이 `wait_for_documents`를 표시까지 기다리게 바꾸면 `index`가 끝나지 않음 | 지금의 결함이 아니다. 17 티켓이 이미 적었고 나중에 병합하는 쪽이 맞춘다. PR에 적는다 |

### 반영

- 고친 것: 위 표에서 "고친다"와 "더한다"로 적은 것 전부다. 동작이 바뀌는 셋(까닭 가르기, 거절 안내, 문서를 넣기 전의 Qdrant 확인)은 시험을 먼저 고치거나 더해 빨강 5개를 본 뒤 코드를 고쳤다.
- 남긴 것: 냄새 둘, `judge --prune`이 막히는 것, `DOES_NOT_TOUCH_CHUNKS`의 등록 줄(PR에 적는다), 17과의 겹침(PR에 적는다). 색인 도중에 Qdrant가 죽으면 문서만 남고 `--records write`의 기록이 버려지는 좁은 길은 남는다.
- 다시 돌린 것: 평가 도구와 사본 표시 시험 358개, `ruff check`, `ruff format --check`, `pyright`, `lint-imports`가 통과했다. 전체 시험은 커밋의 pre-commit이 돈다.

## 커밋

첫 커밋은 변이 표 하나(`eval_judge_mutations.toml`)의 원문이 바뀐 줄을 가리키지 않아 멈췄다. 전체 시험을 포함한 다른 검사는 통과했다. 원문을 새 줄에 맞췄고, 시험 파일의 줄 번호 표지 넷도 고쳐 그 변이 넷이 기대대로 빨강인 것을 봤다. 둘(영구 실패, judge_model)은 이번 변경 전부터 번호가 어긋나 있었다.

## PR 직전 리뷰

클라우드 세션에는 CodeRabbit CLI가 없어 `/security-review`와 `bug-perf-review` 에이전트를 돌렸다.

### 보안(`/security-review`)

보고할 HIGH·MEDIUM 지적이 없었다. SQL, 오류 출력, 비밀 키를 보내는 곳, 옛 컬렉션을 지우는 범위, 판정기로 조각 글이 나가는 조건을 코드로 읽었고 재현 실행은 하지 않았다.

### 버그·성능(`bug-perf-review`)

Critical·Major는 없고 Minor 4건이며 모두 맞다고 봤다.

| 지적 | 판정 |
|---|---|
| 커밋된 프로브 `probe_no_answer.py`가 `check_ready`에 아직 연결 문자열을 넘긴다 | 고친다. 프로브 설명의 필요한 것에 Qdrant도 적는다 |
| 컬렉션을 만들다 거절당하면 `index`가 그 까닭을 말하지 않는다 | 고친다(시험 먼저) |
| ASCII가 아닌 Qdrant 키는 `run`에서 "설정 오류"가 아니라 스택 추적으로 끝난다 | 고친다(시험 먼저) |
| 주석 "그 문서의 값 때문에 거절하는 까닭"은 그 밖의 거절에는 맞지 않는다 | 고친다. 다시 쳐도 그대로일 수 있다는 말은 값이 잘못됐을 때만 덧붙인다 |

위 네 지적을 고친 뒤 평가 도구와 사본 표시 시험 361개, `pyright`, 변이 표 확인이 통과했다. 새 시험 3개는 고치기 전에 빨간 것을 봤다. 이 절을 담은 커밋은 pre-commit의 전체 검사를 지났다.

## 다음

계정을 바꾸기 위해 여기서 멈춘다(다른 세션이 사용자의 말로 전한 요청이다). PR을 열지 않았고 병합하지 않았다. 구현, 셀프 리뷰, PR 직전 리뷰의 반영까지 마쳤고 원격 브랜치 `feature/16-eval-tool-fills-qdrant`에 올린다. 답을 기다리던 질문, 예약 확인, PR 알림 구독은 없다. 회고(`retro`)는 돌리지 않았다.

남은 일:

1. `git fetch origin` 뒤 `origin/dev`에 뒤처졌으면 합치고, 검증 명령과 `tools/sibling_overlap.py`를 지난다. 열린 PR #337이 `vector_index.py`, `ports.py`, `test_search_copy_marks.py`를, #335가 `ports.py`를, #333이 `README.md`를 함께 고친다(2026-12-30에 봤다).
2. PR을 연다(초안 아님). 제목에 느낌표는 붙이지 않는다(마이그레이션, 설정, 계약이 바뀌지 않는다).
3. PR 본문에 적을 것: `eval-fast`가 걸린 시간이 얼마나 늘었는지(CI를 본 뒤), `DOES_NOT_TOUCH_CHUNKS`에 새 포트 메서드의 등록 줄을 더한 것, 티켓 17이 `wait_for_documents`를 바꾸면 나중에 병합하는 쪽이 `index`를 맞춰야 하는 것, 색인 도중에 Qdrant가 죽으면 `--records write`의 기록이 버려지는 좁은 길.
4. CI가 초록이면 티켓의 `eval-fast` 칸을 채우고(늘어난 시간이 잡의 상한 20분에 가까우면 상한과 까닭을 함께 고친다), `next-session` 스킬의 `merge.md`대로 병합한다.

다음 세션의 시작 프롬프트:

```
저장소 njh6803/rag-engine의 브랜치 feature/16-eval-tool-fills-qdrant를 이어받는다. docs/journal/2026-12-30-0231-16-eval-tool-fills-qdrant.md의 "다음"과 .scratch/qdrant-search/issues/16-eval-tool-fills-qdrant.md를 읽고, 남은 일(dev 맞추기, PR, CI 확인, 병합)을 한다. 구현과 리뷰는 다시 하지 않는다. 이번 요청 범위: PR과 병합까지.
```
