# admin 01: 화면 코드를 짓는 web 워크스페이스와 그 검사를 세운다 · 2026-11-30

`admin-tickets`를 병합한 뒤 `next-session`이 낸 지시문으로 연 세션의 기록이다(Sonnet 5.5 / high). 시작 프롬프트는 `/implement .scratch/admin/issues/01-web-workspace-skeleton.md`이고, 브랜치는 `feature/01-web-workspace-skeleton`, 작업은 워크트리 `01-web-workspace-skeleton`에서 했다.

## 준비

- 주 체크아웃(dev)에서 시작해 지시문대로 `tidy-checkouts`를 먼저 돌린 뒤 `EnterWorktree`로 들어가 브랜치를 `feature/01-web-workspace-skeleton`으로 옮겼다.
- 원격 브랜치 `docs/admin-tickets`는 남아 있다(자동 판정이 원격 브랜치 지우기를 거절했다). 주 체크아웃은 갱신하지 않았다(루트는 dev).
- 근거 문서: 티켓 01, 명세 "웹 워크스페이스"와 "CI와 커밋 훅", ADR 0026·0027, agent-os의 `web/` 잠금 파일과 부품 패키지.

## 한 것

- `web/` pnpm 워크스페이스(앱 `@rag-engine/admin`, 부품 `@rag-engine/ui`)를 세웠다. 부품 패키지는 agent-os 커밋 `1632fb2b…`에서 복사했고 원본을 풀어 `diff -r`로 대 본 결과 달라진 줄은 패키지 이름이 든 줄과 `cite.ts`의 두 줄(일지 이름을 코드 스팬으로 감쌌다)뿐이었다. 고친 곳과 정답 사진을 복사하지 않은 까닭은 `web/packages/ui/COPIED_FROM.md`에 있다.
- 중계 `rewrites`, 응답 머리 셋, 타입 우회 금지 린트(`web/eslint.config.mjs`와 변이 시험 `eslint.config.test.ts`), tsconfig 검사를 세웠다.
- 검사 러너에 조건부 검사 `WEB_CHECK`를 더하고(`needs_web`), 릴리스의 제품 변경 경로에 `web`을 더했다. CI에 `web` 잡을 더하고 `verify`의 `needs`에 넣었다.
- 원칙 II를 TypeScript까지 넓혀 헌법을 2.0.0으로 올리고 `tech.md` 행 셋, `plan-head.md`, README, `CLAUDE.md`를 고쳤다.

## 잰 것

프로브 `.scratch/admin/probes/web_skeleton/relay.mjs`가 `next build`와 `next start`로 지은 앱을 서버 대역 둘과 Playwright의 Chromium으로 쟀다(출력 `run_out.txt`).

- 서버 주소는 지을 때 굳는다. 지을 때 대역 A, 띄울 때 대역 B의 주소를 주었더니 요청이 A에만 닿았다. 명세의 "빌드할 때"는 맞았다.
- 중계는 `Authorization` 머리를 그대로 넘긴다.
- 머리 셋은 앱이 직접 내는 응답(화면, 404, 정적 파일)에는 붙고 `/api/`로 중계한 응답에는 붙지 않는다(서버가 낸 머리가 그대로 나간다). 명세의 "모든 응답"을 "직접 내는 모든 응답"으로 고쳤다.
- 화면에 `script-src 'self'`를 더하면 Next가 화면에 심는 인라인 스크립트 둘이 정책 위반으로 막혀 하이드레이션이 끝나지 않는다(React 오류 #412). 그래서 붙이지 않는다.
- 프로브를 처음 돌릴 때 "인라인 스크립트가 돌았다"를 재는 지표(`self.__next_f`)를 넣었는데, 막힌 회차에서도 참이라 두 회차를 가르지 못했다. 그 지표를 빼고 정책 위반 건수로 바꿔 다시 돌렸고, 커밋한 출력은 다시 돈 것이다.

손으로 본 것(커밋한 프로브가 아니다): 개발 서버(`pnpm -C web --filter @rag-engine/admin dev`)를 `RAG_SERVER_URL`을 주고 띄우면 `http://127.0.0.1:3000`과 `http://localhost:3000`이 모두 200이고, `/api/v1/ping`이 접두사를 떼지 않고 서버 대역에 닿으며 `Authorization`도 닿는다. 규칙마다 위반 파일 하나씩으로 린트가 빨개지는 것도 손으로 봤다(티켓 Comments).

## 셀프 리뷰: 명세 축(`/code-review origin/dev`)

받는 본 세션에게: 일지를 쓰는 세션이면 이 보고를 받은 이 턴에 일지로 옮긴다. 고친 것과 남긴 것은 지적마다 판정한 턴에 옮긴다(code-review 6단계 끝).

고친 것(근거를 직접 열어 맞다고 본 것):

- 명세 140행이 중계가 `Authorization`을 넘기는지 재지 않았고 web 뼈대 티켓이 본다고 적은 채 남아 있었다. 프로브 R이 쟀으므로 쟀다고 고쳤다.
- `ui-design` 스킬 4단계의 "`.claude/rules/web-design.md`는 web 뼈대 티켓이 `web/`을 세울 때 생긴다"가 사실이 아니었다(그 파일은 티켓 01의 체크박스에 없고 만들지 않았다). "이 저장소에는 아직 없다"로 고쳤다. 닫힌 티켓 `ui-design-skill-port.md`의 같은 문장은 그때의 기록이라 두었다.
- `tools/release.py` 독스트링의 "넷은 …"을 다섯으로 고치고 `web/`은 시험과 견본과 정답 사진까지 통째로 센다고 적었다. 시험 이름 `test_제품_경로_넷이_…` 둘을 다섯으로 고치고 `test_check_notes.py`의 인자에 `web/x`를 더했다(웹만 고친 `feat!:` PR이 제품 변경으로 세어지는 것을 고정한다).
- `.claude/agents/coderabbit-review.md`가 원칙 II를 파이썬 넷으로만 적었다. 화면 코드의 판정자(typescript-eslint)를 같은 줄에 더했다.
- `COPIED_FROM.md`와 이 일지의 문장이 틀렸다. 달라진 줄은 패키지 이름이 든 줄만이 아니라 `cite.ts`의 두 줄도 있었다. agent-os를 가리키는 글이 열세 곳이라던 문장은 세어 보니 서른세 파일에 쉰한 군데였다(`Agent OS`, `agent-os`, `.scratch/design-system`, `ADR <번호>`로 찾았다). 닫힌 수를 빼고 센 방법과 값을 적었다. "이 저장소에는 그 ADR도 없다"도 틀렸다. `0024`, `0026`은 이 저장소에도 있는 번호이고 내용이 다른 ADR이며 `0053`은 없다. 그렇게 고쳤다.
- 확정 할당 단언(`let 값!: T`, 클래스 필드 `값!: T`)이 린트를 지나갔다. 손으로 쳐서 확인했고(종료 코드 0), `no-restricted-syntax`로 잡게 했다. 시험 둘을 먼저 빨갛게 보고 규칙을 더했으며, `<const>[...]`가 통과하는 것도 시험으로 고정했다. 머리 주석에 적었다.
- 깨끗한 체크아웃에서 `next-env.d.ts`가 없을 때 타입 검사가 통과하는지(미확인이던 것): 파일을 잠깐 치우고 `pnpm -C web run typecheck`를 쳐서 통과를 확인했고 파일을 되돌렸다.

남긴 것과 이유:

- `docs/constitution/operations.md` 13행의 검사 러너 목록에 웹 검사(조건부)가 없다. 헌법 문서라 승인 뒤에만 고치는데(`CLAUDE.md` 지도표) 사용자가 승인한 초안에 이 줄이 없었다. 고쳤다가 되돌렸다. 그 줄은 목록과 등록의 원천을 `.pre-commit-config.yaml`과 `ci.yml`로 돌려 두므로 낡아도 거짓은 아니다. 사용자에게 따로 묻는다.
- `admin/design/README.md` 10행의 "구현이 따를지는 명세나 web 뼈대 티켓이 정한다"는 정하는 주체를 말하는 문장이라 두었다.
- 명세 513행 등 "web 뼈대 티켓이 한다"로 책임을 적은 문장은 계획을 적은 문장이라 두었다.

## 셀프 리뷰: 표준 축

받는 본 세션에게는 위 명세 축 절의 줄이 이 보고에도 같다. 하드 위반 다섯, 작은 어긋남 넷, 판단 항목 셋이 나왔다.

고친 것:

- A1. `ci.yml`의 `web` 잡 주석에 든 글자 `verify:`가 파일의 첫 `verify:`가 되어, `test_PR_제목_워크플로는_…`가 `split("verify:", 1)`로 자른 자리가 앞으로 당겨져 빨갰다. 이 세션의 시험 실행에서도 같은 빨강을 봤다. 주석을 "pnpm verify 는"으로 고쳤다.
- A2. `test_run_checks_database.py`의 `test_CLI_는_pytest_를_건너뛰면_…`가 `CHECKS`만 건너뛰어, `PATH`가 빈 곳에서 git을 못 찾아 `staged`가 `None`이 되고 웹 검사가 `pnpm`을 못 찾아 빨갰다. 건너뛰는 목록을 `(*CHECKS, WEB_CHECK)`로 고쳤다. 같은 모양의 `test_run_checks.py` 시험은 앞서 고쳤다.
- A3~A5는 명세 축과 같은 지적이라 위에서 고쳤다(수는 센 방법과 함께 적었다. 이 보고는 37개 파일 61줄로 세었고 찾는 낱말이 달라 수가 다르다).
- B. `tools/run_checks.py` 주석이 `openapi.json`과 그 시험을 현재형으로 적었다. 둘 다 admin 02가 만든다고 고쳤다. `next.config.ts`의 "개발 서버는 띄울 때 준 값을 쓴다"에 손으로 본 것이라고 달았다.
- C. `test_main_…전체_검사를_돌리고…`의 `ran == checks_for(staged)`는 구현을 복제하는 단언이라, 사례마다 기대값을 인자로 받게 했다(`None`은 `(*CHECKS, WEB_CHECK)`, 코드는 `CHECKS`). 문서만 고친 커밋의 시험은 원래 `checks_for`로 좁힌 목록을 견주던 것이라 그대로 뒀다.

남긴 것과 이유:

- `.claude/skills/next-session/merge.md` 91행의 출시 PR 검사 목록에 `web`이 없다. 이미 `eval-fast`, `standalone`도 빠져 있던 목록이라 이번 변경이 새로 만든 어긋남이 아니다. 목록을 완전하게 고치는 일은 이 티켓 밖이다.
- `web/eslint.config.test.ts`가 같은 예시 코드를 되풀이하는 것(Duplicated Code)은 경미한 판단 항목이라 두었다. 사례마다 파일 이름이 달라야 해서 합치면 읽기가 나빠진다.
- 일지의 사용자 답 인용 "승인합니다"는 대화에서 글자 그대로 옮긴 것이다.

## PR 직전 리뷰: CodeRabbit CLI

CLI 0.7.5가 끝까지 돌았다(`review_completed`, `Seat: not assigned`, 변경 파일 136개라 150개 한도에 걸리지 않았고 닿지 않은 몫이 없다). 지적 11건 가운데 유효 2, 보류 2, 오탐 7이었다.

받는 본 세션에게는 위 두 절의 줄이 이 보고에도 같다.

고친 것:

- `next.config.ts`의 `RAG_SERVER_URL` 오류 메시지가 받은 값을 그대로 실었다. 주소에 `http://사용자:비밀번호@호스트` 꼴로 계정 정보가 들면 빌드와 시작 로그에 남아 원칙 V에 걸린다. 시험(`http://user:hunter2@server:8000/api`, `user:hunter2@server:8000`, `ftp://user:hunter2@server`가 던지는 메시지에 `hunter2`가 없다)을 먼저 써서 빨강을 보고 값을 메시지에서 뺐다. 에이전트는 Critical 대신 Major로 낮췄고, 서버 주소에 계정 정보를 넣는 일이 드물어서라고 했다. 값을 빼는 비용이 작아 그대로 고쳤다.
- `README.md`의 개발 절이 끝나지 않는 `serve` 뒤에 `pnpm install`을 이었다. 설치를 앞으로 옮기고 `serve`와 `dev`는 터미널을 나눠 치라고 적었다.

남긴 것과 이유:

- 부품(`Button.tsx`, `Markdown.tsx`, `Switch.tsx`)에 `"use client"`가 없다. 서버 쪽 화면에서 쓰면 Next 빌드가 실패할 수 있다. 지금 앱은 부품을 import하지 않아 이 티켓에서는 안 나고, 복사한 패키지라 고치지 않는다(`COPIED_FROM.md`). 부품을 처음 서버 쪽 화면에서 쓰는 티켓이 `next build`로 확인하고 경계를 정한다. 받는 쪽은 앱에서 부품을 처음 쓰는 티켓 10(화면의 틀과 로그인 화면)이고, 그 수락 기준에 확인 항목 하나를 더했다. 10의 `Blocked by`는 05이고, 05는 04에, 04는 02와 03에, 03은 01에 막혀 있어 10은 01 뒤에 선다(티켓 파일의 `Blocked by` 줄로 읽었다).
- `merge.md` 91행의 검사 목록은 앞의 명세 축 절과 같다.
- 오탐 7건(복사본의 정규식과 출처 규칙 둘, MSW의 미처리 요청 감지, `sharp` 설치, 잠금 파일 추적과 CI 설치 옵션, 프로브의 대기 반복)은 에이전트가 근거를 열어 가렸다. MSW 건은 코드를 읽은 것이고 실행으로 재지 않았다.

## 다시 돌린 것

- `pnpm -C web verify`: 568건 통과(린트, 서식, 타입 검사, 단위 시험, tsconfig 검사). 확정 할당 단언 규칙을 더한 뒤에도 복사한 부품 코드에는 걸리는 곳이 없었다.
- 티켓 15의 실제 커밋 둘: 파이썬 파일만 든 커밋(`0f414c7`)에는 웹 검사가 없었고 `web/` 파일이 든 커밋(`1a643df`)에는 `web ... Passed (64.3s)`가 있었다. 두 커밋 모두 pre-commit의 전체 검사(ruff, 점검 러너, pytest)를 통과했다. 티켓 Comments에 자세히 적었다.

## 승인

헌법 원칙 II의 새 문장, 버전 2.0.0, `tech.md` 행 셋, `plan-head.md`의 `web/` 줄, README, `CLAUDE.md`의 초안을 보이고 멈췄다. 사용자의 답은 "승인합니다"다.

## PR 130의 검사와 봇

PR 130(기준 브랜치 dev)을 연 뒤 검사는 통과 9, 건너뜀 1, 실패 0이었다. claude-review는 두 축(유지보수성, 경계) 모두 지적 없음으로 답했다. CodeRabbit 앱은 변경 파일 135개가 한도 100을 넘어 리뷰를 건너뛰었고(저장소 별이 열 개가 안 되어 자동 리뷰도 받지 않는다), 반영할 코멘트가 없었다. 이 변경의 CodeRabbit 판정은 PR 직전에 돌린 CLI 리뷰다. 사용자가 Auto-fix를 켜게 해서 앱이 CI 실패, 충돌, 리뷰 코멘트를 이 세션에 알리게 했다. `merge.md`가 시키는 `tools/wait_ci.py` 대기는 앱의 규칙(CI를 직접 기다리거나 폴링하지 않는다)과 부딪혀 쓰지 않고, 앱의 PR 도구로 상태를 읽었다.

## 회고

후보 다섯: 승인 1, 넘김 1, 기각 3. 대기열 만료 하나.

- **승인(더하는 것): `merge.md` 대기 단계에 변경 파일 100개 초과 PR의 요청 생략을 더한다.** 사건은 PR 130이다. `merge.md`가 시키는 `@coderabbitai review`를 남기자 CodeRabbit이 파일 135개가 한도 100을 넘는다며 건너뛴다고 답했다. 층은 지침이고 도구 쪽 고침은 `wait-ci-coderabbit-file-limit`이 이미 맡는데, 그 항목이 스킬에 문장을 더하는 일을 싣지 않는다고 적어 둔 자리가 비어 있었다. 새 항목 `coderabbit-file-limit-request-wasted`(1회차는 PR 127)로 대기열에 두었고, 더하는 것이라 다섯 번째에 반영한다. 두 항목이 서로 가리키게 `wait-ci-coderabbit-file-limit` 본문에 한 문장을 더했다. 되돌림은 PR 하나다.
- **넘김: `operations.md` 13행의 검사 러너 목록에 웹 검사가 없다.** 헌법 문서에 닿아 넘겼다. 같은 줄이 목록의 원천을 `.pre-commit-config.yaml`과 `ci.yml`로 돌려 두어 거짓은 아니다.
  > 그대로 둔다 (추천)
- **기각: `.claude/rules/tools.md`가 `hook_session_web_deps`처럼 `tools/`에 없는 훅을 적는다.** `tools-md-agent-os-refs`의 2회차가 같은 훅을 이름으로 이미 들고 있고, 이 세션에서 새로 든 비용은 없다. 회차를 더하지 않았다.
- **기각: 이미 있는 검사가 그 자리에서 막은 것.** `ci.yml` 주석에 든 `verify:`가 PR 제목 워크플로 시험의 쪼개기를 깬 일, 첫 커밋을 막은 `check-ticket`, `plan.md` 생성 파일 어긋남 시험, 81자이던 커밋 제목을 막은 훅, `release.py` 독스트링의 ruff E501과 pyright의 정의되지 않은 이름이다. 모두 커밋 전에 도구가 알렸고 그 세션에서 고쳤다.
- **기각: 셀프 리뷰가 잡아 이 PR에서 고친 것.** 확정 할당 단언(`let x!: T`)이 원칙 II의 판정을 지나가는 틈을 명세 축이 찾았고, 시험을 먼저 쓰고 `no-restricted-syntax` 규칙을 더해 닫았다. 리뷰가 제 몫을 한 것이라 회차로 세지 않는다.
- **만료: `index-hangs-without-embedding-tei`.** 승인 줄의 가장 늦은 날짜가 2026-11-16이라 14일을 넘겼다. `tools/queue_open_rows.py`를 워크트리 기준과 `--ref origin/dev` 기준으로 둘 다 돌려 두 출력에 모두 든 것을 확인하고 상태 줄을 `만료 2026-12-01`로 고쳤다.

## 다음

- **다음 단계: admin 02와 03을 나란히 구현.** 01이 병합되면 `Blocked by` 줄이 01뿐인 `ready-for-agent` 티켓이 02(OpenAPI 계약과 API 클라이언트)와 03(운영자 계정 스키마와 명령) 둘이다. `next-session` 결정표의 "구현(나란히)" 줄이라 티켓마다 `/implement .scratch/admin/issues/<NN>-<slug>.md`를 새 세션과 각자 워크트리에서 Sonnet 5.5 / high로 연다. 둘이 같은 파일을 고치는지는 지시문을 낼 때 두 티켓의 수락 기준으로 가른다. 그 뒤의 차례는 각 티켓의 `Blocked by`가 정하고 전체 계획은 `.scratch/plan.md`에 있다.
- **이 PR이 남긴 것.** 티켓 10의 수락 기준에 부품 패키지의 `"use client"` 확인 항목을 더했다. 서버 쪽 화면에서 부품을 처음 쓰는 티켓이 `pnpm -C web --filter @rag-engine/admin build`로 확인하고 경계를 정한다. `merge.md` 91행의 출시 PR 검사 목록에 `web`이 없는 것은 그 목록이 `eval-fast`, `standalone`도 빠져 있어 이 티켓 밖으로 두었다(병합은 `verify`가 막는다). `operations.md` 13행은 사용자가 그대로 두기로 했다.
- **주 체크아웃 미갱신: 루트는 dev.** 이 워크트리에서 병합하므로 주 체크아웃은 당기지 않는다. 다음 세션이 워크트리에 들어가기 전에 `tidy-checkouts`를 돈다. 원격 브랜치 `docs/admin-tickets`가 남아 있는지는 병합 뒤 `git ls-remote`로 본다.
- **대기열.** 회차 5 이상인 열린 항목이 열하나다(`queue_open_rows.py`, 2026-12-01). admin의 마지막 티켓 뒤에 하네스 chore로 묶인다. 고침 항목 `tools-md-agent-os-refs`(`.claude/rules/tools.md`)와 `worktree-branch-tracks-base`는 사건 하나로 반영하는 고침이라 chore를 기다리지 않고 따로 해도 된다.
