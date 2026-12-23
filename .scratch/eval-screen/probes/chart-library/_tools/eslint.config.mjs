// 프로브 부품을 저장소의 화면 코드 판정자와 같은 규칙으로 본다. 저장소 web/eslint.config.mjs 의 TypeScript 블록을 그대로
// 옮겼다(typescript-eslint 의 strictTypeChecked, 타입 단언 금지, 억제 주석 금지, 확정 할당 단언 금지, 줄마다 끄는 주석 무시).
// 저장소 설정에서 뺀 것은 .gitignore 를 읽는 줄과 저장소의 특정 파일에만 거는 예외 둘이다.
import { join } from "node:path";
import { defineConfig } from "eslint/config";
import tseslint from "typescript-eslint";

export default defineConfig(
  { ignores: ["**/node_modules/**", "**/dist/**", "**/negative/**", "_tools/**", "_research/**"] },
  {
    linterOptions: { noInlineConfig: true },
  },
  {
    files: ["**/*.{ts,tsx,mts,cts}"],
    extends: [tseslint.configs.strictTypeChecked],
    languageOptions: {
      parserOptions: { projectService: true, tsconfigRootDir: join(import.meta.dirname, "..") },
    },
    rules: {
      "@typescript-eslint/consistent-type-assertions": ["error", { assertionStyle: "never" }],
      "@typescript-eslint/ban-ts-comment": [
        "error",
        { "ts-expect-error": true, "ts-ignore": true, "ts-nocheck": true },
      ],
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
      ],
    },
  },
);
