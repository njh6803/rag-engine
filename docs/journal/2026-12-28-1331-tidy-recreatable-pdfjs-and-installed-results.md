# PDF 뷰어와 설치본 시험 결과 폴더가 있어도 병합된 워크트리를 지운다 (harness tidy-recreatable-pdfjs-and-installed-results)

시각은 따로 적지 않으면 한국 시각이다.

## 한 일

- 계기. 2026-12-28의 `/tidy-checkouts`에서 PR이 병합된 워크트리 12개가 `다시 만들 수 없는 무시된 항목`이라는 이유로 남았다. 까닭은 폴더 둘(`web/apps/admin/public/pdfjs/`, `test-results-installed/`)이었고, 사용자가 이렇게 골랐다.

  > 두 폴더 모두 추가 / 새 워크트리에서 티켓과 시험을 갖춰 고치고, 남은 워크트리는 아직 지우지 않습니다

- 고친 것. `tools/tidy_checkouts.py`의 `RECREATABLE_PATHS`에 PDF 뷰어의 자리를, `RECREATABLE_DIRS`에 시험 결과 폴더의 이름을 더했다. 시험은 `tests/tools/test_tidy_checkouts.py`에 있다.
- 워크트리는 지우지 않았다. 12개에서 두 폴더 말고 걸리는 무시된 항목이 없는 것은 읽기만 해서 확인했다.

## 갈린 곳

- PDF 뷰어는 이름이 아니라 자리로 더했다. `web/apps/admin/pdfjs/`에는 이 저장소가 쓴 코드가 있고, 루트 `.gitignore`도 뷰어를 자리로 무시한다. 시험 결과 폴더는 `.gitignore`가 이름으로 무시해 이름으로 더했다.

## 셀프 리뷰

범위는 base `fde2deb1`, 고친 파일 둘, 미추적 하나(티켓), 커밋 없음이다. 두 축 모두 pytest를 돌리지 않았고 Critical·Major는 없었다.

**표준 축.** Minor 2, Nit 2.

- Minor, `RECREATABLE_PATHS` 주석의 "모두 루트 `.gitignore` 가 앵커를 붙여 무시한다"는 거짓이다. `git check-ignore`로 대면 열둘 가운데 넷만 걸린다. 같은 주석의 "루트 `.gitignore` 가 남긴다"와 시험의 같은 주석도 틀렸다.
- Minor, `…옆의_파일을_보고_남긴다`가 `remove`의 종료 코드만 보고 남긴 까닭을 단언하지 않는다.
- Nit, 시험 준비 함수가 위젯의 것과 겹친다.
- Nit, 링크 반박 시험이 뷰어 폴더 안에만 있다.
- 참고(범위 밖), 같은 시험 설정이 `CI`가 있으면 만드는 `playwright-report-installed/`는 목록에 없다.

**명세 축.** Minor 2, Nit 1(위 첫째와 같다).

- Minor, 등록 없는 폴더의 판정(`remove-stray`)도 같은 목록을 쓰는데 티켓과 시험에 없다.
- Minor, 두 폴더 안에 사람이 둔 파일은 git이 폴더 한 줄로만 찍어 판정이 보지 못하고 함께 지운다. `node_modules`와 같은 성질이라 못 보는 것으로 적을 만하다.
- 추적 파일이 안에 있는 것, 대소문자가 다른 것, `public`이 링크인 것은 모두 남는 쪽이었다.

**고친 것.** 새로 쓴 사실 문장은 원문으로 옮긴다.

- 주석: "이 저장소의 루트 `.gitignore` 가 앵커를 붙여 무시하는 것은 `web/packages/ui/` 와 `web/apps/admin/` 아래의 자리이고, 나머지는 agent-os 에서 옮긴 자리다."
- 독스트링의 못 보는 것: "다시 만들 수 있는 폴더(`RECREATABLE_DIRS`, `RECREATABLE_PATHS`) 안에 사람이 둔 파일. git 이 그 폴더를 한 줄로만 찍고 등록 없는 폴더의 판정도 그 안에 들어가지 않아, 폴더와 함께 지운다."
- 시험: `remove`가 남긴 까닭의 단언, 시험 결과 폴더 안의 링크, 뷰어 폴더 안의 사람 파일, 등록 없는 폴더의 시험 하나.
- 티켓: 등록 없는 폴더와 폴더 안의 파일을 다룬 문단.

**남긴 것.** 시험 준비 함수의 겹침(합치면 이 티켓과 무관한 시험을 고친다). `playwright-report-installed/`(남아 있던 워크트리에 없었다).

## PR 직전 리뷰

`coderabbit-review` 서브에이전트가 커밋 전 작업 트리(base `19a16cb4`, 파일 4개)를 봤다. CodeRabbit CLI는 `review_completed`(지적 0, `Seat: not assigned`)였다. pytest와 삭제 명령은 돌리지 않았다.

- 서브에이전트가 코드를 읽어 셀프 리뷰에서 새로 쓴 문장 둘을 대 봤고 결론이 맞다고 했다. 다만 "git 이 그 폴더를 한 줄로만 찍고"는 목록 전체에는 엄밀하지 않다. `.grimp_cache`는 git이 파일마다 찍고 `fold_ignored`가 접는다. 결과가 같아 지적으로 올리지 않았고 문장은 그대로 뒀다.
- 다시 만들 수 없는 파일을 지우는 새 길은 적어 둔 한계 밖에서 찾지 못했다. 받다 끊긴 임시 폴더 `pdfjs.partial/`은 목록에 맞지 않아 남는다.

## 시험

`tests/tools/test_tidy_checkouts.py`를 손으로 돌렸다.

- 고치기 전의 도구(base `fde2deb1`)에 새 시험 6개: 3 실패, 3 통과. 고친 뒤 파일 전체 261 통과, 셀프 리뷰를 반영한 뒤 262 통과.
- 셀프 리뷰에서 더한 등록 없는 폴더의 시험은 base를 `aa28ea14`로 옮긴 뒤 고치기 전의 도구에 돌려 실패를 봤다. `judge`가 두 폴더의 파일을 까닭으로 들어 `남긴다`를 냈다.
- 전체 시험은 커밋의 pre-commit으로 갈음한다. 결과는 PR 본문에 적는다.

## 회고

후보 셋: 승인 1, 기각 2, 넘김 0. 만료할 대기열 항목은 없었다(`tools/queue_open_rows.py`).

- **승인, 시험 DB의 포트 55432가 Windows의 예약 범위에 들어 뜨지 않는다.** 열린 항목의 회차를 센다. 대기열 `test-db-port-excluded-by-windows`(15회차). 이 티켓과 무관해 여기서 고치지 않고 다음에 적는다.
- **기각, 판정 명령을 파이프로 넘겨 종료 코드가 가려졌다.** 훅이 그 자리에서 알렸다.
- **기각, 목록 주석의 "모두 루트 `.gitignore`가 무시한다"가 거짓이었다.** 셀프 리뷰가 잡아 이 PR에서 고쳤다. 처음 난 일이고 손상이 아니다.

## 다음

- 병합한 뒤 주 체크아웃 세션에서 `/tidy-checkouts`를 돌리면 남아 있던 워크트리 12개를 새 목록으로 다시 판정한다. 이 세션은 지우지 않았다.
- `compose.test.yml`의 포트를 환경 변수로 바꿀 수 있게 하는 chore(대기열 `test-db-port-excluded-by-windows`).
