# admin 23: 수락 장면 · 2026-12-03

## 셀프 리뷰 보고(표준 축, base a2599ff, 미커밋 15개 수정과 미추적 8개)

문서화된 표준·주장 위반(확정):

1. `release.yml` 머리 주석(7~8행)이 "node, pnpm, Playwright 단계는 옮기지 않았다"고 적는데 이 변경이 그 단계 넷을 더했다. `operations.md:80`의 "브라우저 시험 대신 단독 compose 시험" 뒤에 "그 시험의 마지막이 브라우저"가 이어지는 것도 어색하다.
2. `ci.yml` standalone 주석에 "제한 시간 60분의 셈"이 남았는데 `timeout-minutes`는 90이다. 셈 10+30+10+40=90으로 여유가 0이다. `pnpm install`과 `playwright install`이 셈에 없다. `release.yml`은 124분 셈에 제한 130으로 맞지만 여유 6분 안에 설치 단계 넷이 든다.
3. `BROWSER_SECONDS`(2400초)의 근거가 둘이다. 파이썬 주석은 "600+300+600초에 Playwright 시작을 얹은 값"(합 1500초)이고 `playwright.installed.config.ts`는 "한 시험 상한 1_200_000ms 둘의 합"이다. 둘 다 상한까지 가면 `run(timeout=2400)`이 먼저 만료돼 Playwright 실패 보고가 `browser.log`에 안 남는다.
4. 릴리스 노트 `admin.md`: "443은 그대로 MCP와 수집 API만 받고"는 거짓(`deploy/standalone/README.md:22`는 관리 API도 받는다고 적는다). "검색 시간 표"는 DB 표 이름이라 운영자에게 낯설다.
5. 잔존: ADR 0020:22와 `.scratch/release-image/spec.md:91`이 "브라우저 시험 단계는 옮기지 않는다"고 적는다(기록이라 세지 않는다. ADR은 `.claude/rules/adr.md`대로 포인터를 다는 자리).
6. `operations.md` 두 곳과 헌법 2.0.7 올림에 ADR·승인 근거가 diff에 없다.

판단(baseline): `INGEST_MS = 600_000`이 `acceptance.installed.ts`와 `upload.installed.ts`에 따로 있다(Duplicated Code). 수락 장면의 `expect(keys).toContain(FILE)`이 기본 top_k 안에 든다는 보장을 재지 않았다.

## 셀프 리뷰 보고(명세 축)

- (a) 명세 ④의 장면 열네 개는 기존 e2e가 모두 덮는다(login, documents, original, sources, search, accounts). 빠진 장면은 없다. 이어 밟는 장면의 걸음 여덟은 티켓 "What to build"의 순서와 같다. 다만 ⑤가 밟는 것은 이 여덟뿐이라 PDF 뷰어·내려받기·머리 셋·계정은 설치본에서 안 밟힌다(티켓 쪽 정의로는 충족). 3번 걸음은 "대기 또는 수집 중 또는 성공"을 받아 ⑤에서 상태 전이를 증명하지 못한다(④ documents.e2e가 강제한다). "공개 넷 밖은 거부"는 API 하나(`/api/v1/admin/documents`)의 401만 본다.
- (b) 범위 넘침: standalone 시험의 `MCP 검색 결과` 단언을 "첫 결과"에서 "결과 중 하나"로 느슨하게 바꿨다(`three_articles.pdf` 때문). 읽기 토큰 `e2e-acceptance-reader`를 회수하지 않는다(시험 스택이라 무해).
- (c) 릴리스 노트 "443은 그대로 MCP와 수집 API만 받고"는 거짓(`site.conf`의 443은 `/api/v1/admin/`과 `/health`도 넘긴다), "검색 시간 표"라는 화면은 없다(대시보드 "최근 검색 지연" 카드). 옛 문장 잔존: `test_standalone_compose.py` 머리의 "마지막 셋은 서버를 죽이거나…"와 Node·pnpm·Chromium이 필요하다는 말의 부재, `README.md:85`에 Node·pnpm·Chromium 부재, `SourceFacts.tsx:3`의 "그 화면은 아직 없어 글자로만 둔다". ci.yml 90분은 셈과 같아 여유 0.
- 13번 결정("하지 않기로 함")은 티켓 문구("더하거나 안 하기로 정한다")와 어긋나지 않는다. `DocumentsPage.tsx:51`의 `filters`는 `useState`다.

## 반영(판정과 고친 것)

- 고친 것: release.yml 머리 주석(준비 단계 넷을 더했다고), ci.yml·release.yml의 제한 시간 셈(준비 6분을 셈에 넣고 브라우저 45분으로: ci 합 101분에 제한 105, release 합 135분에 제한 140, `BUILD_WORST_CASE_MINUTES` 135), `BROWSER_SECONDS`를 2700초로(두 시험 상한 1200초씩 합 2400초에 시작과 정리 300초, Playwright가 먼저 실패를 알리게), 릴리스 노트(443 문장과 "검색 시간 표"를 고침), `INGEST_MS` 중복을 `installed/env.ts`의 `INSTALLED_INGEST_MS`로 모음, `.gitignore`에 설치본 결과 폴더 둘.
- 명세 축 지적도 고쳤다: 시험 파일 머리의 "마지막 셋은…"을 "끝쪽에는…, 맨 마지막 시험은 되살아난 스택에서 브라우저로 관리 포트를 밟는다(Node 24, pnpm, Chromium이 든다)"로, `README.md`의 standalone 줄에 Node·pnpm·Chromium을, `SourceFacts.tsx` 머리 주석을 "문서 화면의 필터가 컴포넌트 상태라 링크를 걸 수 없다(admin 23에서 정했다)"로, `operations.md:80`을 "단독 compose 시험이고, 그 시험이 마지막에 브라우저로 관리 포트를 밟는다"로, `operations.md:47`의 준비 단계 이름 넷(`Node 준비`, `pnpm 켜기`, `화면 의존성`, `브라우저 준비`)은 이미 들어 있다.
- 남긴 것: ⑤ 3번 걸음이 "대기, 수집 중, 성공"을 모두 받아 진짜 임베딩 서버에서는 전이를 증명하지 않는다(④ documents.e2e가 강제한다. 이유: 느린 임베딩 서버에서는 전이가 너무 빨라 강제하면 흔들린다). "공개 넷 밖은 거부"를 ⑤는 API 하나로 본다(④ login.e2e가 전수로 본다). ⑤가 밟는 것은 이어 밟는 여덟 걸음뿐이고 PDF 뷰어·계정 화면은 ④가 본다(티켓 정의대로). 읽기 토큰 `e2e-acceptance-reader`는 시험 스택이라 회수하지 않는다. 수락 장면의 `toContain(FILE)`이 기본 top_k 안에 든다는 보장은 ⑤의 전체 실행으로 대신 본다.
- 밀 주장(PR 직전 리뷰에 넘길 새 문장): "release.yml build 제한 140분은 합 135분을 넘는다", "ci.yml standalone 제한 105분은 합 101분을 넘는다", "BROWSER_SECONDS 2700초는 두 시험 상한의 합 2400초에 300초를 얹은 것이다", 릴리스 노트의 "443 포트는 쿠키 로그인을 받지 않습니다".

맞다고 잰 것: `BUILD_WORST_CASE_MINUTES`=124, 95MiB 합성 PDF를 `PdfParser`로 읽으면 0.0초에 블록 하나, 수락 장면 걸음 여덟, `PUBLIC_API`가 `PUBLIC_ENDPOINTS`와 같음, TypeScript 우회 없음, 테스트 이름·skip 규칙 위반 없음.

## 한 일

- ④: 명세 ④의 장면 열네 개가 기존 e2e로 모두 덮이는 것을 맞대 보았다. 이어 밟는 수락 장면 `acceptance.ts`(`walkAcceptance`, 걸음 여덟)와 `acceptance.e2e.ts`를 더했다. 장면이 `manuals` 폴더를 써서 `sources.e2e.ts`가 깨졌고, 전용 폴더 `acceptance-manuals`를 두어 고쳤다. ④ 전체 15개 통과.
- ⑤: 설치본 브라우저 시험(`web/apps/admin/e2e/installed/`, `playwright.installed.config.ts`)과 95MiB 파일 올리기를 더했다. 단독 compose 시험(`tests/standalone`)의 맨 마지막 시험이 Playwright를 띄운다. 개발 PC 전체 실행 36개 통과(680.69초), 브라우저 둘은 17.9초와 12.9초.
- 브라우저는 `--host-resolver-rules`로 `rag.example.test`를 127.0.0.1로 풀고, 인증서 검증은 끈다. Playwright의 `page.request`는 이 규칙을 따르지 않아(ENOTFOUND) 화면 안 `fetch`로 바꿨다.
- 워크플로: ci `standalone` 105분, release `build` 140분, 준비 단계 넷 더함. 새 단계는 실제 CI에서 돌려 보지 못했다.
- 릴리스 노트 단락, `끝` 줄, 계획 표 다시 만듦, 헌법 2.0.7(사용자 승인).
- 알게 된 것: 티켓 18의 `three_articles.pdf`가 `standalone` 시험의 검색 단언을 깨 두었다. `standalone` 잡이 dev PR에서 돌지 않아 못 봤다.

## 다음

- 이 기능(admin)의 티켓은 모두 닫혔다. 기능을 main으로 올리는 출시 PR이 남았고, 그 PR에서 `standalone` 잡이 처음으로 새 준비 단계(setup-node 7.2.0, node 24, Chromium)를 돈다. 안 돌면 먼저 이 단계를 본다.
- 13번(원천 개수 표시, 원천에서 문서 화면으로 가는 링크)은 하지 않기로 했다. 링크를 걸려면 문서 화면의 필터(`DocumentsPage.tsx`의 `filters`, 지금은 `useState`)를 주소로 받는 일이 앞서야 한다. 그 일을 할 티켓은 아직 없다.
- ⑤의 이어 밟는 장면은 수집 상태가 바뀌는 것을 증명하지 않는다(대기, 수집 중, 성공 어느 것이든 받는다). 필요하면 임베딩 서버를 늦추는 시험 스택이 있어야 한다.
- 형제 워크트리 `glossary-release-number-names`가 `README.md`, `operations.md`, `docs/constitution/README.md`, `.scratch/plan.md`를 함께 고친다. 늦게 병합하는 쪽이 글자 충돌을 푼다.

## PR 직전 리뷰: CodeRabbit CLI(coderabbit-review 서브에이전트)

CLI(`coderabbit review --agent --include-untracked`)는 시작하지 못했다. 자동 모드 분류기가 아직 커밋하지 않은 코드가 외부 서비스로 나간다며 호출을 거절했다(리뷰는 한 번도 시작하지 않았고 좌석·한도 문제가 아니다). 우회하지 않았고 사용자의 허용도 받지 않았다. `operations.md`의 대체(`bug-perf-review`와 내장 `/security-review`)로 간다. 서브에이전트가 대신 로컬에서 확인한 것은 다음과 같다.

- 맞다고 확인: 제한 시간 셈(release 135분/140분, ci 101분/105분, `BROWSER_SECONDS` 2700초), 릴리스 노트의 "443 포트는 쿠키 로그인을 받지 않습니다"(`site.conf:60-64`), setup-node SHA가 v7.2.0 태그의 커밋과 같음, 비밀 값은 `pnpm install`과 Playwright 시험이 끝난 뒤 단계에서만 씀, 95MiB 임시 파일이 `finally`에서 지워짐, compose 스택이 실패해도 정리됨, `acceptance.ts`에 고정 대기 없음.
- Minor 넷(수동 확인):
  1. `test_standalone_compose.py` 브라우저 시험의 `run(..., timeout=BROWSER_SECONDS)`가 시간을 넘기면 pnpm만 죽고 파이프를 쥔 손자 때문에 `communicate()`가 안 끝날 수 있고 `browser.log`도 안 남는다.
  2. 같은 시험의 "출력에 비밀번호는 없다" 주석은 단정이다(Playwright 실패 기록에 `fill`한 값이 실릴 수 있다. 비밀번호는 시험마다 만드는 일회용).
  3. `acceptance.ts`가 검색 시험 화면과 MCP 결과를 순위대로 견주는데, 설치본에는 내용이 같은 문서가 둘이라 동점 순서가 다르면 흔들릴 수 있다.
  4. 장면이 읽기 토큰과 원천을 만들고 지우지 않아 같은 스택으로 다시 돌리면 이름이 겹친다(⑤는 스택이 매번 내려가 무관, ④는 확인 필요).

### 반영(PR 직전 리뷰 CodeRabbit 갈래)

- 2번(비밀번호 주석): 고쳤다. 주석을 "계정 비밀번호는 시험마다 새로 만드는 일회용이라 출력에 실려도 스택과 함께 쓸모가 없어진다"로 바꿨다(새로 쓴 문장. 근거: 픽스처가 `secrets.token_hex`로 만든다).
- 4번(정리 누락): 해당 없음. ④의 `stack.ts`가 준비 때마다 시험 데이터베이스를 `DROP DATABASE ... WITH (FORCE)`로 지우고 다시 만들고, ⑤는 스택을 매번 내린다.
- 1번(`run(timeout)`이 손자 프로세스 때문에 안 끊길 수 있음): 남긴다. Playwright 시험 상한 합 2400초가 2700초보다 먼저 걸려 브라우저가 Playwright 손으로 닫히고, 2700초는 그 위의 안전망이다. 손자가 파이프를 쥐는 갈래는 재지 않았다. 일어나면 잡 제한 시간(105분, 140분)이 끝낸다.
- 3번(동점 순서): 남긴다. 한 질의 계획의 두 호출이라 순서가 같다고 보지만 동점 순서를 재지 않았다. 이 단계까지 간 설치본 전체 실행 둘과 ④ 장면 실행에서 흔들린 적이 없다(횟수가 적어 증거가 약하다). 흔들리면 카드를 키로 짝지어 순위와 점수를 견주는 쪽으로 완화한다.

## PR 직전 리뷰: 보안 축(내장 /security-review)

높은 확신(8 이상)의 취약점은 없다. 후보를 낸 서브에이전트 하나가 diff(저장 파일)와 새 파일을 읽었고, 후보가 없어 거르는 단계는 돌지 않았다.

- `release.yml`의 새 준비 단계 넷(`Node 준비`, `pnpm 켜기`, `화면 의존성`, `브라우저 준비`)은 비밀 값을 받지 않는다. 잡 환경에 비밀 값이 없고 `DOCKERHUB_TOKEN`은 시험이 끝난 뒤 Docker Hub 로그인 단계에서만 쓰며, 체크아웃은 `persist-credentials: false`, 의존성은 `--ignore-scripts`, setup-node는 SHA 고정이다. 릴리스 워크플로는 main 푸시에서만 돌고 환경 `release`가 main으로 좁혀져 있어 PR 작성자가 이 잡에서 코드를 돌릴 수 없다.
- 제품 코드(`src/`, `deploy/`, 프록시, compose, 인증)는 바뀌지 않았다. 시험 쪽 TLS 완화(`ignoreHTTPSErrors`, `--host-resolver-rules`, `ca`)는 시험 범위 안이다.
- 관찰(낮음, 확신 2/10): 아티팩트로 오르는 `browser.log`에 시험마다 만드는 일회용 관리자 비밀번호와 읽기 토큰이 실릴 수 있다. 스택과 함께 사라지는 값이고, 재사용할 비밀(Docker Hub 토큰, GitHub 토큰)은 시험 프로세스 환경에 없다. 판정: 남긴다(고치면 `browser.log`를 실패할 때만 쓰거나 비밀번호를 가리는 선택지가 있으나 쓸모 있는 비밀이 아니다).

## PR 직전 리뷰: 버그·성능 축(bug-perf-review, 기준 a2599ff, 범위 25개)

Critical·Major 없음. Minor 넷(유효 3, 보류 1), 오탐 셋.

- 유효 1: 브라우저 시험이 실패하면 남는 자료가 `browser.log` 하나뿐이고(trace와 보고서는 러너에만 생긴다), 시간 초과(`TimeoutExpired`)면 그것도 안 남는다. 제안은 `TimeoutExpired`를 잡아 부분 출력을 쓰고, 실패 때 `test-results-installed`를 `RAG_STANDALONE_LOGS` 아래로 복사하는 것.
- 보류 2: `acceptance.ts`의 `expect.poll` 안에서 `searchHits`가 던진 예외를 재시도로 보는지 확인하지 못했다. 필요하면 try/catch로 감싼다.
- 유효 3: 설치본 설정에 `expect.timeout`이 없어 기본 5초가 진짜 임베딩 서버를 지나는 단언에도 걸린다. `expect: { timeout: 30_000 }`을 제안.
- 유효 4: `sources.e2e.ts:3` 주석 "고를 폴더 목록은 그 하위 폴더 하나다"가 `manuals`와 `acceptance-manuals` 둘이 생기며 틀려졌다.
- 오탐: 검색 시험 화면 대 MCP 순위의 동점(`vector_index.py`의 결합 점수가 `score DESC, id`로 끊긴다), 공유 상태 충돌(폴더·원천·토큰·문서 제목이 모두 다르다), `--host-resolver-rules`가 코드 경로를 가린다는 의심.
- 따라가 맞다고 본 것: 시간 셈(ci 101/105, release 135/140), 합성 PDF의 xref, `release.yml` 새 단계의 조건과 순서, `mcp.ts` 재작성의 판정, 우리 시험 수 14+1.
- 따라가지 못한 것: "36개 통과"의 수 세기, `expect.poll`의 예외 처리, 첫 CI·릴리스 실행의 새 단계.

### 반영(PR 직전 버그·성능 갈래)

- 유효 1: 고쳤다. 브라우저 시험이 `subprocess.TimeoutExpired`를 잡아 부분 출력을 `browser.log`에 쓰고 `pytest.fail`로 끝내며, 출력과 함께 Playwright의 `test-results-installed`를 `RAG_STANDALONE_LOGS/browser-results`로 복사한다(`_as_text`, `_keep_browser_logs`). 시간 초과 갈래의 동작은 재지 않았다.
- 보류 2: 고쳤다. 확인하지 못한 채 `searchHits`를 try/catch로 감싸 호출 실패 때 지운 문서의 이름과 겹치지 않는 값(`"검색 호출 실패"`)을 돌려주고 다음 시도로 넘어가게 했다.
- 유효 3: 고쳤다. 설치본 설정에 `expect: { timeout: 30_000 }`을 더했다.
- 유효 4: 고쳤다. `sources.e2e.ts` 머리 주석을 "고를 폴더 목록에는 그 하위 폴더가 여럿 있고, 이 장면은 이름으로 하나를 고른다"로 바꿨다.
- 밀 주장(새로 쓴 사실 문장): "시간 초과로 끊긴 자식의 출력은 문자열이거나 바이트이거나 없다"(`_as_text` 독스트링), "설치본 설정의 `expect.timeout` 30초"(근거는 리뷰의 제안이고 재지 않았다).

## PR #153 봇 회차(첫 회차)

머리 `fee6d36`. 검사 열셋이 모두 초록이다(`standalone`은 main으로 가는 PR이 아니라 단계를 건너뛴 초록이다).

- CodeRabbit(첫 회차, Major 하나): `acceptance.ts`의 `expect.poll`이 검색 호출 실패 때 `["검색 호출 실패"]`를 돌려주어 `.not.toContain(FILE)`이 통과한다. 즉 검색이 실패해도 삭제 검증이 성공한다. 맞는 지적이고 직전 반영(위 버그·성능 갈래 보류 2의 고침)이 낸 결함이다. 고쳤다: 호출이 성공해 결과에 문서가 없을 때만 `"지워짐"`을 돌려주고 `.toBe("지워짐")`으로 단언한다. 실패는 재시도되고 15초 안에 지워짐이 되지 않으면 걸음이 실패한다. ④ 수락 장면 통과(20.5초).
- claude-review(첫 회차, Nit 하나): ci `standalone`의 `actions/setup-node@v4`와 release의 v7.2.0이 다르다는 지적. ci는 같은 파일의 다른 잡과 같은 `@v4`+node 24라 이미 도는 조합이다. 고쳤다: PR 본문과 티켓 Comments에서 setup-node v7.2.0의 위험을 release에만 적었다. 워크플로 자체는 두 가지 이유로 맞추지 않는다: ci의 다른 두 잡이 `@v4`이고, release는 비밀 값을 받는 환경이라 SHA 고정이 따로 필요했다.
- 밀 주장(새로 쓴 사실 문장): "이 PR에서 초록인 `standalone`은 단계를 건너뛴 초록이다"(PR 본문), "ci 쪽 setup-node는 다른 잡과 같은 `@v4`에 node 24라 이미 돌던 조합이다"(`ci.yml:102,145,541`을 읽었다).
- 교훈: 확인하지 못한 동작을 막으려고 낸 흡수 분기(`catch`가 값을 돌려줌)는 단언이 그 값을 성공으로 읽는지를 먼저 본다.

## PR #153 둘째 푸시(`654923e`)의 검사

- `web` 잡이 한 번 빨갛게 끝났다(`verify`도 따라서). 1411개 시험은 모두 통과했고 vitest가 "Unhandled Rejection: ReferenceError: document is not defined"(swr 2.5.1의 `isVisible`, `SearchTestPage.test.tsx`에서 시작)를 하나 잡아 종료 코드 1이 됐다. 시험 환경이 내려간 뒤에 swr의 되풀이 읽기가 `document`를 건드린 모양이다. 이 PR은 단위 시험과 그 화면을 건드리지 않았고, 첫 푸시(`fee6d36`)의 같은 잡과 내 PC의 `pnpm -C web verify`(두 번)는 초록이었다. 흔들리는 시험으로 보고 실패한 잡만 다시 돌렸다(`gh run rerun --failed`). 원인은 재지 않았다. 되풀이되면 diagnosing-bugs로 간다.
- CodeRabbit 둘째 회차는 한도에 걸렸다(`Review rate limited`). 리뷰가 없던 푸시라 회차로 세지 않는다.
- 다시 돌린 `web` 잡과 `verify`가 초록이 됐다. 검사 열셋이 모두 초록이고 `origin/dev`는 움직이지 않았다(`HEAD..origin/dev` 0개). 그래서 `OPERATION_COUNT`를 다시 세지 않았다.
- 같은 swr 오류(`document is not defined`)가 `SearchTestPage.test.tsx`에서 또 나면 이 PR과 상관없이 시험을 고쳐야 한다. 첫 사례라 대기열에는 올리지 않았다(`CLAUDE.md` 교정 루프의 다섯 번째 기준).

## PR #153 셋째 푸시(`b72d993`)의 검사

- 문서만 바꾼 커밋인데 `python` 잡이 빨갛게 끝났다. 실패한 시험은 `tests/server/test_admin_document_original.py`의 `test_원본의_내용은_요청_로그에_남지_않는다`다. 이 PR이 건드리지 않은 시험이다. 원인은 시험의 기다림이다: `log_capture.events("http_request", count=1)`은 이벤트가 하나만 모이면 돌려주는데, 앞서 `_pushed`가 보낸 로그인과 수집 요청의 이벤트가 이미 둘 있어서 원본 요청의 로그가 찍히기 전에 돌아와 경로 집합이 `{'/api/v1/auth/login', '/api/v1/ingest/documents'}`뿐이었다(실행 47110801679의 로그). 로그는 응답 뒤에 찍히므로 CI처럼 느린 곳에서만 드러난다. 개수가 아니라 이 요청의 경로가 나타날 때까지 10초 안에서 기다리게 고쳤다. 이 파일 열여덟 개가 테스트 PostgreSQL을 띄운 채 통과했다(65.9초).
- 이 흔들림은 티켓 18이 더한 시험이다. 같은 모양(앞선 요청의 이벤트가 개수를 채워 기다림이 일찍 끝남)이 `tests/` 다른 곳에 더 있는지는 찾지 않았다. 다음에 `log_capture.events(`의 `count=1` 호출을 훑어볼 만하다.
