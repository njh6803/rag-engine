# group-kb 03: 기본 그룹을 "기본" 표시로 찾고, 준비 명령이 화면에서 고칠 설정을 덮어쓰지 않는다 · 2026-12-18

`group-kb` 기능의 셋째 티켓(`.scratch/group-kb/issues/03-default-flag-and-bootstrap-keeps-settings.md`)을 구현한 세션의 기록이다(Sonnet 5.5). 브랜치는 `feature/03-default-flag-and-bootstrap-keeps-settings`이고 기준은 `origin/dev`다. 커밋과 PR은 아직 하지 않았다. 사용자가 요청하면 이어서 한다.

## 준비

- 주 체크아웃이 `origin/dev`보다 뒤처져 있어 처음 답이 틀렸다(diag-bundle이 끝난 줄 몰랐다). 새 워크트리에서 다시 확인했고, 그 뒤 "03 시작"으로 이 티켓을 열었다.
- 컨텍스트가 한 번 압축되어 중간부터는 요약을 이어받아 일했다.

## 한 일

- 마이그레이션 0008: `groups.is_default`(부분 유일 색인 `uq_groups_is_default`, 이름이 `default`인 그룹에 표시)와 `knowledge_bases.reranker_enabled`(리랭커 주소나 최소 점수 기본값이 있는 행은 참). 조각과 색인 판은 건드리지 않는다. 마이그레이션 시험 일곱을 먼저 써서 빨강을 보고 구현했다.
- 준비 명령(`app/default_records.py`): 맨 앞에서 고정 키의 어드바이저리 잠금(`lock_knowledge_base_settings`)을 잡고, "기본" 표시가 선 그룹과 지식베이스가 없을 때만 만든다. 설정 파일의 청킹과 최소 점수는 기본 지식베이스를 처음 만들 때만 쓴다. 최소 점수가 있는데 리랭커 주소가 없는 설정의 거부도 이때만 한다(`ConfigurationError`, 메시지에 환경 변수 이름만 싣는다). 임베딩 주소·모델·차원은 모든 지식베이스에 맞추고, 리랭커 값은 "리랭커 사용"이 참인 지식베이스에만 적으며 설정 파일에 리랭커 주소가 없으면 모두 비운다. 임베딩 주소만 바뀌면 모든 지식베이스의 살아 있는 판의 주소를 고치고 재색인은 띄우지 않는다.
- 포트와 저장소: `get_default_group`, `get_default_knowledge_base`, `lock_knowledge_base_settings`를 더했다. 기본 그룹 찾기(수집, 원천 만들기, `ingest`)는 `require_group`이 표시로 찾는다.
- 출력: 그룹 응답에 `is_default`. `rag-engine migrate`의 "재색인 필요" 줄은 지식베이스마다 한 줄이고 이름 뒤에 UUID를 괄호로 붙인다(`reindex_notice_line`). `색인을 그대로 씁니다:` 줄은 그대로다.
- 화면: 원천 만들기의 그룹 칸이 첫 선택을 이름순 첫째가 아니라 `is_default` 그룹으로 둔다(`effectiveGroup`). 웹 API 코드를 다시 만들고 계약 타입 시험에 `is_default`를 더했다.
- 문서: 업그레이드 원고 `docs/release-notes/upgrade/default-mark-and-settings-seed-only.md`. core와 search-eval 명세의 최소 점수 거부 문장에 "처음 만들 때만"으로 바뀐 것과 ADR 0017 이력 2026-12-14를 가리키는 포인터를 달았다.
- 시험: `tests/test_migrate_command.py`에 처음 만들 때만 쓰이는 값, 화면에서 고친 값이 남는 것, 모든 지식베이스 맞추기, 주소만 바뀐 경우, 리랭커를 뺐다 넣기, 이름을 바꾼 기본 그룹과 지식베이스, 기본 그룹을 뺀 뒤 다시 잇지 않는 것을 더했다. 업그레이드 시험은 견본 `0.1.0-rc.3`에서 올라온 설치에 표시가 서고 재색인이 필요하지 않은 것을 본다.

## 확인한 것

- `ruff check`, `ruff format --check`, `pyright`, `lint-imports`가 초록이다.
- 전체 pytest 8362개 통과, 실패 0(78분 33초). 웹 `pnpm -C web verify`는 63개 파일 1790개 시험이 통과했다.
- 첫 전체 시험(8058 통과, 304 실패)은 이 변경의 두 곳 때문이었다. 시험의 기본 그룹 도우미(`tests/records.py`의 `seed_source_and_group`)가 이름이 `default`인 그룹을 표시 없이 만든 것, 그리고 백업 시험(`test_백업_작업이_남아_있으면_0007을_내리다_멈추고_판은_그대로다`)이 내리다 멈춘 뒤의 판을 `0007`로 고정한 것(한 트랜잭션이라 `0008`로 남는다). 제품 코드의 결함은 없었다.
- 웹 검증에서 서식(`folderServer.ts`), 계약 타입 시험(`GroupResponse`의 칸 목록), 새 화면 시험(`open()`이 기본 그룹 이름을 덮어쓰던 것)이 차례로 빨강이었고 모두 고쳤다.
- 티켓 15번 항목(진단 묶음의 색인 점검 글)은 진단 묶음이 `migrate`의 줄을 가져다 쓰지 않고 자기 글을 따로 만들어서 달라지는 것이 없다.
- 평가 도구의 시험은 전체 pytest에 들어 있고 초록이다.
- 한 번은 슬롯을 받기 전에 전체 pytest와 웹 검증을 시작해 중재 세션이 중단시켰다. 중단은 실패로 세지 않았고, 이후 슬롯을 받아 한 번씩 돌렸다. 처음 전체 실행이 1시간 14분 걸렸다.
- 준비 명령 시험은 구현과 함께 썼고 먼저 빨강을 보지 못했다(마이그레이션 시험은 빨강을 먼저 봤다). 셀프 리뷰에서 변이 여덟으로 나중에 빨강을 확인했다(아래 "셀프 리뷰").

## 회고

후보 일곱을 냈다. 승인 1, 기각 6, 넘김 0이다.

1. **[Minor] 병렬 없이 손으로 친 전체 pytest가 74분과 78분이 걸렸고, 커밋의 pre-commit이 전체를 다시 돈다.** 승인. 사건은 이 세션의 두 번 실행이다. 층은 열린 항목이 이미 든 처방이고(`CLAUDE.md` 검증 명령에서 `tools/run_checks.py`와 같은 병렬로 돌리게 하거나 pre-commit의 결과로 갈음), 되돌림은 PR 하나다. 같은 일이라 새 항목을 쓰지 않고 `manual-full-pytest-sequential`의 승인 줄에 8회차를 더했다(7회차였고 회차 5 이상이라 chore 배치 조건에 이미 들어 있다).
2. **[Minor] 슬롯을 받기 전에 전체 pytest와 웹 검증을 시작해 중재 세션이 두 번 중단시켰다.** 기각. 중재 세션이 그 자리에서 알리고 중단해 잃은 작업이 없었고, 이후 슬롯을 받아 한 번씩 돌렸다. 열린 항목 `precommit-oom-under-sibling-sessions`는 프로세스가 메모리 부족으로 죽는 쪽만 세므로(02 일지의 판정과 같다) 회차를 더하지 않는다. 슬롯 규칙은 지금 일지의 "다음" 절과 중재 세션의 안내에만 있고 구현 때 실리는 파일에는 없다. 이 세션이 첫 사건이라 대기열에 올리지 않고 일지에만 남긴다. 다음에도 같은 일이 나면 규칙을 실을 자리를 세는 항목으로 올린다.
3. **[Nit] 새 마이그레이션이 판을 올리자 내리다 멈춘 뒤의 판을 `0007`로 고정한 백업 시험이 깨졌다.** 기각. 전체 pytest가 그 자리에서 잡았고 이 변경에서 고쳤다. 판 번호를 단언하는 시험은 `HEAD_REVISION` 상수와 이 시험뿐이며, 마이그레이션마다 이 한 줄이 늘 고쳐질 것이라 검사를 세울 사건이 아니다.
4. **[Nit] 시험의 기본 그룹 도우미(`seed_source_and_group`)가 표시 없이 그룹을 만들어 304건이 실패했다.** 기각. 제품의 기본 그룹 찾기가 바뀐 변경이 시험 지원 코드에 닿은 것이고, 전체 시험이 잡았다.
5. **[Nit] 웹 검증이 `&&` 체인이라 서식, 계약 타입 시험, 화면 시험이 차례로 하나씩 빨강이 드러나 4분 남짓의 실행을 세 번 했다.** 기각. 체인은 첫 실패에서 멈추려는 설계이고 첫 사건이다.
6. **[Nit] 새 셸에서 `RAG_TEST_DATABASE_URL` 없이 pytest를 쳐 한 번 오류가 났다.** 기각. 오류 문구가 값을 그대로 알려 주었다.
7. **[Nit] 앱 가드가 세 번 막았다.** 도구 호출 사이의 문장이 한국어가 아니었던 것(훅), Grep의 부정 glob이 `.env`에 닿은 것(훅), `git` 복합 명령(워크트리 가드). 모두 그 자리에서 알려 제 몫을 했고 나눠서 다시 쳤다.

PR 218의 둘째 푸시(머리 `c8e22bb`, 문서만 바꿈)에서 `web`과 `verify`가 빨갰다. 진단: 실패는 `DocumentsPage.test.tsx` 120행의 시험 하나(`Unable to find an element with the text: 1,284`, 63개 파일 가운데 1개)이고, 같은 웹 코드의 앞 머리는 초록이었으며 내 PC의 전체 웹 검증도 통과했다. 제목을 기다린 뒤 목록 응답이 와야 그려지는 수를 바로 찾는 시험이라 열린 항목 `documents-page-count-test-races-list-fetch`와 같은 사건이다. 같은 일이라 새 항목을 쓰지 않고 그 항목의 승인 줄에 7회차를 더했다(6회차였고 회차 5 이상이라 chore 배치 조건에 이미 들어 있다). 이 PR은 기능 PR이라 그 시험을 고쳐 싣지 않고 chore 배치에 맡긴다.

일지에만 남기는 것: 만료한 항목 하나(`submit-reentry-guard-unstated`. `tools/queue_open_rows.py`와 `--ref origin/dev`가 모두 가리켰다. 상태 줄을 `만료 2026-12-18`로 고쳤다).

## 셀프 리뷰

범위: base `28eb3c6a`(origin/dev와의 merge-base), 변경 파일 약 30개(생성 파일 둘 포함), 커밋 0개, 미추적 네 개(일지, 업그레이드 원고, 마이그레이션 0008, 마이그레이션 시험). 표준 축(sonnet·high)과 명세 축을 나란히 돌렸다.

**표준 축.** Critical 없음, Major 하나, Minor 넷, Nit 셋.
- 고친 것:
  - Major, 변이 표 네 항목의 `old` 글이 낡았다(`.scratch/search-eval/probes/min_score_mutations.toml` 둘, `.scratch/core/probes/ingest_mutations.toml`, `.scratch/backup-upgrade/probes/backup_volume_mutations.toml`). `uv run python tools/mutate.py --check <표들>`로 네 항목을 직접 확인했고 새 코드의 글로 고쳤다. 최소 점수 거부는 이제 `default_records.py`가 하므로 대상 파일과 시험을 그쪽으로 옮겼고, 되돌리는 쪽 변이는 "다시 돌릴 때마다 최소 점수를 설정 파일의 값으로 되돌린다"로 뜻을 뒤집었다. 고친 변이 둘은 돌려 빨강을 보았다.
  - 원칙 I(준비 명령 시험이 먼저 빨강을 보지 못함). 변이 표 `.scratch/group-kb/probes/default_records_mutations.toml`에 변이 여덟을 쓰고 돌렸다. 모두 기대대로 빨강이다(다시 잇기, 이름으로 찾기, 기본 지식베이스에만 맞추기, 리랭커 사용 무시, 끝점 따르지 않기, 리랭커 사용 켜지 않기, 청킹 되돌리기, 잠금 없음).
  - Minor, 잠금 시험이 없었다. `lock_knowledge_base_settings`의 키를 `KNOWLEDGE_BASE_SETTINGS_LOCK_KEY`로 공개하고(`catalog.py`), 다른 연결이 그 잠금을 쥔 동안 준비 명령이 기다리고 풀리면 끝나는 시험을 더했다. 잠금 줄을 지운 변이가 이 시험을 빨갛게 한다.
  - Minor, `domain/entities.py`의 최소 점수 주석 "리랭커가 없는 지식베이스에는 둘 수 없다"가 거짓이었다. 리랭커가 빠져도 값이 남을 수 있고 그때 검색은 `search_unavailable`이다(ADR 0029). 그 말로 고쳤다.
  - Minor, 업그레이드 원고의 "넷"이 서문과 끝 단락을 빠뜨렸고 `search_unavailable`과 리랭커 사용 칸의 한계가 없었다. "그 밖에 …여섯"으로 고치고 두 항목을 더했다.
  - Minor, `deploy/standalone/README.md`의 청킹 전략 거절 문장이 이제 처음 만들 때만 맞았다. 고쳤다. `bootstrap.py`의 같은 내용의 주석에는 최소 점수 짝 검사를 더했다.
  - Nit, 시험 이름 `…처음_만들_때만_거부된다`는 본문이 거부되지 않음을 본다. `…이미_만든_뒤에는_거부되지_않는다`로 고쳤다.
- 남긴 것:
  - Minor, `read_reindex_reasons`가 `(이름, UUID, 까닭들)` 삼중 튜플을 낸다(Data Clumps). 칸 하나를 더하자 `bootstrap.py`, `main.py`, 시험 셋이 함께 바뀌었다. 지금 세 군데뿐이고 NamedTuple로 묶는 것은 이 티켓의 요구가 아니라 두었다.
  - Nit, `_ensure_default_group`과 `_ensure_default_knowledge_base`가 `(값, 만들었는지)`를 낸다. 호출이 둘뿐이고 만들었는지를 따로 읽을 길이 없어 두었다.
  - Nit, 이름이 `default`인데 표시가 없는 그룹이 있고 표시가 선 그룹이 없는 상태(손으로 고친 DB)에서 `RuntimeError("기본 그룹이 없다")`가 난다. 마이그레이션이 표시를 세우고 표시를 옮기는 길을 명세가 막아 정상 경로에서는 나오지 않는다. 명세 축도 같은 자리를 짚었다.

**명세 축.** Critical·Major 없음. Minor 일곱. 수용 기준 열두 줄에 모두 대응이 있고 체크 표시는 틀리지 않았다.
- 고친 것:
  - (c) `deploy/standalone/README.md` 9절 "리랭커 켜기"가 거짓이었다. 이제 "리랭커 사용"이 꺼진 기본 지식베이스는 `RAG_DEFAULT_RERANKER_URL`을 새로 적어도 주소를 받지 않고, 이 칸을 켜는 화면(티켓 07)은 아직 없다. 9절에 그 한계를 적고 업그레이드 원고에도 적었다. 절의 걸음 자체는 설치 안내를 화면이 들어온 뒤에 고치는 티켓 14가 맡는다(`.scratch/group-kb/issues/14-install-guide-and-acceptance-scene.md`, 명세 "고칠 문서").
  - (a) 업그레이드 시험의 이름에 "재색인은 필요하지 않다"가 들어 있는데 그 단언이 없었다. 그 둘은 이웃의 기존 시험이 맡으므로 이름을 실제 단언(`…리랭커_사용은_주소의_유무를_따른다`)에 맞췄다.
- 남긴 것:
  - (a) 명세는 이름을 고친 뒤 "적지 않은 호출이 같은 곳으로 가는지"를 본다고 적었다. 시험은 수집과 원천 만들기만 본다. `rag-engine ingest` 명령은 같은 `require_group`을 지나므로 따로 시험하지 않았다. 지식베이스를 적지 않은 검색은 이 티켓의 범위 밖이다.
  - (b) 회고가 고친 대기열 항목 둘(`submit-reentry-guard-unstated`, `manual-full-pytest-sequential`)이 이 변경에 들었다. 일지에 적혀 있고 별도 PR로 나누지 않는다.
  - (d) 값 맞추기와 재색인 시작이 겹치면 서로 기다린다. 명세가 인정한 비용이다. `_follow_moved_endpoint`는 모델과 차원이 같은 판만 고쳐 재색인 중인 옛 판의 주소는 그대로다. 되살아나는 값은 없다.

다시 돌린 명령: `ruff check`, `ruff format --check`가 초록이고, 변이 표 둘은 모두 기대대로 빨강이다. 소스가 바뀐 뒤의 전체 pytest, `pyright`, `lint-imports`, 웹 검증은 커밋이 부르는 pre-commit의 결과로 갈음한다.

커밋 `2e289bac`의 pre-commit 결과: 전체 통과. 병렬 검사 1020초(pytest 1019.9초, web 358.7초, pyright 48.6초), 실패한 검사 없음. 따옴표 경고 하나는 막지 않는 경고다.

## PR 직전 리뷰

`coderabbit-review`(CLI 0.7.5, `coderabbit review --agent --committed --base origin/dev`)를 돌렸다. `Seat: not assigned`(`Plan: Free`)에서도 리뷰가 `review_completed`로 끝까지 돌았고 파일 40개에 지적 2건이었다. 처음 시도는 `--committed`와 `--include-untracked`를 함께 쓸 수 없다는 오류로 즉시 끝나 한도를 쓰지 않았다(작업 트리가 깨끗해 뒤의 것을 뺐다). 밀어 본 주장 다섯(잠금 먼저, 리랭커 사용에 따른 주소 쓰기, 임베딩 주소만 옮겼을 때의 따르기, 0008의 올리기와 내리기, 새 줄 모양)은 코드를 읽어 모두 맞다고 확인했다(시험은 돌리지 않았다).
- 고친 것:
  - Minor, `.scratch/backup-upgrade/spec.md` 345행이 옛 줄 모양(`재색인 필요: <이름> (<까닭 코드들>)`)을 적고 있었다. 살아 있는 명세라 새 모양(UUID 포함)으로 고치고, UUID를 더한 까닭은 `.scratch/group-kb/spec.md` "이름과 식별자"(147행)를 가리키게 했다. `git grep --untracked`로 본 나머지 잔존은 닫힌 티켓 `backup-upgrade/issues/02`(기록)와 이 변경의 새 모양뿐이다.
- 남긴 것:
  - Minor, `default_records.py`의 `_with_installation_values`는 리랭커 사용이 꺼진 지식베이스에 리랭커 주소가 남아 있어도 비우지 않는다. 지금은 그 상태가 생기는 길이 없다(0008이 주소나 최소 점수가 있는 행을 참으로 세우고, 사용을 끄는 수정은 아직 없다). 받는 쪽은 티켓 07의 12번째 줄("끄면 비운다")과 11번째 줄(수정과 준비 명령이 겹쳐도 끈 지식베이스에 주소가 다시 적히지 않는 시험)이고, 07은 06을 거쳐 04·05에 막혀 있다.
  - Minor, 빈 DB에서 준비 명령 둘이 동시에 돌아 기본 그룹이 하나만 남는지를 보는 시험이 없다. 잠금 시험은 이미 준비된 DB에서 잠금을 쥔 연결을 기다리는지만 본다. 잠금이 첫 문장이고 변이 표가 잠금 줄을 지우면 빨강이 됨을 확인했으므로 두었다.
  - 오탐 하나: 목록을 읽은 뒤 새로 만들어진 지식베이스가 이번 맞추기에서 빠질 수 있다는 지적. 이 브랜치에서 지식베이스를 만드는 길은 준비 명령 하나뿐이다. 새 행에 설정값을 베끼는 일과 겹침 시험은 티켓 06이 맡는다(`.scratch/group-kb/issues/06-knowledge-base-create-and-view.md`).

## PR 봇 첫 회차(PR 218)

claude-review는 지적 없음이고 CodeRabbit은 Major 셋과 Minor 둘을 냈다. 검사는 모두 초록이었다.
- 고친 것(둘 다 Minor, 첫 회차라 지적마다 판단했다):
  - `.scratch/search-eval/spec.md` 202행의 "`migrate`는 아무것도 쓰지 않고 종료 코드 1"이 거짓이었다. 거부를 `Settings`에서 유스케이스로 옮긴 이 변경 탓에 거부가 스키마를 올린 뒤에 난다(`bootstrap.py`의 `migrate_database`가 `upgrade_to_head` 다음에 유스케이스를 부른다). "기본 레코드를 만들지 않고"로 고치고 올라간 스키마가 남는다고 적었다. 같은 문구를 `git grep --untracked`로 찾았고 다른 `아무것도 쓰지 않고`는 모두 다른 맥락이다.
  - 업그레이드 원고가 `rag-engine backup create`를 일러 주는데 `v0.1.0-rc.3`까지에는 그 명령이 없다(`git grep -c backup v0.1.0-rc.3 -- src/rag_engine/main.py`가 비고 rc.4는 44줄이다). 설치 안내가 이미 "백업 명령이 없던 릴리스에서 올릴 때"를 갖고 있어(`deploy/standalone/README.md` 746행) 그 절을 가리키는 구절을 더했다. 같은 원고에 "지금 판에는 청킹과 최소 점수를 고치는 화면이 아직 없다"도 더했다(아래 Major 1이 짚은 사실).
- 남긴 것(Major 셋, 같은 뿌리): `default_records.py`가 (1) 이미 만든 지식베이스의 청킹, (2) 리랭커를 뺀 뒤 남은 최소 점수, (3) 리랭커 없이 시작한 지식베이스의 리랭커 사용을 설정 파일로 바꾸게 하지 않는데 이 판에는 화면이나 관리 API가 없다는 지적이다. 사실이고 이 변경이 정한 모양이다. 책임 근거는 ADR 0029(설정 파일은 처음 만들 때만 심는다)와 그 이력 2026-12-14, ADR 0017 이력 2026-12-14, 명세 `.scratch/group-kb/spec.md` 29·305·383행(383행은 "설정 파일의 조각 크기를 바꾸는 길은 이 기능 뒤에는 재색인을 일으키지 못한다"고 이 결과를 적었다)이다. 받는 쪽은 티켓 07이다(`.scratch/group-kb/issues/07-knowledge-base-settings-edit.md`: 9번째 줄의 `min_score` `null`로 비우기와 청킹 수정, 12번째 줄의 리랭커 사용 켜기, 13번째 줄의 청킹 수정과 재색인, 15번째 줄의 리랭커 서버가 없는 설치의 화면). 07은 06을 거쳐 04·05에 막혀 있다. 그 틈은 이 PR이 병합된 dev에만 있고, 업그레이드 원고와 `deploy/standalone/README.md` 9절에 적었다. 틈이 닫히기 전에 dev가 main으로 오르면 그 알림이 릴리스 노트에 실린다.

## 다음

**다음 작업은 group-kb 04다**(`.scratch/group-kb/issues/04-reconcile-knowledge-base-job.md`). 03이 병합되면 04와 05가 막힌 것이 없다.

이어받을 상태:
- 봇이 짚고 뒤로 넘긴 일(PR 218 CodeRabbit 첫 회차의 Major 셋)은 티켓 07이 맡는다. 청킹 수정과 `min_score`를 `null`로 비우는 수정과 리랭커 사용 켜기를 07이 짓고(9, 12, 13, 15번째 줄), 그 사이 dev에는 이 값들을 바꿀 길이 없다. 07을 짓는 세션은 위 "PR 봇 첫 회차" 절을 읽는다.
- 이 브랜치는 커밋 `2e289bac`(제목 `feat!:`) 뒤에 PR 직전 리뷰의 반영 커밋을 하나 더 얹어 PR로 연다. 병합은 사용자가 요청했다.
- 이 PC에서 무거운 실행(전체 pytest, 커밋의 pre-commit, 웹 검증, 사진 정답 갱신)은 한 번에 한 세션만 돈다. 슬롯은 중재 세션(`커밋 실패 중재 처리`)에 요청한다.
