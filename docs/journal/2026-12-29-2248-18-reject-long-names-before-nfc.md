# group-kb 18: 너무 긴 이름은 글자를 정리하기 전에 거절한다 · 2026-12-29

티켓은 `.scratch/group-kb/issues/18-reject-long-names-before-nfc.md`, 브랜치는 `feature/18-reject-long-names-before-nfc`(`origin/dev`의 `03a9cc89`에서 땄다)다. 클라우드 세션이고 사용자가 요청한 범위는 티켓을 만들고 고치는 것과, 이어서 받은 "기능 브랜치로 PR"이다. 병합은 저장소 규약(`next-session`의 `merge.md`)대로 이 세션이 한다. 날짜와 시각은 컨테이너의 `date`(UTC)다.

## 한 일

- `domain/nfc.py`를 새로 두었다. 상한의 네 배를 넘는 글은 NFC를 하지 않고 그대로 돌려주는 `compose_within`이다. 질의, 글귀, 꼬리표, CSV의 문체 칸이 쓰던 규칙을 옮겼다.
- `domain/resource_names.py`의 `tidy_name`이 제어 문자를 원문에서 먼저 거절하고, 이어진 공백을 줄인 뒤에 `compose_within`을 부른다. 그룹, 지식베이스, 평가 세트의 이름이 이 함수를 지난다.
- 시험을 먼저 더했다. 새 시험 4개가 긴 글이 NFC에 그대로 넘어가 빨갰고, 고친 뒤 초록이었다.

## 셀프 리뷰 (커밋 전)

범위: base `03a9cc89`, 커밋 0개, 고친 파일 5개(도메인 넷, 시험 하나), 미추적 2개(`domain/nfc.py`, 티켓).

### 표준 축 (Critical 0, Major 0, Minor 4, Nit 4)

- 고쳤다. 프로브 README 표의 "근거로 드는 곳"이 옛 파일을 가리켰다.
- 고쳤다. 티켓 Comments의 "손으로 봤다"에 명령과 무작위 글을 만든 방법이 없었다.
- 고쳤다. 티켓 Comments의 "131,000자가 25초"에 잰 조건(부호를 몰아 놓은 글, 3.12.13)이 없었다.
- 고쳤다(Nit). `nfc.py` 독스트링이 프로브를 폴더로 가리킨 것, 쓰는 곳 목록에서 CSV 문체 칸이 빠진 것, `compose_within` 독스트링이 부르는 쪽에 길이 검사가 있다고 전제한 것, "NFC는 공백을 만들거나 없애지 않는다"에 커밋한 근거가 없던 것(모든 코드 포인트를 보는 시험을 더했다).
- 남겼다. NFC에 넘어간 글을 모으는 도우미 `_normalized`가 시험 파일 세 곳에 있다. 파일마다 읽히는 편이 낫다고 봤다.

### 명세 축 (빠진 것 0, 범위 넘침 0, 틀린 동작 0, 문서 지적 2)

- 표준 축의 프로브 README와 "손으로 봤다" 지적과 같다. 둘 다 고쳤다.

## PR 직전 리뷰

`coderabbit` 명령이 이 컨테이너에 없어 내장 `/security-review`(보안)와 `bug-perf-review` 서브에이전트(버그·성능)로 갈음했다. 범위는 `origin/dev...HEAD`(머리 `618c3d03`)다.

- 보안 축: 지적 없음.
- 버그·성능 축: 지적 없음.

## PR

- [PR #332](https://github.com/njh6803/rag-engine/pull/332)(base `dev`).
- 커밋 `15ad7a6c`의 pre-commit은 모두 통과했다.
- `origin/dev`의 `d82d7d51`(PR #326)을 합친 뒤 `tools/run_checks.py`가 모두 통과했다(pytest 2102.7초).
- 그 뒤 들어온 `bd1ecd5c`(PR #329)를 합친 뒤에는 전체를 다시 돌리지 않았다. 린트, 서식, import 경계, 형제 겹침, 지침 검사와 `tests/domain`, `tests/test_plan_status.py`, 평가 도구 시험 넷을 돌렸고 937개가 통과했다. 그 커밋이 `src/`와 `tests/`를 고치지 않았기 때문이다.

## 남긴 위험

- 상한의 네 배 이내인 글은 전처럼 NFC를 한다. 이름은 200자, 평가 세트 이름은 400자까지다.
- 이름을 받는 요청 모델에는 여전히 길이 제한이 없어 큰 본문을 그대로 받는다(코드를 읽었다). 제어 문자 검사와 공백 줄이기는 받은 글 전체를 한 번 훑는다.

## 회고

후보 5개: 승인 3, 기각 2, 넘김 0.

1. 승인(회차). 티켓의 근거 문장이 `docs/agents/issue-tracker.md` 프로브와 근거 절을 어겨 셀프 리뷰가 잡았다(명령 없는 "손으로 봤다", 조건 없는 25초). `measured-claim-conditions-after-guideline`에 56회차를 더했다. 55회차까지는 열린 PR 325, 327, 330이 먼저 적었다.
2. 승인(회차). 셀프 리뷰와 PR 직전 리뷰의 보고를 받은 턴에 일지로 옮기지 않았다. 컨텍스트가 압축된 뒤 세션 기록을 스크립트로 뒤져 보고를 다시 읽었다. `review-report-journal-lag`에 35회차를 더했다.
3. 승인(더함, 1회차). 프로브를 근거로 드는 글을 다른 파일로 옮기면서 프로브 README 표를 고치지 않았고 셀프 리뷰 두 축이 잡았다. 새 항목 `probe-readme-citer-stale-after-move`를 만들었다.
4. 기각. 손으로 친 pytest에 테스트 데이터베이스 주소를 주지 않아 오류 105건이 났다. 시험이 그 자리에서 알렸고 값은 `CLAUDE.md`에 있다.
5. 기각. `python3` 직접 호출, 긴 heredoc, 뒤처진 브랜치의 푸시는 훅이 막은 자리에서 바로 길을 바꿨고 잃은 것이 없다.

## 다음

- eval-screen 28의 일지가 남긴 이름 칸의 위험은 이 티켓으로 닫았다. 새로 넘기는 일은 없다.
- 다음 기능 작업은 `.scratch/plan.md`의 프론티어(`eval-screen`, `qdrant-search`)에서 고른다.
