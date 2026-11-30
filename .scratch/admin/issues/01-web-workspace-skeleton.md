# 01: 화면 코드를 짓는 web 워크스페이스와 그 검사

**What to build:** 저장소에 화면 코드를 둘 자리(`web/` 워크스페이스)가 선다. 개발자는 `web/`에서 Next 개발 서버를 띄우고 `http://127.0.0.1:3000`을 열어 관리자 페이지 앱의 빈 첫 화면을 보며, 그 앱이 `/api/` 아래로 온 요청을 `rag-engine serve`(8000)로 넘기는 것(중계)을 확인한다. 화면 코드의 린트, 타입 검사, 단위 시험이 커밋 훅과 CI에서 돌고, 화면 코드의 타입 우회 금지가 헌법 원칙 II에 들어간다. 운영자에게 보이는 동작은 아직 없다. 이 티켓은 헌법을 바꾸므로 이 기능의 첫 티켓이고 다른 티켓을 모두 막는다(`docs/agents/issue-tracker.md`, 명세 "규약 문서와 낡은 문장").

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] `web/` 아래에 pnpm 워크스페이스를 세운다. 앱은 `web/apps/admin`(패키지 이름 `@rag-engine/admin`), 부품 패키지는 `web/packages/ui`(`@rag-engine/ui`)다. 스택은 명세 "웹 워크스페이스"와 ADR 0026의 것(Node 24, TypeScript 5.9, Next 16, React 19, Tailwind CSS 4, SWR, ESLint와 Prettier, Vitest와 Testing Library와 MSW, Storybook, Playwright)이고, 정확한 버전은 agent-os의 잠금 파일에서 옮긴다.
- [ ] 부품 패키지는 agent-os의 것을 통째로 복사하고, 복사한 커밋과 복사한 뒤 고친 곳을 `web/packages/ui/COPIED_FROM.md`에 적는다. 그 패키지의 Storybook 정답 사진 파일을 함께 복사할지 정하고 같은 파일에 적는다. 그 패키지의 견본과 정답 사진은 이 저장소의 사진 비교에 넣지 않는다(명세 "CI와 커밋 훅").
- [ ] Next 설정의 `rewrites` 하나가 `/api/:path*`를 접두사를 떼지 않고 서버 주소로 넘긴다. 서버 주소는 환경 변수로 받고 개발 기본값은 `http://127.0.0.1:8000`이다(명세 "요청이 닿는 길"). 앱을 지은 뒤 다른 주소의 환경 변수를 주고 띄워, 그 주소가 지을 때 굳는지 뜰 때 읽히는지를 확인한다. 뜰 때 읽히면 명세의 "빌드할 때"를 고친다. 같은 때 중계가 `Authorization` 머리를 서버에 그대로 넘기는지도 본다. 본 명령과 결과는 이 티켓의 Comments에 적는다.
- [ ] 앱이 내는 모든 응답에 머리 셋(`Content-Security-Policy: frame-ancestors 'self'`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`)을 Next 설정의 `headers`로 붙인다. `script-src 'self'`를 붙인 채 화면이 뜨는지 보고, 뜨면 모든 응답에 붙이며 뜨지 않으면 붙이지 않고 본 것을 Comments에 적는다(명세 "화면"의 마지막 항목).
- [ ] 화면 코드는 `any`, 타입 단언(`as const`는 된다), `!`, `@ts-ignore`, `@ts-nocheck`를 쓰지 않고 typescript-eslint가 판정한다(ADR 0027). 각 규칙에 걸리는 파일 하나씩으로 린트가 실패하는 것을 한 번 손으로 보고 Comments에 적는다.
- [ ] 원칙 II의 문장을 화면 코드까지 넓히고 헌법을 2.0.0으로 올린다(ADR 0027). `docs/constitution/tech.md`에 web 스택의 행과 버전을 적는다. 고칠 문장과 행의 초안을 사용자에게 보이고 **멈춘다**. 승인을 받은 뒤 고치고 그 답을 Comments에 사용자의 글 그대로 적는다. 버전을 매기기 전에 `uv run python tools/sibling_overlap.py`로 형제 브랜치가 먼저 가져간 버전을 본다.
- [ ] 커밋 훅의 웹 검사(린트, 타입 검사, 단위 시험)는 커밋에 `web/` 아래의 파일이나 `openapi.json`이 들었을 때만 돈다. 검사 러너(`tools/run_checks.py`)에 조건이 붙은 검사를 두는 모양은 지금의 러너를 읽고 정한다(명세 "CI와 커밋 훅"). 파이썬만 고친 커밋에서 웹 검사가 돌지 않는 것과 `web/`을 고친 커밋에서 도는 것을 한 번씩 실제 커밋으로 확인한다.
- [ ] CI에 `web` 잡을 더하고 필수 검사 `verify`가 그 결과를 모은다(ADR 0026 "검사는 화면 사진 비교까지 둔다"). `e2e`와 `visual` 잡은 10이 연다.
- [ ] 릴리스가 나는 계기인 제품 변경의 경로에 `web/`을 빼는 것 없이 더한다(명세 "릴리스와 제품 변경의 범위"). 그 경로를 판정하는 도구의 시험에 `web/` 아래 파일 하나만 바뀐 변경이 제품 변경으로 세어지는 경우를 더한다.
- [ ] 개발할 때 띄우는 법(`web/`에서 3000, `rag-engine serve`로 8000, `http://127.0.0.1:3000`이나 `http://localhost:3000`으로 연다)을 `README.md`에 적는다. `.scratch/plan-head.md`의 폴더 배치에 이미 있는 `web/` 줄에 안의 폴더 둘(`apps/admin`, `packages/ui`)을 적는 초안을 위 헌법 초안과 함께 보이고 승인 뒤에 고친다(`CLAUDE.md` 작업 규약 4).
- [ ] `CLAUDE.md`의 검증 명령 절에 웹 검사를 손으로 치는 명령을 더하고, 훅·CI만 도는 게이트의 줄에 CI의 `web` 잡을 더한다(명세 "규약 문서와 낡은 문장"이 `CLAUDE.md`를 고칠 곳으로 든다). `e2e`와 `visual` 잡은 그 잡을 여는 10이 그 줄에 더한다.
- [ ] 검사 넷이 초록이고 웹 검사(린트, 타입 검사, 단위 시험)도 초록이다. 원칙 II는 파이썬에서 `tools/check_type_escapes.py`가, 화면 코드에서 typescript-eslint가 판정한다(ADR 0027).
