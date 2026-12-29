# 평가 근거 확인의 로그 시험이 가끔 실패하던 것을 고친다 (harness evidence-check-log-test-flake)

시각은 한국 시각이다. 이 세션은 클라우드 세션이다.

## 한 일

- `tests/server/test_admin_evidence_check.py`의 로그 시험이 가끔 `http_request 이벤트가 4개 오지 않았다(3개)`로 실패하던 것을 고쳤다. 원인은 준비 픽스처의 마지막 요청(평가 세트 생성)의 로그 줄이 준비 단계와 실행 단계 사이, `capsys`가 닫힌 틈에 찍히는 것이었다. 줄의 수를 세는 대신 거절한 요청의 줄을 기다린다. 제품 코드는 그대로다. 근거와 명령은 티켓 `## Comments`에 있다.
- 재현 프로브 `.scratch/harness/probes/capsys_phase_gap/`를 더했다.

## 갈린 곳

- 사용자는 로그인 로그의 차례를 의심했는데(추측이라고 밝혔다), 빠지는 줄은 세트 생성의 것이었고 차례가 아니라 캡처 밖으로 나가는 것이었다.
- 대기 시간을 늘리거나 개수를 3으로 낮추는 길은 버렸다. 줄은 늦는 것이 아니라 읽히지 않고, 개수를 낮추면 거절한 요청의 줄이 오기 전에 단언할 수 있다.

## 셀프 리뷰

범위: base `c372c89`, 커밋 0개. 바뀐 추적 파일 2개(시험, 프로브 README)와 새 파일 3개(티켓, 프로브 플러그인, 출력). 표준 축은 sonnet·high, 명세 축은 이 세션의 모델이다.

### 표준 축 보고와 판정

1. 티켓의 "손으로 봤다"에 명령이 없다(`issue-tracker.md` "프로브와 근거"). 판정: 맞다, 고친다.
2. `gap_out.txt`를 커밋한 파일만으로 다시 낼 수 없고, 종료 코드만 있어 실패 까닭이 출력에 없다. 판정: 맞다, 고친다.
3. 플러그인 독스트링의 "평가 세트 생성 요청의 줄만"이 거짓이다. 경로만 봐서 같은 경로의 `GET`도 늦는다. 판정: 맞다, 고친다.
4. 시험 주석과 티켓이 프로브를 폴더로 가리킨다. 판정: 맞다, 고친다.
- (판단) 대기 루프가 `LogCapture.events`의 기한 루프와 겹친다. 판정: 남긴다. 저장소의 다른 시험도 같은 꼴의 루프를 그 자리에 두고(`test_admin_search.py`의 `_wait_for_request_lines`, `test_admin_document_chunks.py`), 도우미를 `tests/harness.py`로 모으면 이 티켓 밖의 시험 파일까지 고친다.
- (판단) `rejected`는 요청 ID다. 판정: 맞다, `rejected_request_id`로 바꾼다.
- "49개 파일 888개 통과"는 같은 모양이 없다는 근거로 약하다(한 번씩 돌렸고, 고치기 전 시험도 틈만으로는 매번 실패하지 않는다). 판정: 맞다, 티켓에 그 한계를 적는다.
- 주장 검증: capsys가 닫히는 것, 로그를 찍는 때, 픽스처의 마지막 요청, 대기 루프가 `AssertionError`로 끝나는 것, 49개·888개가 맞다고 보고했다. `late=50 gap=200`에서 고치기 전 시험은 10번 모두 실패, 고친 시험은 10번 모두 통과했고, 유출 변이도 마지막 단언에서 잡혔다고 보고했다. 100·200·300회 수치는 다시 재지 않았다.

### 명세 축 보고와 판정

빠진 요구, 요청 밖 동작, 시험의 구현 오류는 없다고 보고했다. 단언의 범위는 줄어들지 않았다고 봤다(표식이 실리는 유일한 요청인 거절 요청의 줄은 전에도 지금도 검사 대상이다). 고치기 전 시험은 200회 중 5번 실패했고 대기를 60초로 늘려도 실패했으며, 준비 단계의 모든 `http_request` 줄을 50ms 늦추고 틈 200ms를 둔 더 센 조건에서도 888개가 통과했다고 보고했다.

1. 플러그인 독스트링의 "세트 생성 줄만"이 거짓이다(표준 축 3과 같다). 판정: 맞다, 메서드 조건을 더했다.
2. `gap_out.txt`를 만드는 스크립트가 없고 출력에 실패 글귀가 없다(표준 축 2와 같다). 판정: 맞다, `run.py`를 더했고 출력에 `AssertionError` 줄을 적는다.

### 반영

- 고친 것: 플러그인의 늦추기 대상을 `POST`로 좁히고 `REPEAT`를 더했다. `run.py`를 더해 `gap_out.txt`를 다시 냈다. 시험의 변수 이름을 `rejected_request_id`로 바꾸고 주석이 프로브를 파일 이름으로 가리키게 했다. 티켓에 명령과 49개 파일 실행의 한계를 적었다.
- 남긴 것: 대기 루프를 `tests/harness.py`로 모으는 것(표준 축의 판단 항목. 까닭은 위).

### 커밋의 pre-commit

커밋 `c654e25`에서 모두 통과했다. 검사 러너의 pytest는 1616.4초였고 ruff, pyright, import-linter, `check-type-escapes`도 통과했다.

## PR 직전 리뷰

CodeRabbit CLI가 이 환경에 없어 `bug-perf-review`(버그·성능)와 내장 `/security-review`(보안)를 돌렸다. base는 `c372c89`다.

### bug-perf-review 보고와 판정

Critical과 Major는 없고 Minor 둘이라고 보고했다. 시험 파일의 고침에는 지적이 없고, 단언의 범위가 줄지 않았다고 봤다.

1. `run.py`가 시그널로 끊기면 고치기 전 시험의 사본(`test_*.py`)이 `tests/server/`에 남아 다음 전체 시험에 섞인다(코드를 읽어 판정했다고 보고했다). 판정: 맞다, 고친다.
2. 티켓의 "줄의 수를 세는 다른 호출" 목록에 `test_judge_settings_on_server.py`가 빠졌다. 판정: 맞다(그 파일의 `count=4` 호출은 요청이 모두 시험 본문 안이라 결론은 그대로다), 고친다.

- 고친 것: 사본의 이름을 pytest가 스스로 모으지 않는 `before_tmp_admin_evidence_check.py`로 바꾸고 `run.py`의 머리 설명에 그 까닭을 적었다. 바꾼 `run.py`를 다시 돌려 낸 `gap_out.txt`가 커밋한 것과 같았다. 티켓의 목록에 파일을 더했다.
- 남긴 것: 없음.

### security-review 보고와 판정

보고할 취약점이 없다고 했다. 제품 코드 변경이 없고 두 단언(응답과 로그에 표식이 없다)이 그대로라고 봤다.

## PR 리뷰 (PR #320)

- **dev 합치기.** 푸시하기까지 dev가 앞서 나가 세 번 합쳤다. `5aa371c`까지 합친 상태에서 고친 시험 100회 반복과 검사 러너, ruff가 모두 통과했다. 그 뒤의 `607e1ed`(문서와 시험 하나)를 합치고는 ruff, pyright, import-linter, `tests/tools/test_deploy_guide.py`만 다시 돌렸다. 둘째 커밋 `773640f`의 pre-commit도 모두 통과했다(pytest 1574.7초).
- **claude-review**(머리 `e7adcdc`): 지적 없음.
- **CodeRabbit**(머리 `e7adcdc`): 시간당 리뷰 한도로 리뷰 없음(`Review limit reached`). 한도가 풀린 뒤 다시 요청했고, 머리 `03ffed9`까지 리뷰해 조치할 지적이 없었다(`No actionable comments were generated in the recent review`). claude-review도 그 머리에서 지적이 없었고 CI는 모두 통과했다.
- **병합 직전의 dev.** `ab7e487`(cloud-next-session)이 들어와 합쳤다. 충돌은 없었고 ruff, pyright, import-linter, `tests/test_plan_status.py`와 그 PR이 고친 훅 시험 둘을 다시 돌려 통과했다.

## 회고

낸 후보 셋, 판정은 승인 1, 기각 2, 넘김 0이다. 만료할 항목은 `uv run python tools/queue_open_rows.py --ref origin/dev`에서 없었다.

- **`LogCapture`가 pytest 단계 사이에 찍힌 줄을 읽지 못해 병합된 시험이 가끔 실패한 것.** 판정: 승인(사건이 이 일이고, 도우미의 고침이며, PR 하나로 되돌린다). 대기열 `log-capture-drops-lines-between-phases`(1회차)에 뒀다. 이 PR은 사용자가 맡긴 시험 하나의 고침이라 도우미는 고치지 않았다.
- **클라우드 세션이 받은 `claude/` 브랜치를 커밋 검사가 코드 변경에 받지 않아, 올릴 브랜치를 물어야 하는 것.** 판정: 기각(이미 있는 검사가 그 자리에서 알리고, 검사를 넓히자는 제안은 이 세션에서 내지 않는다).
- **셸 명령의 실수(40줄 넘는 heredoc, 파이프 뒤의 종료 코드, `tail`에 파일 여럿).** 판정: 기각(앞의 둘은 있는 훅이 막거나 알렸고, 셋째는 비용이 없었다).

## 다음

- PR #320(`chore/evidence-check-log-test-flake` → `dev`)의 CI와 CodeRabbit을 확인하고, 통과하면 병합한다(사용자가 병합을 골랐다). 커밋 검사와 CI의 `ticket` 잡은 `claude/` 이름의 브랜치에 코드가 든 변경을 받지 않아, 세션이 받은 브랜치 대신 이 브랜치를 썼다.
- 병합 뒤 남는 일은 대기열 `log-capture-drops-lines-between-phases`(로그 도우미의 성질)다.
