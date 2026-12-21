# group-kb 07: 지식베이스의 이름과 설정을 수정한다 · 2026-12-21

`group-kb` 기능의 일곱째 티켓(`.scratch/group-kb/issues/07-knowledge-base-settings-edit.md`)을 구현한 세션의 기록이다(Sonnet 5.5). 브랜치는 `feature/07-knowledge-base-settings-edit`이고 기준은 `origin/dev`(`c33d716f`)다. 웹 화면은 포크 서브에이전트가 짰고, 시험 실행은 중재 세션 `커밋 실패 중재 처리`의 슬롯 규칙에 따라 한 번에 돌린다.

## 한 일

- 규칙(`domain/knowledge_base_rules.py`): `check_reranker_rules(installed, stored_enabled, stored_min_score, enabled, min_score)`가 수정 요청의 리랭커 규칙을 판정한다. 거부는 요청이 바꾸는 값에만 건다(이미 어긋난 지식베이스에서 이름이나 설명이나 청킹만 고치는 요청, 값을 비우는 요청, 리랭커를 끄는 요청은 받는다). 설치에 서버가 없으면 `reranker_not_installed`를 먼저 보고, 그다음 설치와 상관없이 `min_score_requires_reranker`를 본다. 단위 시험의 표에 수정의 줄을 더했다.
- 공통 검사(`app/knowledge_base_checks.py`): 이름, 설명, 청킹, 최소 점수 검증과 `InvalidInput` 변환을 생성과 수정이 함께 쓴다. 06의 셀프 리뷰가 넘긴 중복이다. `RerankerServer`(주소, 모델, `installed`)는 `app/installation.py`로 옮겼다.
- 수정(`app/update_knowledge_base.py`): 보내지 않은 칸을 `NOT_SENT` 표지로 가르고(`min_score`만 `null`이 비움), 지식베이스 행을 고치는 잠금(`lock_knowledge_bases(…, UPDATE)`) 뒤에 읽고 쓴다. 준비 명령도 같은 잠금을 쓰므로 뒤 요청이 이기고 ETag는 없다. 리랭커 사용을 켜 달라고 보내면 서버의 주소와 모델을 적고, 끄면 비운다. 이름 중복은 어댑터(`adapters/postgres/catalog.py`)가 유일 위반을 409 `knowledge_base_name_taken`으로 옮긴다.
- API: `PATCH /api/v1/admin/knowledge-bases/{id}`(200, `update_knowledge_base`)를 더하고 권한 표, 계약 파일(`openapi.json`), 웹 API 코드, 오퍼레이션 수(69)를 맞췄다. 리랭커 거부의 두 422(`min_score_requires_reranker`, `reranker_not_installed`)는 생성과 수정에 함께 `RequestError`로 선언했다(계약 시험의 `EXTENDED_422`). `ChunkingRequest.to_config()` 하나가 두 경로의 청킹 변환을 맡는다.
- 검색(`app/search.py`): 리랭커 풀에 설정의 청킹이 아니라 색인된 판의 청킹을 넘긴다(셀프 리뷰 명세 축 d1).
- 평가 명령 셋(`check_eval_database`, `check_indexed_documents`, `eval_run`)은 기본 지식베이스를 이름 `default`가 아니라 "기본" 표시로 찾는다. 운영자가 기본 지식베이스의 이름을 고쳐도 평가가 돈다.
- 화면(`web/apps/admin`): 지식베이스 하나 화면의 설정 절에 이름, 설명, 청킹(전략, 조각 최대 크기, 겹침), 리랭커 사용, 최소 점수 기본값 칸과 저장·되돌리기를 연다. 저장은 고친 칸만 싣고, 성공하면 서버가 돌려준 지식베이스를 그대로 화면의 값으로 둔다. 거부 문구는 리랭커 스위치 아래, 최소 점수 칸에는 위험 테두리다. 리랭커 서버가 없는 설치의 문구 셋(꺼진 채 눌리지 않음, 켜진 채 기억됨, 최소 점수가 남음)을 보이고, 최소 점수 칸은 그 경우 비울 수만 있다(`isDeletionOf`). 청킹을 고치면 저장 직전에 "저장하면 재색인 필요가 뜹니다" 안내가 선다. 06이 짠 읽기 전용 설정 줄이 입력 칸으로 바뀌어, 06이 넘긴 "최소 점수 기본값이 항목 이름 칸(`cell-min` 96px)보다 길어 값 열이 밀린다"는 그 줄과 함께 없어졌다(사진에서 확인).
- 시험: 응용(`test_update_knowledge_base.py`, 끼어들기 시험 셋 포함), 서버(`test_admin_knowledge_base_update.py`), 계약(`test_knowledge_base_rename.py`: 이름을 고친 뒤 같은 UUID로 MCP 검색, 문서 응답의 `indexes`가 같은 `knowledge_base_id`), 검색의 리랭커 청킹(`test_search_reranker_chunking.py`), 기본 지식베이스 조회(`test_default_knowledge_base_lookup.py`), 화면(`KnowledgeBasePageSettings.test.tsx` 16건)을 더했다. 변이 프로브 `.scratch/group-kb/probes/update_lock_mutations.toml`은 수정 쪽 잠금을 빼면 끼어들기 시험이 빨개지는지 잰다.

## 확인한 것

- 슬롯 안에서 순서대로 돌렸다(중재 세션 `커밋 실패 중재 처리`의 신호). 선택 pytest 다섯 파일(`-n` 없이)은 112건이 통과했다(90초). `pnpm -C web verify`는 72개 파일 2008건이 통과했다(315초). `pnpm -C web visual:admin:update`는 682건이 통과했다(약 21분).
  - 사진 정답은 `KnowledgeBaseDetailView` 이야기의 것만 바뀌었다. 기존 이야기 아홉 개가 갱신되고(설정 절이 입력 칸이 되었다) 새 이야기 다섯(`editing-chunking`, `no-reranker-but-remembered-on`, `no-reranker-min-score-left`, `settings-rejected`, `settings-saving`)이 폭 둘(320, 1280)과 밝기 둘로 찍혔다(바뀐 36장, 새 20장). 다른 화면의 사진은 바뀌지 않았다. 320 폭에서 칸이 세로로 쌓여 잘림이 없고 거부 문구가 칸 바로 아래에 붙는 것을 눈으로 봤다. 티켓이 말한 375 폭 전용 사진은 없다(사진 비교의 폭은 320과 1280).
  - 새 이야기의 `play` 단언은 사진 비교나 `verify`에 들지 않으므로 `pnpm -C web exec vitest run --project "admin-storybook-*" KnowledgeBaseDetailView.stories`로 그 파일만 따로 돌려 30건 통과를 봤다(06이 넘긴 주의).
- 커밋 `12210433`의 pre-commit(훅 건너뛰기 없음)은 전체가 통과했다. 주요 시간은 pytest 1325초, web 622초, pyright 67초다(전체 약 22분). 같은 슬롯에서 푸시까지 마쳤다. 첫 시도에서 막힌 검사는 없었다.

## 셀프 리뷰

범위: base `c33d716f`(origin/dev와 같다), 추적 변경 25개, 미추적 8개, 커밋 0개. 표준 축(sonnet·high)과 명세 축을 나란히 돌렸다.

**표준 축.** Critical·Major 없음. Minor와 Nit, 주장 검증.
- 고친 것:
  - `domain/knowledge_base_rules.py` 모듈 독스트링이 "리랭커 서버가 없는 설치에서는 `reranker_not_installed`, 그 밖의 설치에서는 `min_score_requires_reranker`"라고 설치로 갈라 적었다. 코드와 표(`tests/domain/test_knowledge_base_rules.py`)는 설치와 상관없이 저장한 뒤의 상태가 "최소 점수는 있는데 리랭커 꺼짐"이면 `min_score_requires_reranker`를 낸다. 독스트링을 코드대로 고쳤다.
  - 변이 프로브(`update_lock_mutations.toml`) 머리 주석이 "끼어들기 시험 둘"이라고 썼으나 시험 파일에는 끼어들기 시험이 셋이다. 둘째(`test_수정이_행을_쥐고_있으면_준비_명령은_…`)는 수정 쪽 잠금을 빼도 수정이 쓴 행 잠금 때문에 초록일 수 있어 변이로 재지 않았다. 주석을 "끼어들기 시험 셋 가운데 둘"로 고쳤다.
  - 이름만 고친 뒤 리랭커 주소가 그대로인지 단언이 없었다(`test_update_knowledge_base.py`). 단언을 더했다.
  - 서버 시험 422 단언이 상태 코드만 보고 까닭(`validation_error`)을 보지 않았다. 까닭을 단언한다.
  - 두 유스케이스(`create_knowledge_base`, `update_knowledge_base`)가 이름, 설명, 청킹, 최소 점수 검증과 `InvalidInput` 변환을 글자 그대로 되풀이했다. 06 일지가 07로 넘긴 정리이므로 `app/knowledge_base_checks.py`로 뺐다.
  - `tests/app/test_default_knowledge_base_lookup.py`가 리터럴 `get_knowledge_base(DEFAULT_NAME)`만 잡았다. `get_knowledge_base("default")`도 잡게 정규식으로 넓히고 그 정규식이 둘 다 잡는지 보는 시험을 더했다.
  - `admin_knowledge_base_api.py`의 `ChunkingRequest`를 `ChunkingConfig`로 바꾸는 식이 생성과 수정 두 곳에 있었다. `ChunkingRequest.to_config()` 하나로 모았다(계약 파일은 변하지 않는다).
- 남긴 것:
  - Duplicated Code(웹): `change`·`revert`·`save`가 `setEdits`, `setLocalIssues`, `save.clear`를 되풀이한다. 같은 페이지의 세 핸들러라 읽기 쉬움이 더 크다.
  - Data Clumps(웹): `strategy`·`maxTokens`·`overlapTokens`가 `editsOf`, `updateRequestOf`, `chunkingEdited`에서 각각 비교된다. 세 값이 생성 창과 설정 절에서 이미 한 묶음 폼으로 다녀 새 타입을 만들 만한 이득이 작다.
  - Feature Envy·Mysterious Name(Nit): `SettingsSection`이 기준값을 다시 만드는 것과 뷰의 `settings` prop이 `knowledgeBase.settings`와 이름이 겹치는 것.
  - 서버 시험의 `for` 루프 안 단언(156~180행)과 같은 `_detail` 호출의 되풀이(288~290행), `test_보내지_않음_표지는_…`가 내부 표지를 직접 재는 것(Nit). 루프의 단언마다 `body`를 메시지에 실어 어느 경우가 빨강인지 가려 주고 있어 남긴다.
  - 최소 점수 칸의 "비울 수만" 판정이 길이 비교라는 지적은 명세 축의 같은 지적과 함께 고쳤다(아래).

**명세 축.** (a) 하나, (b) 둘, (c) 둘, (d) 둘. 수용 기준 열세 줄은 모두 코드로 채워졌다고 보고했다.
- 고친 것:
  - (d1) 청킹 수정과 검색의 교차. `TeiRerankerPool`이 지식베이스에 저장된 청킹(`knowledge_base.chunking.max_tokens`)으로 리랭커 서버의 `max_input_length`를 검사한다. 임베더는 판의 청킹(`version.chunking`)을 쓰는데 리랭커만 설정의 청킹을 썼다. 입력 한도가 작은 리랭커에서 청킹을 크게 고쳐 저장하면 재색인 전인데도 옛 색인으로 하는 리랭커 검색이 `TransientFailure`로 실패한다(스토리 26이 깨진다). 이 줄은 앞부터 있었지만 07의 화면이 청킹을 8192까지 열어 이제 닿는다. `app/search.py`가 판이 있으면 `replace(knowledge_base, chunking=version.chunking)`을 `reranker_for`에 넘기게 고치고, 시험 `tests/app/test_search_reranker_chunking.py`를 더했다. 어댑터(`TeiRerankerPool`)와 포트의 모양은 그대로다.
  - (c2) 리랭커가 다시 설치됐고 준비 명령이 아직 안 돈, 켜진 채 주소가 빈 지식베이스에 `reranker_enabled: true`를 보내도 주소가 적히지 않았다("켜면 서버가 자기 설정의 리랭커 주소와 모델을 적고", 티켓 수용 기준 12). 리랭커 사용 칸을 명시해서 켜 달라고 보낸 요청은 이미 켜져 있어도 설치에 서버가 있으면 주소와 모델을 적게 했다. 칸을 보내지 않은 요청은 그대로 건드리지 않는다. 시험 `test_켜진_채_주소가_빈_지식베이스에_켜기를_보내면_…`을 더했다.
  - (c1) 최소 점수 칸의 "비울 수만"을 글자 길이 비교로 판정해 전체 선택 뒤 더 짧은 다른 값을 치면 받았다(티켓 수용 기준 16). 새 글이 옛 글에서 글자를 지우기만 한 것인지(`isDeletionOf`, 글자 순서를 지키는 부분 글)로 바꿨다. 서버가 `reranker_not_installed`로 막으므로 규칙이 뚫리지는 않았으나 화면이 티켓과 달랐다.
  - (b) `format/knowledgeBases.ts`의 `minScoreText`는 이제 자기 시험만 부르는 죽은 내보내기였다. 함수와 시험을 지웠다.
  - (b) 조회 시험의 그물이 약하다는 지적은 표준 축과 같다(위 "고친 것").
- 남긴 것:
  - (a) 화면 31(375 폭)의 설정 절에는 전용 이야기나 시험이 없다. 설정 절이 라벨 아래에 입력 칸을 쌓는 배치라 좁은 폭에서도 같은 모양이고, 사진 비교가 쓰는 폭은 320과 1280이다. 사진 정답 갱신에서 눈으로 본다.
  - (d2) 두 사람이 이름을 맞바꿔(A→B, B→A) 동시에 고치면 각자 자기 행만 잠근 채 이름 유일 색인에서 서로를 기다려 Postgres가 한쪽에 교착 오류를 낼 수 있다(코드로만 따졌고 돌려 보지 않았다). 그 오류를 409나 재시도 가능한 오류로 옮기는 처리는 이 변경에 없다. 이름을 서로 맞바꾸는 동시 수정은 드물고 다시 보내면 끝나서 남긴다.

PR 직전 리뷰에 밀 주장(반영으로 새로 쓴 사실 문장의 원문):
- `search.py`: 리랭커가 재는 조각의 길이는 색인된 판의 청킹이다. 설정의 청킹은 재색인 전에 먼저 바뀔 수 있어, 검색은 판이 있으면 판의 청킹을 리랭커 풀에 넘긴다.
- `update_knowledge_base.py`: 리랭커 사용을 켜 달라고 보내면(이미 켜져 있어도) 서버의 주소와 모델을 적고, 끄면 비운다. 리랭커 사용 칸을 보내지 않은 요청은 주소와 모델을 건드리지 않는다.
- `knowledge_base_rules.py`: 설치에 리랭커 서버가 있든 없든 `reranker_not_installed` 검사를 지난 뒤에는 저장한 뒤의 상태가 "최소 점수 기본값은 있는데 리랭커 사용은 꺼짐"이고 요청이 두 값 가운데 하나를 건드렸으면 `min_score_requires_reranker`다.

## PR 직전 리뷰

CodeRabbit CLI 0.7.5(`coderabbit-review` 서브에이전트). `--include-untracked`로 변경 38개(추적 27, 미추적 11)를 폴더로 나누지 않고 한 번에 돌렸고 `review_completed`로 끝났다(좌석 `Seat: not assigned`, Plan Free). 미추적 파일도 모두 봐서 못 본 몫은 없다. 여섯 건(CLI의 Major 둘 포함), 유효 넷(모두 Minor로 낮췄다), 오탐 둘이다.

- 고친 것:
  - [Minor] `KnowledgeBasePage`의 `Content`가 `key` 없이 그려져 같은 인스턴스에서 UUID만 바뀌면 이전 지식베이스의 고친 칸이 남을 수 있다. `<Content key={id} …>`로 고쳤다. 지식베이스에서 지식베이스로 바로 가는 링크는 지금 없어 닿기 어려웠다.
  - [Minor] `test_default_knowledge_base_lookup.py`의 정규식이 끝 쉼표가 붙은 여러 줄 호출(`ruff format`이 붙이는 꼴)을 못 잡았다. `,?`를 더하고 시험에 줄바꿈 변형을 더했다.
  - [Minor] 아주 작은 최소 점수(1e-6 미만)를 `String`이 `"1e-7"`로 써서 `minScoreOf`가 맞지 않는 글로 읽었다. `minScoreFieldText`가 지수 없는 소수로 쓰게 했다.
- 남긴 것:
  - [Minor] `tests/app/test_update_knowledge_base.py`의 끼어들기 시험 셋이 단언 실패 때 `release.set()`과 작업 회수를 `try/finally`로 묶지 않았다. 06이 같은 이유로 남긴 것과 같다(같은 도우미를 쓰는 기존 시험 `tests/adapters/test_reconcile_interleaving.py`가 모두 이 모양이다). 잠금을 뺀 변이처럼 단언이 실패하는 경로에서만 정리가 막히고 정상 경로에는 영향이 없다.
- 오탐 둘(근거는 서브에이전트가 코드에서 확인한 것이다):
  - 준비 명령이 잠금 전에 읽은 행으로 계산해 PATCH를 덮어쓴다는 Major: `default_records._match_installation_values`는 id만 목록으로 얻고 `lock_knowledge_bases(…, UPDATE)`가 돌려준 행으로 계산한다. 수정 쪽도 잠금이 돌려준 `locked[0]` 위에 계산하고, 두 교차 시험이 양쪽 순서를 본다.
  - 청킹 최대 크기만 고쳐도 겹침을 덮어쓴다는 Major: 설계된 동작이다. API의 `ChunkingRequest`는 세 칸이 모두 필수이고 겹침 상한(`max_tokens`의 절반) 검사가 세 값을 함께 봐야 해 묶음으로 바꾼다. 쪼개려면 계약을 바꿔야 한다.

## PR 봇 리뷰

PR 224(머리 `12210433`)의 검사는 `verify`, `python`, `web`, `visual`, `e2e`, `image`, `standalone`, `ticket`, `eval-fast`, `eval-full`이 모두 초록이었다. `claude-review`는 첫 회차에 "지적 없음"이었다(경계, 유지보수성, 제목 접두, 계약 영향의 칸을 봤다고 적었다). CodeRabbit은 `@coderabbitai review`를 남겼으나 무료 한도(`Review limit reached`, 35분 뒤 재개)에 걸려 PR에서는 리뷰가 없었다. 그 몫은 PR 직전의 CLI 리뷰(위)가 변경 전체를 한 번에 봤다. 고친 것도 남긴 것도 없다.

## 다음

**다음 작업은 group-kb 08, 12, 13이다**(각각 `.scratch/group-kb/issues/` 아래 티켓. 06이 병합된 뒤 07과 나란히 도는 형제 세션이다). 09(그룹 빼기), 10(삭제), 11(원천의 그룹 옮기기)은 08, 09, 10을 차례로 기다리고, 14(설치 안내와 수락 장면)는 07과 10을 포함한 앞 티켓 뒤다.

이어받을 상태:
- 06이 07로 넘긴 것 가운데 처리한 것: 생성과 수정의 중복 검증(`app/knowledge_base_checks.py`로 모았다), 리랭커 거부 422의 계약 파일 선언(생성과 수정 함께), 설정 절의 `cell-min` 밀림(읽기 전용 줄이 입력 칸이 되어 없어졌다).
- 06이 넘겼으나 이 PR에서 처리하지 않은 것:
  - `NewKnowledgeBase.reranker_enabled: bool | None`(세 값)과 청킹 세 값이 풀렸다 다시 묶이는 정리. 수정은 `NOT_SENT` 표지와 `ChunkingRequest.to_config()`로 다른 길을 갔고, 생성 요청의 모양은 그대로다.
  - 목록 응답의 `min_score`와 대시보드 "검색이 멈췄습니다" 줄의 값(그림은 0.25). 수용 기준에 없고 응답 칸을 더하는 일(원칙 VII)이라 이 PR에서는 더하지 않았다. 대시보드 줄을 만지는 티켓이 정한다.
  - 재색인 줄의 "색인 버전 N" 번호를 응답 칸으로 싣는 일.
  - `usePolledRead`의 `refreshInterval` 고정(`useCallback`).
  - `BLOCKED_TEXT` 합침(06 셀프 리뷰가 남긴 것).
- 수정 때문에 남은 것:
  - 두 사람이 이름을 맞바꿔(A→B, B→A) 동시에 고치면 각자 자기 행만 잠근 채 이름 유일 색인에서 서로를 기다려 Postgres가 교착 오류를 낼 수 있다(코드로만 따졌고 돌려 보지 않았다). 그 오류를 409나 재시도 가능한 오류로 옮기는 처리는 없다.
  - 설정 절의 375 폭 전용 사진이나 시험은 없다(사진 비교의 폭은 320과 1280).
  - 설정 절의 `change`·`revert`·`save` 핸들러와 청킹 세 값의 비교가 되풀이된다(셀프 리뷰의 남긴 것).
- 병합 순서에 따른 충돌 후보: 형제 세션 08, 12, 13이 `server/admin_knowledge_base_api.py`, `server/permissions.py`, `openapi.json`, `web/packages/api-client/src/generated/openapi.ts`, `tests/server/test_openapi_contract.py`(`OPERATION_COUNT`, 이 PR은 69), `KnowledgeBaseDetailView.tsx`와 그 사진 정답을 함께 고칠 수 있다. 나중에 병합하는 쪽이 `git fetch origin`으로 병합분을 받고, 생성 파일(`openapi.json`, `generated/openapi.ts`)은 손으로 합치지 않고 다시 만든다(`tools/export_openapi.py`, `pnpm -C web run generate:api-client`). 같은 이야기의 사진 정답은 나중 쪽이 다시 찍는다.
- 이 PC의 무거운 실행(전체 pytest, 커밋의 pre-commit, 웹 검증, 사진 정답 갱신)은 한 번에 한 세션만 돈다. 슬롯은 중재 세션(`커밋 실패 중재 처리`)에 요청한다. 이번 1차 슬롯은 선택 pytest 90초, `pnpm -C web verify` 315초, 사진 정답 갱신 약 21분이었다.
- 새 이야기의 `play` 단언은 `pnpm -C web verify`에도 사진 비교에도 들지 않는다. 푸시 전에 `pnpm -C web exec vitest run --project "admin-storybook-*" <스토리 파일 이름>`으로 그 파일만 돌린다(이번 `KnowledgeBaseDetailView.stories`는 12초였다).
