# qdrant-search 05: 문서 목록과 문서 화면의 한 줄 (2026-12-29)

- 이 세션은 앞 세션의 open-session이 연 것이 아니다. 사람이 손으로 열어 next-session 지시문을 붙여 넣었고, 앞 세션이 열지 못했는지 쓰지 않았는지는 모른다(대기열 72).

## 구현과 시험

- 서버는 `domain.entities.DocumentNotice`의 값 셋을 `admin_queries`의 `_notice`에서 고른다. 검색이 보는 버전(`_visible_indexes`)의 조각만 본다. 조각 수와 옛 설정 여부는 `summarize_chunks` 하나로 함께 읽고, `missing_by_model`은 조각이 없을 때만 `is_missing_by_model`로 읽는다.
- `indexStatusText`(문서 화면의 지식베이스 칸)는 현재 버전을 색인 상태가 아니라 지금 든 조각으로 가른다. 그래서 색인에 실패한 현재 버전은 "색인에 실패했습니다"가 아니라 "검색됩니다"나 "검색되지 않습니다"다(그림 6a, 6b, 6c). 만드는 중인 버전의 글은 그대로다.
- 그림 10c는 좁은 폭에서도 긴 글을 그렸다. 명세와 티켓이 좁은 폭에는 짧은 글을 쓰라고 적어 글을 따랐다.
- 문서 표는 좁은 폭(768px 미만)에서 카드 모양이 된다. 배지를 제목 옆에 올리려고 좁은 폭에서만 상태 칸의 상자를 `display: contents`로 없앤다. 갱신 시각은 그림의 날짜만이 아니라 지금 화면의 `월-일 시:분`을 그대로 둔다.
- "옛 설정으로 검색 중"의 시계 아이콘은 부품 패키지에 없어 앱의 `atoms/HistoryIcon.tsx`로 그렸다(`CircleDashed`의 선례).
- 시험을 먼저 썼다. 새 서버 시험은 `DocumentNotice`가 없어 모으는 데서 실패했고, 기존 `tests/server/test_admin_api.py`의 두 단언은 새 칸이 없어 실패했다(명세 "Testing Decisions"대로 새 값으로 먼저 고쳤다). 웹 시험은 화면을 고치기 전에 15개가 실패하고 151개가 통과했다.
- 새로 쓴 `test_문서_조회는_내용이_바뀌어_또_실패한_문서를_모델_때문이라고_하지_않는다`는 처음에 준비가 틀려 실패했다. 문서가 하나뿐이라 재색인이 통째로 실패해 새 색인으로 바뀌지 않았다. 성공하는 문서를 하나 더하고 단언은 바꾸지 않았다.
- 문서 목록 시간은 `.scratch/qdrant-search/probes/document-list/`로 쟀다. 전과 후를 번갈아 세 번씩 돌렸고, 뒤가 가운데값으로 약 10~30ms 더 걸리며 범위는 겹친다.

## 셀프 리뷰

`/code-review`. 기준 `5aa371cb`, 커밋 0개, 미추적 6개(사진 제외). 두 축 모두 시험은 돌리지 않았다.

**표준 축** (Critical 0, Major 0)

| 번호 | 지적 |
|---|---|
| 1 | Minor. "서버는 실패하…문서에도 … 조각만 비워 답한다"는 옛 문장이 `DocumentHeader.stories.tsx`와 `DocumentPage.test.tsx`에 남았다 |
| 2 | Minor. `HistoryIcon.tsx`의 "부품 패키지는 복사본이라 아이콘을 더하려고 고치지 않는다"에 반례가 있다(`COPIED_FROM.md` 4번) |
| 3 | Minor. `old_settings` 칸 설명의 "옛 설정의 조각으로 검색된다"는 만드는 중인 버전에는 거짓이다 |
| 4 | Minor. 프로브 독스트링의 "문서마다 조각 10개", "실패한 색인의 절반은 조각이 없다"가 SQL과 다르고, 없는 `bucket`을 가리킨다 |
| 5 | Nit. `results.txt` 머리말의 기계 사양과 전·후 표기가 손으로 적은 것인데 그렇게 적혀 있지 않다 |
| 6 | Minor. 한 줄이 사라지는 시험이 '다시 수집'의 길이 아니라 같은 파일을 다시 올리는 길만 밟는다 |
| 7 | Minor. `indexStatusText`의 불리언 인자 `documentFailed` |
| 8 | Nit. 화면 글의 "옛 조각"은 용어집의 피할 말이다(확정한 그림 6c의 글자) |
| 9 | Nit. `IndexReport` 독스트링, `notice` 설명의 "상태와 상관없다", `DocumentHeader.tsx` 머리 주석의 단정이 넓다 |
| 냄새 | Minor 이하. 시험 도우미 중복, `visibleIndexes`와 `indexedKnowledgeBases`, `Cell`의 네 번째 사본, "옛 설정으로 검색 중" 글의 되풀이 |

**명세 축** (Critical 0, Major 0, Minor 2, Nit 2, 범위 넘침 0)

| 번호 | 지적 |
|---|---|
| 1 | Minor. 스토리 47을 보는 시험이 "검색되지 않습니다"만, 그것도 '다시 수집'이 아니라 같은 파일 올리기로 본다. "옛 설정으로 검색 중"이 사라지는 것은 보지 않는다 |
| 2 | Minor. `old_settings` 칸 설명이 만드는 중인 버전에는 거짓이다(표준 3과 같다) |
| 3 | Nit. `DocumentPage.test.tsx`의 옛 주석(표준 1과 같다) |
| 4 | Nit. 프로브 머리 설명 두 곳(표준 4와 같다) |
| (d) | 명세 쪽 틈 셋. 모델을 바꾼 재색인의 전환 전이나 옛 색인을 둔 뒤에는 검색이 오류인데 한 줄은 검색된다고 말한다. 그동안 다시 수집이 성공해도 현재 버전은 새로 만들지 않아 한 줄이 남는다. 청킹 설정을 바꾸고 재색인하기 전에 다시 수집이 실패하면 "지금 내용과 설정에 맞아"가 옛 청킹의 조각을 가리킨다 |

### 반영

- 표준 1, 명세 3: 고침. 두 주석을 "조각이 하나도 없는 문서를 읽은 답이다. 서버는 볼 버전이 있으면 조각이 없어도 번호를 채운다"로 바꿨다(`admin_document_views.get_document_chunks`를 읽어 확인했다).
- 표준 2: 고침. 거짓인 문장을 빼고 "앱에 직접 그린다(`CircleDashed` 와 같은 방식이다)"로 적었다. `CircleDashed.tsx`의 같은 문장은 이 티켓의 변경이 아니라 두었다.
- 표준 3, 명세 2: 고침. `old_settings` 설명을 "검색이 보는 버전에 있으면 옛 설정의 조각으로 검색된다"로 좁히고 계약 파일과 화면의 API 코드를 다시 만들었다.
- 표준 4, 5, 명세 4: 고침. 프로브 머리 설명을 SQL대로 다시 적고, `results.txt` 머리말에 손으로 적은 부분을 밝혔다. SQL은 바꾸지 않아 다시 재지 않았다.
- 표준 6, 명세 1: 고침. 검색에서 빠진 문서의 시험은 `reingest_document`를 거치게 바꿨고, "옛 설정으로 검색 중"이 사라지는 시험을 `test_reindex_failures.py`에 더했다.
- 표준 7: 고침. `indexStatusText`의 불리언 인자를 문서의 처리 상태(`documentStatus`)로 바꿨다.
- 표준 8: 남김. 확정한 그림 6c의 글자다. 사용자에게 알린다.
- 표준 9: 고침(`IndexReport` 독스트링, `notice` 설명, `DocumentHeader.tsx` 머리 주석).
- 냄새: 남김. 시험 도우미와 `Cell`을 모으려면 이 티켓이 고치지 않는 파일이 바뀐다.
- 명세 (d): 남김. 셋 다 명세와 그림이 정한 조건과 글 그대로다. PR 본문과 사용자 보고에 적는다.
- 변이로 더 본 것: `is_missing_by_model`에서 `by_model` 조건을 빼도 잡는 시험이 없어 `test_모델을_바꾸지_않은_재색인에서_빠진_문서를_모델_때문이라고_하지_않는다`를 더했다. 표는 `.scratch/qdrant-search/probes/document_notice_mutations.toml`이고 7개가 모두 빨강이다.

## 커밋 전에 돌린 검사

- `ruff`, `pyright`(0 errors), `lint-imports`, `check_type_escapes` 통과. 바뀐 자리의 서버 시험 89개 통과(그 뒤 더한 `by_model` 시험 하나는 변이 검사의 기준선에서 통과).
- `pnpm -C web verify` 통과(파일 80, 시험 2238). `pnpm -C web test:storybook` 통과(파일 136, 시험 852).
- 사진은 `pnpm -C web visual:admin:update`로 818개가 통과했다. 바뀐 PNG는 고친 것 24(문서 표), 새 것 24(문서 화면 머리 20, 문서 표 4)다. 문서 표의 1280 사진은 사유가 배지 옆에서 아래로 내려갔고, 그림 5의 세로 쌓기와 같다.
- `tools/sibling_overlap.py`: 번호 겹침 없음. PR 305와 311이 같은 파일 몇 개를 함께 고친다.

## PR 직전 리뷰

CodeRabbit CLI가 이 컨테이너에 없어 `bug-perf-review`가 봤다. 기준 `5aa371cb`, 29개 파일(PNG, 생성 코드, `openapi.json` 제외). 코드를 읽어 판정했고 시험은 돌리지 않았다. Critical 0, Major 0, Minor 3.

| 번호 | 지적 | 처리 |
|---|---|---|
| 1 | 만드는 중인 버전에도 `is_missing_by_model`을 묻는데 그 답은 늘 거짓이다 | 고침. 현재 버전에만 묻는다 |
| 2 | `IndexReport` 독스트링의 "앞의 색인 상태가 지워지고 … 바뀌기 때문이다"가 코드보다 넓다 | 고침. "앞의 실패 상태가 지워지거나 … 바뀔 수 있기 때문이다" |
| 3 | 좁은 폭의 `display: contents` 상태 칸이 접근성 트리에 남는지 알 수 없다 | 남김. 빌드한 Storybook을 Chromium 375px에서 열어 보니 줄 5개에 칸 35개가 남았다. WebKit은 보지 않았다 |

프로브는 문서당 조각 10개라, 조각이 수천 개인 문서에서 `old_settings`를 읽는 비용은 재지 않았다.

내장 `/security-review`도 돌렸다(기준은 `origin/dev`를 합친 뒤의 9921b2e8). 지적은 없었다.

## 첫 커밋 시도

pre-commit의 `mutation tables` 검사가 막았다. 변이 7의 표지 `assert [True] == [False]`가 pytest가 단언을 풀어 쓴 줄이었다. 시험의 두 단언을 하나로 묶고 표지를 `At index 1 diff: [True] != [False]`로 바꿨다.

## dev를 합친 뒤

- `origin/dev`의 커밋 5개를 충돌 없이 합쳤다(qdrant-search 09 포함).
- `tools/run_checks.py`가 모두 통과했고(pytest 포함), `pnpm -C web verify`가 통과했다(파일 80, 시험 2238). 견본 시험과 사진 비교는 합친 뒤에 다시 돌리지 않았고 CI가 본다.
- `tools/sibling_overlap.py`: 번호 겹침 없음. PR 305와 321이 같은 파일 몇 개를 함께 고친다.

## 봇 회차

- claude-review는 두 번 돌았고 두 번 모두 지적이 없었다.
- CodeRabbit은 첫 커밋(`8e6dc4a8`)에 Minor 3건을 냈다. 둘째 요청은 사용량 한도에 걸려 리뷰가 없었다.

| 지적 | 처리 |
|---|---|
| 768px 미만에서 머리줄(`thead`)을 `hidden`으로 지워 화면 읽기 프로그램이 열 이름을 읽지 못한다 | 고침. 눈에만 안 보이게 `max-wide:sr-only`로 바꿨다. `AllStates` 스토리에 열 머리글 일곱의 단언을 먼저 더했고 좁은 폭에서만 빨갰다. 고친 뒤 스토리 시험 14개(스토리 7개를 폭 둘로), `-g DocumentTable` 사진 비교 14개, `pnpm -C web verify`가 통과했다 |
| 청킹 설정만 바꾸고 재색인하지 않으면 "지금 내용과 설정에 맞아"가 틀린다 | 보류. 확정한 그림 6b의 글이라 바꾸려면 사용자 결정이 든다 |
| 모델을 바꾼 재색인 중에는 다시 수집이 성공해도 전환 전에는 검색되지 않는데 "다시 검색됩니다"라고 한다 | 보류. 명세 401행이 6c의 글 그대로 쓴다고 정했다 |

- CI `python` 잡이 `test_dev의_유무를_조회하다_시간을_넘기면_재지_않는다` 하나로 실패했다. 이 PR이 고치지 않은 push 훅의 시험이고 알려진 간헐 실패다(대기열 `git-timeout-test-race`).

## 회고

후보 12개. 승인 6(모두 이미 열린 대기열 항목의 회차), 기각 6, 넘김 0이다. 이 세션에서 반영한 것은 없다.

| 후보 | 판정 | 근거와 간 자리 |
|---|---|---|
| 변이 표 검사가 전체 pytest 뒤에 돌아 첫 커밋이 약 31분 만에 실패했다 | 승인 | 열린 항목이 처방한 사건. `precommit-mutations-after-tests` 21회차 |
| 보안 리뷰의 보고를 받은 턴에 일지로 옮기지 않았다 | 승인 | 이미 있는 지침을 어겼다. `review-report-journal-lag` 33회차 |
| `merge.md`가 Read 한 번 상한을 넘어 앞의 109줄만 받았다 | 승인 | 열린 항목이 처방한 사건. `merge-md-exceeds-read-cap` 23회차 |
| 동작이 바뀐 파일에 옛 주석을 남겼다 | 승인 | `CLAUDE.md` 작업 규약 4를 어겨 리뷰가 잡았다. `decision-word-residue-after-fix` 32회차 |
| 프로브 머리 설명이 SQL과 달랐다 | 승인 | 프로브와 근거 지침을 어겨 리뷰가 잡았다. `measured-claim-conditions-after-guideline` 49회차 |
| 필드 설명, 독스트링, 주석이 코드보다 넓게 말했다 | 기각 | 주장 검증은 리뷰 브리프의 기준이라 리뷰가 제 몫을 했다 |
| 한 줄이 사라지는 시험이 '다시 수집'의 길을 밟지 않았다 | 기각 | 위와 같다(부르는 쪽의 길) |
| 명세의 틈 셋을 구현 리뷰에서야 찾았다 | 기각 | 명세 축의 전이 교차 줄이 찾은 것이라 리뷰가 제 몫을 했다. 틈은 사용자에게 알린다 |
| push 훅이 dev에 뒤처진 브랜치를 막아 전체 검사를 다시 돌렸다 | 기각 | 이미 있는 훅이 정해진 대로 막았다 |
| 구현 스크립트에서 `DocumentTable`을 빠뜨렸다 | 기각 | 커밋 전에 스스로 찾았고 손상이 없다 |
| prettier와 ruff의 서식 실패 | 기각 | 이미 있는 검사가 잡았다 |
| CI에서 git 시간 제한 시험이 간헐 실패했다(PR을 연 뒤) | 승인 | 열린 항목이 처방한 사건. `git-timeout-test-race` 6회차 |

만료할 항목은 없었다.

## 다음

- qdrant-search 06: `/implement .scratch/qdrant-search/issues/06-reingest-all-failed.md`. 05가 병합되면 막는 것이 없다.
- qdrant-search 10: `/implement .scratch/qdrant-search/issues/10-copy-marks.md`. 09가 병합되어 막는 것이 없다.
- qdrant-search 02는 PR 321이 열려 있다. 다른 세션의 일이다.
- 17은 11까지 병합돼야 열린다. 17은 `.scratch/qdrant-search/probes/document-list/`로 문서 목록 시간을 다시 재고, `tests/app/test_document_notice.py`의 표에 표시와 까닭 줄을 더한다.
- 명세 "문서의 상태와 한 줄"의 글이 사실과 어긋날 수 있는 때 셋(위 셀프 리뷰 명세 축 (d))은 고치지 않았다. 고칠지는 사용자가 정한다.

