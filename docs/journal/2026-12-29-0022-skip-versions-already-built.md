# qdrant-search 02: 이미 맞게 만든 조각은 다시 만들지 않는다 · 2026-12-29

`next-session` 지시문으로 연 세션이다(나란히 여는 3 중 2). `tidy-checkouts`는 묶음의 첫 세션 몫이라 돌지 않고, 워크트리 `.claude/worktrees/02-skip-versions-already-built`에 먼저 들어가 `origin/dev`(`f289adca`)에서 브랜치를 땄다.

## 구현과 시험

- "이미 맞게 만든 버전"을 고르는 규칙을 새 모듈 `app/built_versions.py`에 모으고, 색인 작업이 조각을 만들기 전과 쓰기 직전(행을 잠근 뒤)에 같은 규칙을 부른다. 복구(`restore_chunks`)는 옛 설정의 조각이 돌아오면 작업을 넣는다. 포트에는 `VectorIndex.has_old_settings_chunks`를 더했다.
- 티켓의 첫째 조건("저장해 둔 파싱 결과를 그대로 썼고")은 이번 시도가 파싱하지 않았는지만 보면 모자랐다. 파서 버전이 바뀌어 다시 파싱한 시도가 임베딩에서 일시 실패하면, 다음 시도는 새 파싱 결과를 그대로 써서 옛 파서의 조각을 건너뛴다. 색인 상태를 파싱 결과보다 먼저 썼는지도 보게 하고 시험을 더했다.

## 셀프 리뷰

`/code-review`. 기준 `f289adca`, 커밋 0개, 미추적 3개. 두 축 모두 pytest와 DB는 돌리지 않았다(무거운 실행의 차례를 기다리는 중이었다).

**표준 축** (Critical 0, Major 1, Minor 5, Nit 2)

| 지적 | 판정 |
|---|---|
| Major. 복구가 작업을 넣는 경우가 늘었는데 수집·복구 API의 설명과 `ingest.py` 독스트링이 옛 조건을 적고 있다 | 고친다. 계약 파일과 웹 클라이언트를 다시 만든다 |
| Minor. `core` 명세의 "거부된 판까지 모든 대상 판을 다시 한다"에 바뀐 곳 표시가 없다 | 고친다 |
| Minor. `_Parsed.reused`는 갈래를 고르는 불리언 칸이라 열거로 둔다(`CODING_STANDARDS.md`) | 고친다 |
| Minor. `built_versions.py` 독스트링의 "조건은 다섯"과 시각 검사가 어긋나 보인다 | 고친다 |
| Minor(판단). 다시 파싱한 뒤 일시 실패한 문서를 지웠다 복구하면, 복구가 새 시각의 `indexed`를 써서 옛 파싱의 조각을 건너뛴다 | 남긴다. 복구가 작업을 넣지 않아 지금도 옛 파싱의 조각이 남는 길이고, 다음 재색인이 새로 만든다. 색인 상태에 파싱의 버전을 적는 칸이 없다 |
| Minor. 다시 파싱 시험이 첫 시도의 실패를 단언하지 않는다 | 고친다 |
| Minor. 시험 도우미 `_old_settings`와 `_enqueue`가 다른 시험 파일과 겹친다 | 남긴다. 옮기려면 허락받지 않은 시험 파일을 함께 고친다 |
| Nit. `_restored_state` 독스트링, 일지의 바꿔 말한 따옴표 | 고친다 |

**명세 축** (Critical 0, Major 1, Minor 2, Nit 2)

| 지적 | 판정 |
|---|---|
| Major. 낱말만 다시 뽑는 재색인이 파서를 올린 뒤에도 현재 버전의 옛 조각을 복사하고, 건너뛰기가 그 조각을 맞게 만든 것으로 본다 | 고침. 복사는 맞게 만든 현재 버전에서만 한다(`read_copy_sources`가 `built`를 받는다). 시험을 더했다 |
| Minor. 다시 파싱한 뒤 일시 실패한 문서의 삭제·복구(표준 축과 같다) | 남김 |
| Minor. `core` 명세 138행의 표시 누락(표준 축과 같다) | 고침 |
| Nit. 명세는 "현재 버전에는 대기를"이라고 적었는데, 옛 설정의 조각이 만드는 중인 버전에만 있으면 현재 버전은 성공이다 | 남김. 현재 버전의 조각이 멀쩡한데 '대기'를 쓰면 작업자가 그 버전을 다시 임베딩한다. PR 본문에 적는다 |
| Nit. `built_versions.py` 머리의 "실패한 버전만 새로 만든다"에 반례가 있다 | 고침(문장을 지웠다) |

반영: 표준 축 Major의 API 설명은 `ingest_models.py`, `admin_models.py`, `admin_document_api.py`, `ingest.py`, `restore_document.py`를 고치고 `openapi.json`과 웹 클라이언트를 다시 만들었다. `_Parsed.reused`는 `_ContentOrigin` 열거로 바꿨다. 정적 검사(ruff, pyright, lint-imports)는 통과했다.

## 시험

중재 세션의 차례를 받아 DB를 포트 45434에 띄우고 돌렸다(04:51~05:08).

- 구현 세 파일(`index_document.py`, `restore_chunks.py`, `keyword_copy.py`)만 `HEAD`로 되돌린 코드에서 새 시험 파일은 8 실패, 5 통과였다.
- 고친 코드에서 `tests/app tests/contract tests/server tests/adapters`는 3 실패, 4330 통과였다(15분 51초).
- 실패 1건은 새 시험 `test_다시_파싱한_시도가_일시_실패해도_…`의 준비 잘못이었다. `ingest_and_index`는 작업을 도는 채로 남기는데, 이 시험은 시각을 한 시간 옮겨서 담당 기록이 만료된 수집 작업이 새 작업보다 먼저 꺼내졌다. 수집 작업을 끝내 두도록 준비만 고쳤고 단언은 그대로다. 고친 뒤 새 시험 파일은 13 통과였고, `built_versions.py`에서 파싱 시각 조건 한 줄만 뺀 코드에서는 이 시험 하나만 실패했다(05:10~05:11).
- 실패 2건은 `tests/app/test_reindex_failures.py`의 임베딩 호출 수 단언이다. 티켓이 허락한 여섯 밖이라 고치지 않고 사용자에게 물었고, 사용자가 승인했다("응"). 기대 호출 수를 하나씩 줄이고(`+2`를 `+1`로, `+3`을 `+2`로) 그 위 주석만 고쳤다.

## PR 직전 리뷰

`coderabbit-review`. `coderabbit review --agent --include-untracked --base origin/dev`가 끝까지 돌았다(파일 22개, 지적 3건, `Plan: Free`, `Seat: not assigned`). 서브에이전트가 직접 읽다가 2건을 더 냈다. Critical과 Major는 없다.

| 지적 | 판정 |
|---|---|
| Minor(CodeRabbit). 새 시험 두 곳의 `== [False] * len(new)`는 조각이 0개여도 통과한다 | 고침. 앞에 `assert new`를 두었다 |
| Minor(직접). 임베딩 모델을 바꿔 작업자가 쓰지 않는 현재 버전에 복구가 '대기'를 적으면 지워 줄 작업이 없어 '수집 중'에 머문다 | 고침. 그 버전(`unservable_current_ids`)에는 성공을 적고 시험을 더했다. 이 변경이 새로 만든 결함이다 |
| Minor(직접). 복구가 색인 상태의 시각을 새로 적어, 파싱보다 먼저 쓴 상태를 가려내는 판정이 풀린다 | 남긴다. 파서를 올림, 임베딩 일시 실패, 재시도 전에 삭제, 같은 내용으로 복구가 겹쳐야 한다. 앞의 셀프 리뷰에서 "다음 재색인이 새로 만든다"고 적은 것은 낱말만 다시 뽑는 재색인에는 맞지 않는다. 그 재색인은 옛 조각을 복사한다. 청킹이나 임베딩을 바꾼 재색인은 새로 만든다. 고치려면 색인 상태나 조각에 파싱의 버전을 적는 칸(마이그레이션)이 든다 |
| 오탐(CodeRabbit major). `keyword_copy.py`가 옛 내용의 조각이 든 현재 버전에서 복사한다 | 맞게 만든 버전은 상태의 해시가 문서 해시와 같아야 하고 상태와 조각은 같은 작업 단위에서 쓴다 |
| 오탐(CodeRabbit major). 읽기에 실패한 문서를 복구 뒤 다시 읽지 않는다 | 다시 읽을지는 `_is_reusable`이 정하고 이 변경이 손대지 않았다 |

되돌릴 조각이 없는 버전에 '대기'를 적는 기존 길에도 둘째 지적과 같은 모양이 있다(이 변경 전부터). 이 PR에서는 고치지 않는다.

리뷰를 반영한 뒤의 확인(차례를 받아 16:21부터): 복구에서 `and version.id not in unservable`만 뺀 코드에서 새 시험 `test_채울_수_없게_된_현재_버전의_옛_설정_조각을_복구하면_대기를_적지_않는다`는 `pending`이 `indexed`가 아니라며 실패했고, 되돌린 코드에서 새 시험 파일은 14 통과였다. `pnpm -C web verify`는 통과했다(시험 2185개).

첫 커밋 시도(1552초)는 pytest, web, pyright를 통과하고 변이 표 검사에서 막혔다. 이 변경이 표 네 개의 원문 여섯 개가 가리키던 줄을 바꿨다. 다섯은 원문만 새 줄로 옮겼다. 하나(`core`의 `reindex_mutations.toml`)는 해시를 견주던 줄이 `built_versions.py`로 옮겨 가서, `keyword_copy.py`의 맞게 만든 버전 조건을 빼는 변이로 바꾸고 이름을 "복사가 맞게 만든 버전인지를 보지 않는다"로 고쳤다.

고친 여섯은 `tools/mutate.py`로 돌렸고 모두 기대대로 빨강이었다(495초, 기준 `3ac91926`에 이 변경을 얹은 작업 트리). 번호는 `delete_restore_mutations.toml` 13, 15, 16, `reindex_mutations.toml` 10, `retries_mutations.toml` 27, `restore_document_mutations.toml` 10이다.

## dev 합치기와 마무리

- 커밋하기 전에 `origin/dev`가 8커밋 앞서 있었다(`f6d4e359`). 브랜치에 커밋이 없어 변경을 stash에 두고 앞으로 당긴 뒤 다시 얹었고 충돌은 없었다. `index_document.py`의 dev 쪽 변경은 평가 도구 칸 둘뿐이다.
- 커밋 차례를 기다리는 동안 dev가 5커밋 더 나갔다(`3ac91926`, 재색인 기록을 더한 qdrant-search 03 포함). 같은 방법으로 다시 합쳤고 충돌은 없었다. 겹친 파일 넷(`openapi.json`, 웹의 `openapi.ts`, `ports.py`, `vector_index.py`)은 자동으로 합쳐졌다. 생성물 둘을 다시 만들어 차이가 없는 것, API 작업 수가 시험의 87과 같은 것, 정적 검사(ruff, format, pyright, lint-imports)와 `sibling_overlap.py`가 통과하는 것을 봤다.
- dev가 5커밋 더 나가(`5aa371cb`, qdrant-search 04와 08 포함) 커밋 전에 다시 합쳤다. 충돌은 이 티켓 파일의 Comments 하나였고 양쪽을 살렸다. 티켓 04가 이 티켓에 넘긴 요구(옛 설정의 조각으로 검색되던 문서를 복구해 또 실패하면 `reindex_misses`에 다시 센다)는 `tests/app/test_reindex_misses.py`에 시험을 더해 본다.
- "쪽 번호 없이 읽은 한글 문서"는 새로 만든다는 조건은 그 개념을 짓는 hwp-binary 18의 수용 기준에 넘겼다.
- 함께 도는 09(잠그는 차례)는 `index_document.py`, `restore_chunks.py`, `vector_index.py`를 함께 고친다. 아직 PR이 없어 09가 나중에 병합하며 맞춘다.
