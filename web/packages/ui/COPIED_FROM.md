# 이 패키지는 agent-os의 부품 패키지를 복사한 것이다

관리자 페이지(`web/apps/admin`)가 쓰는 화면 부품, 디자인 토큰, Storybook 설정을 agent-os의 `web/packages/ui`에서 통째로 가져왔다. 복사한 날은 2026-11-30이다.

## 복사한 곳

| 항목                                | 값                                                                             |
| ----------------------------------- | ------------------------------------------------------------------------------ |
| 원본 저장소                         | agent-os(로컬 경로 `C:\project\agent`)                                         |
| 복사한 커밋                         | `1632fb2b4b693f6c874df29a10926d384b4a1326`(그 저장소의 머리)                   |
| 이 폴더를 마지막으로 바꾼 원본 커밋 | `c4549317bf2ce4381d49f8cdebb49c7b028f48c8`                                     |
| 복사한 방법                         | `git archive`로 위 커밋의 `web/packages/ui`를 꺼내 이 자리에 풀었다            |
| 의존성 버전                         | 원본의 잠금 파일에서 시작해 `pnpm install`로 다시 풀었다(`web/pnpm-lock.yaml`) |

## 복사한 뒤 고친 곳

고친 곳은 아래뿐이다. 원본 커밋을 다시 풀어 `diff -r -U0`으로 대 봤더니(2026-11-30), 달라진 줄은 패키지 이름이 든 줄과 `src/markdown/cases/cite.ts`의 두 줄(아래 3번)뿐이었고 복사본에 없는 것은 `visual/snapshots/`뿐이었다.

1. 패키지 이름을 `@agent-os/ui`에서 `@rag-engine/ui`로 바꿨다. 이름이 든 `*.ts`, `*.tsx`, `*.css`, `package.json`의 글자를 바꿨다.
2. 정답 사진 폴더 `visual/snapshots/`를 복사하지 않았다(아래 "정답 사진").
3. `src/markdown/cases/cite.ts`의 주석이 가리키는 agent-os의 일지 이름(`2026-11-11-1057`)을 코드 스팬으로 감쌌다. 이 저장소에는 그 일지가 없어, 어디에도 없는 일지를 가리킨 인용을 알리는 검사(`tools/sibling_overlap.py`)가 걸리기 때문이다.

4. 아이콘 둘을 더했다(group-kb 02, 2026-12-17). `src/components/atoms/Icon.tsx`의 이름에 `chevron-down`(여러 개 고르기 칸을 여는 화살표)과 `circle-off`(삭제된 지식베이스 표지)를 더하고 `Icon.md`와 `Icon.stories.tsx`의 이름 개수를 스물넷에서 스물여섯으로 고쳤다. 모양과 선은 그려 둔 보드(`.scratch/group-kb/design/cmp-multi`, `tok-list`)를 따른다.

5. 그래프 라이브러리의 class 를 판정에서 빼는 예외를 더했다(eval-screen 21, ADR 0036). `src/storybook/preview.tsx`의
   `judgeClasses`는 `data-chart-library="recharts"` 안에서만 Recharts 가 붙이는 class 를 지나가게 한다. 그 판정은
   `web/apps/admin/.storybook/Preview.stories.tsx`가 본다.

복사하지 않고 이 저장소 쪽에서 맞춘 곳도 있다.

- 아이콘(`src/components/atoms/Icon.tsx`)이 쓰는 경로 참조(`/// <reference path>`)를 린트가 막는다. 파일을 고치지 않고 `web/eslint.config.mjs`에 이 파일 한 곳만 그 규칙을 푸는 예외를 뒀다. 원본도 같은 예외를 두었다.
- 린트 판정에서 뺀 파일은 없다. 이 폴더의 코드도 같은 규칙으로 판정받는다.

## 원본을 가리키는 글이 남아 있다

복사한 파일의 주석과 `*.md` 설명서, 설정 파일에는 agent-os를 가리키는 글이 남아 있다(2026-11-30에 `Agent OS`, `agent-os`, `.scratch/design-system`, `ADR <번호>`로 찾았더니 `COPIED_FROM.md`를 뺀 서른세 파일에 쉰한 군데였다). 가리키는 것은 `Agent OS`라는 이름, `.scratch/design-system/…`의 디자인 시안 경로, agent-os의 ADR 번호다. 이 저장소에는 그 시안 파일이 없다. ADR 번호는 이 저장소에도 있는 번호(`0024`, `0026`)가 있지만 내용이 다른 ADR이고, 없는 번호(`0053`)도 있다. 그 글들은 "이 부품이 어디서 왔는지"를 알려 주는 것으로만 읽고, 이 저장소의 결정으로 읽지 않는다. 뒤 티켓이 부품을 고칠 때 그 파일에서 함께 고친다. 지금 한꺼번에 고치지 않는 까닭은 복사본이 원본과 다른 곳을 한눈에 보게 하려는 것이다.

## 정답 사진

원본 패키지의 Storybook 정답 사진(`visual/snapshots/`)은 복사하지 않았다.

- 그 사진은 agent-os의 화면 견본을 agent-os의 환경에서 찍은 것이다. 이 저장소가 지킬 화면은 관리자 페이지의 화면이고, 견본 사진은 그 판정에 쓰이지 않는다(명세 "CI와 커밋 훅"이 부품 패키지의 견본과 정답 사진을 사진 비교에 넣지 않는다고 정했다).
- 사진 비교는 사진을 찍은 환경이 달라지면 어긋나므로, 가져오면 그 사진을 이 저장소가 다시 찍어 맞춰야 하는 짐만 된다.
- 그래서 `visual/` 아래의 설정 파일(`playwright.config.ts`, `*.visual.ts`)은 복사해 두었지만 이 저장소의 어떤 검사(`pnpm -C web verify`, CI의 `web` 잡)도 그것을 돌리지 않는다. 사진 비교는 admin 10이 관리자 페이지 앱의 견본에 맞춰 `web/apps/admin/visual/`에 열었다. 이 패키지의 `visual/` 설정은 지금도 돌지 않는다.

## 이 폴더에서 아직 돌지 않는 것

- Storybook은 이 티켓에서 띄우거나 지어 보지 않았다. 설정(`.storybook/`)만 복사했다.
- 이 패키지의 단위 시험(`src/**/*.test.tsx`)은 `web/vitest.config.ts`의 `ui-pages` 묶음으로 돈다.
