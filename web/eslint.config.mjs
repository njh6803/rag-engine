// 웹 워크스페이스의 ESLint 설정. 원칙 II 의 TypeScript 판정자다(ADR 0027). 파이썬의 판정자는
// tools/check_type_escapes.py 이고, 화면 코드의 판정자는 이 설정의 typescript-eslint 다.
//
// - 판정 범위에서 빼는 목록을 두지 않는다. 대상은 TypeScript 파일 전부이고 `.d.ts` 와 커밋하는 만든 코드도
//   든다. 빠지는 것은 저장소의 `.gitignore` 가 무시하는 빌드 산출물(`.next/` 등)뿐이다. 목록이 둘이 되면 한쪽이
//   조용히 낡는다.
// - 줄마다 규칙을 끄는 주석은 듣지 않는다(`noInlineConfig`). 끄는 주석은 에러가 아니라 경고로 보고되므로 린트
//   명령이 `--max-warnings 0` 이어야 게이트다(package.json 의 lint). 정당한 예외는 이 파일에 경로와 함께 둔다.
// - `tsconfig` 의 `strict` 를 끄는 것도 우회라 `tools/check-tsconfig.ts` 가 따로 본다(`pnpm verify` 의 한 단계).
// - 값이 있다고 우기는 `!` 는 두 갈래다. `값!` 은 typescript-eslint 의 no-non-null-assertion 이, 확정 할당 단언
//   (`let 값!: T`, 클래스 필드 `값!: T`)은 내장 no-restricted-syntax 가 잡는다. `<const>[...]` 는 `as const` 와 같아 통과한다.
// - 새 플러그인을 들이지 않는다. 내장 규칙과 typescript-eslint 뿐이다. 층 경계를 보는 규칙
//   (eslint-plugin-boundaries, ADR 0026)은 아직 없다. 층(atoms, molecules, organisms, templates, pages)은 admin 10이 처음
//   만들었지만 그 티켓의 수용 기준에 없어 더하지 않았다. 더하는 티켓이 이 문장을 고친다.
//
// 각 규칙이 실제로 잡는지는 eslint.config.test.ts 가 위반을 만들어 넣어 잰다.
//
// 설정 파일이 .mjs 인 이유: ESLint 10 은 .ts 설정에 jiti(새 의존성)나 불안정 플래그를 요구한다.

import { join } from "node:path";
import { defineConfig, includeIgnoreFile } from "eslint/config";
import tseslint from "typescript-eslint";

const TYPESCRIPT = ["**/*.{ts,tsx,mts,cts}"];
// 저장소 뿌리의 .gitignore. git 의 해석 그대로(자기 디렉터리 기준) 읽는다.
const GITIGNORE = join(import.meta.dirname, "..", ".gitignore");
// 그래프 라이브러리를 부르는 하나뿐인 곳(ADR 0036 "그래프 라이브러리").
const CHART = "**/apps/admin/components/molecules/TrendChart.tsx";
// 패키지 이름과 그 아래 경로만. 선택자의 정규식에는 빗금을 그대로 못 적어 \u002F 로 적는다.
const CHART_NAME = "/^recharts($|\\u002F)/";
const CHART_ONLY =
  "Recharts 는 그래프 부품(components/molecules/TrendChart.tsx)만 부른다. 그 부품에 값을 넘긴다(ADR 0036).";

export default defineConfig(
  includeIgnoreFile(GITIGNORE, { gitignoreResolution: true, name: ".gitignore 가 무시하는 것" }),
  {
    linterOptions: { noInlineConfig: true },
  },
  {
    files: TYPESCRIPT,
    extends: [tseslint.configs.strictTypeChecked],
    languageOptions: {
      parserOptions: { projectService: true, tsconfigRootDir: import.meta.dirname },
    },
    rules: {
      // 원칙 II: 타입 단언(as, 꺾쇠)을 쓰지 않는다. `as const` 는 단언이 아니라 이 설정이 면제한다.
      "@typescript-eslint/consistent-type-assertions": ["error", { assertionStyle: "never" }],
      // 원칙 II: 억제 주석을 쓰지 않는다. strict 설정은 설명 붙은 @ts-expect-error 를 어디서나 허용한다.
      "@typescript-eslint/ban-ts-comment": [
        "error",
        { "ts-expect-error": true, "ts-ignore": true, "ts-nocheck": true },
      ],
      // 원칙 II: 값이 있다고 우기는 `!` 의 다른 꼴. `let 값!: T` 와 클래스 필드 `값!: T`(확정 할당 단언)는
      // `값!`(no-non-null-assertion)과 다른 문법이라 그 규칙이 보지 못한다.
      "no-restricted-syntax": [
        "error",
        {
          selector: "VariableDeclarator[definite=true]",
          message: "확정 할당 단언(let 값!: T)은 값이 있다고 우기는 것이다. 선언에서 초기화한다.",
        },
        {
          selector: "PropertyDefinition[definite=true]",
          message:
            "확정 할당 단언(값!: T)은 값이 있다고 우기는 것이다. 생성자나 선언에서 초기화한다.",
        },
        {
          selector: `ImportExpression[source.value=${CHART_NAME}]`,
          message: CHART_ONLY,
        },
        {
          selector: `ImportExpression > TemplateLiteral > TemplateElement[value.raw=${CHART_NAME}]`,
          message: CHART_ONLY,
        },
        // 타입 자리의 `import("…")`. no-restricted-imports 는 이것을 보지 않는다.
        { selector: `TSImportType Literal[value=${CHART_NAME}]`, message: CHART_ONLY },
      ],
      "no-restricted-imports": [
        "error",
        {
          paths: [{ name: "recharts", message: CHART_ONLY }],
          patterns: [{ group: ["recharts/*"], message: CHART_ONLY }],
        },
      ],
    },
  },
  {
    // 부품 패키지의 아이콘. lucide-react 서브패스의 모듈 선언(lucide-icons.d.ts)은 앰비언트라 import 로 끌어올 수
    // 없고, 패키지를 소스로 import 하는 앱의 tsc 에는 그 선언이 실리지 않는다(agent-os 가 손으로 봤다: TS2307).
    // 그것을 쓰는 이 파일의 경로 참조만이 앱의 프로그램에 선언을 싣는다. 이 파일에서만 경로 참조를 푼다.
    // 복사한 파일이라 고치지 않는다(web/packages/ui/COPIED_FROM.md).
    files: ["**/packages/ui/src/components/atoms/Icon.tsx"],
    rules: {
      "@typescript-eslint/triple-slash-reference": [
        "error",
        { path: "always", types: "prefer-import", lib: "always" },
      ],
    },
  },
  {
    files: [CHART],
    rules: { "no-restricted-imports": "off" },
  },
  {
    // @ts-expect-error 는 억제가 아니라 "이 코드는 컴파일되면 안 된다"는 단언이다. 타입 시험에서만 쓴다.
    files: ["**/*.test-d.ts"],
    rules: {
      "@typescript-eslint/ban-ts-comment": [
        "error",
        {
          "ts-expect-error": "allow-with-description",
          "ts-ignore": true,
          "ts-nocheck": true,
          minimumDescriptionLength: 10,
        },
      ],
    },
  },
);
