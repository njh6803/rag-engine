# tidy-recreatable-pdfjs-and-installed-results: PDF 뷰어와 설치본 시험 결과 폴더가 있어도 병합된 워크트리를 지운다

**What to build:** 체크아웃 정리 도구(`tools/tidy_checkouts.py`)는 git이 무시하는 폴더 가운데 다시 만들 수 있다고 적힌 것만 있는 워크트리를 지운다. 그 목록에 폴더 둘이 빠져 있어, PR이 병합된 워크트리가 `다시 만들 수 없는 무시된 항목`이라는 이유로 계속 남는다. 2026-12-28의 정리에서 12개가 이 이유로 남았다(`judge`의 출력을 손으로 봤다). 두 폴더를 목록에 더한다.

- `web/apps/admin/public/pdfjs/`: 원본 탭의 PDF 뷰어(pdf.js)다. `web/tools/fetch-pdfjs.ts`가 고정한 버전을 내려받아 풀고, 다시 받을 때 폴더째 지우고 새로 쓴다. 이 자리 하나만 더한다(`RECREATABLE_PATHS`).
- `test-results-installed/`: 설치본 브라우저 시험(`web/apps/admin/playwright.installed.config.ts`의 `outputDir`)의 결과 폴더다. 루트 `.gitignore`가 `test-results/`처럼 이름으로 무시하므로 이름으로 더한다(`RECREATABLE_DIRS`).

같은 목록을 등록이 사라진 폴더의 판정(`remove-stray`)도 쓰므로 거기서도 두 폴더가 지나간다. 두 폴더 안에 사람이 둔 파일은 `node_modules`처럼 보지 못하고 함께 지운다.

이 티켓은 남은 워크트리를 지우지 않는다. 병합 뒤의 `/tidy-checkouts`가 다시 판정한다.

**대기열:** 없음

**Status:** done

- [x] 두 폴더만 남은 병합된 워크트리를 `judge`가 `지운다`로 내고 `remove`가 지운다
- [x] 다른 자리의 `pdfjs`, 이름이 비슷한 폴더, 같은 이름의 파일은 다시 만들 수 있는 것으로 보지 않는다
- [x] 두 폴더 옆에 커밋하지 않은 파일이나 `.env`가 있으면 남기고, 폴더 안의 링크가 가리키는 바깥 파일은 지우지 않는다(임시 저장소의 반박 시험)
- [x] 위 시험이 `tests/tools/test_tidy_checkouts.py`에 있고, 도구를 고치기 전에는 지우는 쪽의 시험이 빨갛다

## Comments

### 빨강과 초록 (2026-12-28)

모두 손으로 돌려 봤다. 명령은 `uv run pytest tests/tools/test_tidy_checkouts.py`다.

- 고치기 전의 도구(base `fde2deb1`)에 새 시험 6개를 돌리면 3개가 실패했다. 지우는 쪽 둘(`…무시된_것만_지나간다`, `…결과만_남은_워크트리를_지운다`)과, 남긴 이유에 두 폴더가 함께 찍힌 `뷰어_옆의_무시된_env`다.
- 고친 뒤 파일 전체 261개가 통과했고, 셀프 리뷰를 반영해 시험 하나를 더한 뒤 262개가 통과했다. 그 하나(등록 없는 폴더)를 고치기 전의 도구(base `aa28ea14`)에 돌리면 두 폴더의 파일을 까닭으로 든 `남긴다`가 나와 실패했다.

### 셀프 리뷰 (2026-12-28)

두 축 모두 Critical·Major가 없었다.

- 고친 것: `RECREATABLE_PATHS` 주석의 거짓("모두 루트 `.gitignore`가 무시한다". `git check-ignore`로 보니 열둘 가운데 넷이다)과 같은 말을 한 시험 주석, `remove`가 남긴 이유의 단언, 시험 결과 폴더 안의 링크, 등록 없는 폴더의 시험, 폴더 안의 사람 파일을 보지 못한다는 한계(독스트링과 이 티켓).
- 남긴 것: 시험 준비 함수가 위젯의 것과 겹친다(Nit). 합치면 이 티켓과 무관한 시험을 고친다.
- 넣지 않은 것: `playwright-report-installed/`. 같은 시험 설정이 `CI` 환경 변수가 있을 때만 만들고, 남아 있던 워크트리에는 없었다.
