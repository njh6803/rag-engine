# group-kb 14: 설치 안내를 고치고 브라우저 장면 하나로 기능 전체를 밟는다 · 2026-12-23

`group-kb` 기능의 마지막 티켓(`.scratch/group-kb/issues/14-install-guide-and-acceptance-scene.md`)을 구현한 세션의 기록이다(Sonnet 5.6, 다른 세션이 연 세션). 브랜치는 `feature/14-install-guide-and-acceptance-scene`이고, 사용자가 PR 병합까지를 함께 요청했다.

## 시작할 때 확인한 것

- 선행 티켓 01~13과 15, 하네스 티켓 `review-bot-contract-version-exception`이 dev에서 done이었다. 진단 묶음 색인 점검 판정은 닫혔다.
- 주 체크아웃을 `tidy-checkouts`로 당겼다(e15dec11 → ca0004a9). `public-demo-after-0-1` 워크트리는 쉬는 세션이 쥐고 있어 `end-holders`를 치지 않고 남겼다. 휴지통에 남은 `eval-screen-design` 두 항목은 다른 프로세스가 쥐고 있어 남겼다.

## 구현

- 브라우저 장면용 서버 묶음(`web/apps/admin/e2e/stack.ts`)에 가짜 리랭커(8111)와 준비 명령을 다시 돌리는 `rerunMigrate()`를 더했다. 묶음의 청킹은 512/64, 최소 점수는 0이고, 장면이 고치는 값은 400/40/0.05다. 최소 점수 0은 다른 장면의 검색 결과를 거르지 않는다.
- 새 장면 `web/apps/admin/e2e/group-kb.e2e.ts`가 여섯 걸음을 밟는다. 기본 지식베이스의 설정은 `afterEach`에서 원래대로 돌리고, 장면이 만든 지식베이스는 지운다. `reindex.e2e`가 모든 지식베이스의 색인 버전을 낡게 만들기 때문이다.
- `tests/support/tei_stub_main.py`가 모델 이름을 받는다(가짜 리랭커가 `/info`에 리랭커 모델을 내야 한다).
- 설치 안내: 3-1에 설정 파일의 청킹·최소 점수 값, 6절에 "그룹과 지식베이스", 9절에 화면에서 리랭커 사용을 켜는 걸음, 18절 "임베딩 모델을 바꿀 때"를 더했다. `compose.yaml`이 임베딩 모델 이름을 `command`에 적어 두고 안내는 `compose.yaml`을 고치지 말라고 하므로, 18절은 `compose.override.yaml`로 `command`를 바꾼다. compose가 `command`를 통째로 바꾸는 것은 `docker compose config`로 봤다. 18절의 걸음 전체는 쳐 보지 않았고 안내에도 그렇게 적었다.
- 기능 단락(`docs/release-notes/features/group-kb.md`)과 기능 계획의 끝 줄을 실었다.

## 셀프 리뷰 (커밋 전, 2026-12-23)

범위: base `ca0004a96256b53471da439218aa066b8583262a`, 커밋 0개, 작업 트리의 변경 7개 파일과 미추적 3개.

표준 축(Sonnet·high) 보고: Critical 0, Major 2, Minor 4, Nit 3.

- [Major] `.scratch/plan.md`를 다시 만들지 않았다(`plan_table.py --check` 종료 1).
- [Major] 업그레이드 원고 `default-mark-and-settings-seed-only.md`에 "지금 릴리스에는 … 고치는 화면이 없으므로"가 남았다(같은 릴리스에 화면이 실린다).
- [Minor] 9절의 "그런 설치에서 올라온 설치에서는 꺼져 있습니다"에 반례가 있다(옛 릴리스에서 리랭커를 켜고 올린 설치, 마이그레이션 0008).
- [Minor] 일지에 검사 결과, e2e 결과, "다음" 절이 없다.
- [Minor, 판단] 장면이 지식베이스를 만든 뒤 UUID를 읽기 전에 실패하면 지식베이스가 남는다.
- [Minor, 판단] `issueReaderToken`이 네 번째 사본이고 `SAMPLE_PDF`·`SAMPLE_QUERY`·`INGEST_MS`도 되풀이된다.
- [Nit] 6절 "수집 중"에서 "성공"은 실패·건너뜀 문서에는 맞지 않는다.
- [Nit] 14절이 18절의 `compose.override.yaml`을 모른다.
- [Nit] `stack.ts` 주석에 다른 장면의 검색도 리랭커를 지난다는 말이 없다.

명세 축(본 세션의 모델) 보고:

- [Major] 업그레이드 원고의 옛 말 세 곳(표준 축과 같다).
- [Major] 장면의 `save()`가 저장 완료를 기다리지 않는다. 요청 중의 `aria-disabled`를 `toBeDisabled`가 꺼짐으로 세어, 바로 뒤의 `rerunMigrate()`가 PATCH보다 먼저 돌 수 있다.
- [Minor] 9절의 "아래 넷을 합니다"가 리랭커 없이 시작한 설치에는 맞지 않는다.
- [Minor] 6절의 저장 공간 문장에 걸리는 시간의 규모가 없다(명세 246행 "몇 분").
- [Nit] 장면의 뒷정리 틈(지식베이스 UUID를 늦게 적음, 되돌리기 단언이 실패하면 삭제를 건너뜀).
- [Nit] `openDefaultOf`의 h1 단언은 목록 화면에도 참이다.
- [Nit] 바꾸지 않은 `e2e/database.ts` 머리의 "설정을 고치는 API 가 없고"가 거짓이다.

고친 것:
- [두 축 Major] 업그레이드 원고의 세 문장을 화면에서 고치는 길로 바꿨다.
- [명세 Major] `save()`가 PATCH 응답 200을 기다린다.
- 뒷정리는 지식베이스 UUID를 주소에서 먼저 적고, 되돌리기 단언은 `expect.soft`라 삭제를 건너뛰지 않는다. `openDefaultOf`는 주소를 단언한다.
- 9절은 화면 걸음이 하나 더 있다고 머리에 적고, "꺼져 있습니다"의 조건을 "리랭커 없이 시작해 켠 적이 없는 설치"로 고쳤다. 6절에 "몇 분"과 "색인이 끝난 문서부터"를, 14절에 18절의 override를 적었다.
- `stack.ts` 주석에 다른 장면의 검색도 리랭커 스텁을 지난다는 것을, `database.ts` 머리를 지금 사실로 고쳤다.
- 장면을 돌린 뒤 티켓을 `done`으로 바꾸고 `.scratch/plan.md`를 다시 만들었다(`plan_table.py --check` 통과).

남긴 것:
- [표준 판단] `issueReaderToken`과 상수의 되풀이: 고치려면 이 티켓이 손대지 않은 장면 파일 세 개를 함께 바꿔야 하고 판단 항목이다.

리뷰 뒤 다시 쓴 사실 문장(그대로 옮긴다).

업그레이드 원고 `default-mark-and-settings-seed-only.md`:
- "이제는 이 값들을 관리자 페이지에서 고치므로 준비 명령이 덮어쓰지 않습니다."
- "이미 만든 지식베이스의 이 값들은 관리자 페이지의 지식베이스 화면에서 지식베이스마다 고칩니다. 청킹을 고친 지식베이스는 재색인을 시작해야 새 값이 색인에 반영됩니다."
- "지식베이스 화면에서 최소 점수 기본값을 비우거나, 설정 파일에 리랭커 주소를 다시 적고 `rag-engine migrate`를 돌리면 풀립니다."
- "리랭커 없이 시작해 켠 적이 없는 설치는 쓰지 않는 것으로 기억됩니다. 그런 설치에서는 설정 파일에 리랭커 주소를 새로 적어도 지식베이스에 적히지 않으며, 관리자 페이지의 지식베이스 화면에서 "리랭커 사용"을 켜고 저장해야 합니다."

설치 안내:
- "켜는 설치는 아래 넷을 합니다. 리랭커 없이 시작한 설치는 그 뒤에 화면에서 지식베이스마다 "리랭커 사용"을 켜는 걸음을 하나 더 합니다(이 절의 끝부분)."
- "이 칸은 기본 지식베이스를 처음 만들 때 `.env`에 리랭커 주소가 있었거나, 올라오기 전에 리랭커를 쓰던 지식베이스면 켜져 있습니다. 리랭커 없이 시작해 켠 적이 없는 설치에서는 꺼져 있습니다."
- "문서가 있는 그룹을 넣으면 그 문서들은 "수집 중"으로 보이다가, 색인이 끝난 문서부터 "성공"이 됩니다."
- "데이터베이스의 저장 공간이 비는 데는 몇 분이 걸릴 수 있습니다(조각이 많을수록 오래 걸립니다)."
- "`.env`, `tls/`, `models/`, `sources/`, 12절이나 18절에서 만든 `compose.override.yaml`은 그대로 둡니다."

순번을 받아 돌린 것(2026-12-23):
- `tests/tools/test_deploy_guide.py` 14개 통과(82.7초).
- `pnpm -C web e2e` 20개 통과(6.9분, `next build` 포함). 새 장면 `group-kb.e2e.ts`는 25.3초. 테스트 DB는 55432가 Windows 예약에 걸려 45433의 임시 컨테이너를 썼다.
- 변이 확인: `default_records._with_installation_values`가 청킹과 최소 점수를 설정 파일 값으로 덮어쓰게 잠깐 고치고 새 장면만 돌렸더니 4걸음에서 빨강이었다(조각 최대 크기 기대 400, 실제 512). 원복해 `src/`에 변경이 남지 않았다.

다시 돌린 것(순번이 필요 없는 것): `ruff check`, `ruff format --check`, `pyright`, `lint-imports`, e2e 폴더의 `tsc`·`eslint`·`prettier`가 통과했다. 설치 안내 시험의 판정 함수를 직접 불러 빠진 낱말과 내부 말이 없는 것을 봤다. pytest와 playwright는 순번을 받고 돌린다.

## PR 직전 리뷰 (커밋 전, 2026-12-23)

CodeRabbit CLI 0.7.5(`Plan: Free`, `Seat: not assigned`), 스테이지한 13개 파일, base `ca0004a9`. `review_completed`, 지적 1건(Critical 0, Major 0, Minor 1).

- [Minor] `group-kb.e2e.ts`의 `afterEach`: 기본 지식베이스 설정을 되돌리는 요청이 예외를 던지면 장면이 만든 지식베이스의 삭제가 돌지 않는다.

고친 것: 삭제를 `finally`에 두었다. 이 고침은 손으로 돌린 e2e 뒤의 것이고 뒷정리만 바꾼다. 손으로 다시 돌리지 않았고 PR의 CI `e2e` 잡이 돌린다.

## PR 리뷰 반영 (PR 243, 2026-12-23)

CI는 첫 회에 모두 통과했고 claude-review는 지적이 없었다. CodeRabbit이 설치 안내 18절에 두 건을 냈다(Major 1, Minor 1).

- [Major] 안내한 모델 교체 절차로는 재색인이 실패하고 조각이 없는 색인으로 전환된다. **맞다.** 재색인 작업은 만드는 중인 버전과 함께 현재 버전에도 쓰는데(`app/live_versions.py`, `app/index_document.py`의 `_replace_chunks`), 현재 버전에는 옛 모델이 적혀 있어 임베딩 서버의 모델 확인(`adapters/tei.py`의 `_verify`)이 일시 실패를 낸다. 스텁 임베딩 서버로 재현했다(`.scratch/group-kb/probes/embedding_model_swap/`, 출력 `run_out.txt`).
- [Minor] 새 모델의 최대 입력 길이도 교체 전에 확인하라. 반영했다.

결함은 이 PR이 만든 것이 아니라 재색인 코드에 있던 것이고, ADR 0029와 명세가 정한 "설정 파일을 고쳐 다시 띄운 뒤 지식베이스마다 재색인한다"가 문서가 있는 설치에서 되지 않는다. 제품 코드의 고침은 지금 버전을 언제 건너뛸지를 새로 정해야 해서 이 티켓에 넣지 않았다. 18절은 문서를 색인한 설치에서는 바꾸지 말라는 것, 이미 바꾼 때의 되돌리는 길, 문서가 없는 설치의 걸음으로 다시 썼고 시험의 낱말 하나를 바꿨다. 티켓의 첫 수용 기준에 못 지킨 까닭을 적었다.

처음 쓴 절의 "재색인이 끝난 지식베이스부터 검색이 돌아옵니다"는 코드를 따라가거나 돌려 보지 않고 명세의 문장을 옮긴 것이다. 셀프 리뷰와 PR 직전 리뷰가 놓쳤고 PR 리뷰가 잡았다. 대기열 `guide-outcome-claimed-without-running` 1회차.

## 회고

후보 8개: 승인 6(회차 3, 새 항목 3), 기각 2, 넘김 0. 반영은 모두 대기열에 둔다(더하는 것이고 추가 기준 횟수 전이거나, 이미 chore를 기다리는 항목이다). 만료할 항목은 없었다.

- 승인: 화면을 만든 뒤에도 "화면이 없다"는 문장이 남았다(업그레이드 원고 세 문장, `e2e/database.ts` 머리). 사건: 셀프 리뷰 두 축. 층: 이미 있는 작업 규약 4를 어긴 것이라 회차를 센다. `decision-word-residue-after-fix` 22회차.
- 승인: Git Bash가 도커의 컨테이너 경로를 윈도 경로로 바꿨다. `docker-msys-path-conversion` 3회차.
- 승인: 55432가 Windows 예약에 걸려 임시 컨테이너를 따로 띄웠다. 열린 항목이 처방한 사건이다. `test-db-port-excluded-by-windows` 6회차.
- 승인: 장면의 `save()`가 요청 중의 `aria-disabled`를 저장 완료로 읽었다. 사건: 셀프 리뷰 명세 축. 층: 린트는 거짓 양성이 나서 지침. 새 항목 `e2e-wait-on-disabled-counts-pending` 1회차.
- 승인: `merge.md`가 Read 상한을 넘어 나눠 받았다. 새 항목 `merge-md-exceeds-read-cap` 1회차.
- 승인: `tools/` 파일 하나를 읽자 훅 시간 기록이 대부분인 `rules/tools.md`가 실렸다. 새 항목 `tools-md-hook-timings-load-on-tool-read` 1회차.
- 기각: heredoc 83줄을 `hook_bash_heredoc`이 막았다. 이미 있는 훅이 그 자리에서 알렸다.
- 기각: 장면의 헛도는 h1 단언, 뒷정리 틈(셀프 리뷰와 CodeRabbit). 시험 품질을 리뷰가 잡은 것이라 리뷰가 제 몫을 했다.

## 다음

- `group-kb` 기능은 이 티켓으로 끝났다. 전체 계획의 프론티어는 `eval-screen`이고 다음 작업은 병합 뒤 next-session 지시문이 정한다.
- **제품 결함: 문서를 색인한 설치에서 임베딩 모델을 바꾸면 재색인이 실패하고 색인이 빈다**(위 "PR 리뷰 반영"). 고치는 티켓이 필요하다. 재현은 `.scratch/group-kb/probes/embedding_model_swap/probe_test.py`이고 그대로 빨간 시험의 출발점이 된다. 고치면 설치 안내 18절과 `tests/tools/test_deploy_guide.py`의 낱말을 함께 되돌린다. 0.1.0을 내기 전에 고칠지는 사용자가 정할 일이다.
- 설치 안내 18절의 걸음 전체(문서가 없는 설치)는 개발 PC에서 쳐 보지 않았다. 안내에도 그렇게 적었다. `release-0-1`이 깨끗한 설치로 확인할 때 함께 볼 자리다.

