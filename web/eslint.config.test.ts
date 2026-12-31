// 판정자(eslint.config.mjs)의 변이 시험. 원칙 II 의 TypeScript 판정자다(ADR 0027).
//
// 위반을 담은 코드는 저장소 밖 임시 트리에 쓰고 끝나면 지운다. 커밋한 파일에 위반을 두면 그 파일을 판정에서
// 빼는 목록이 생기고, 린트 명령이 빨개진다. 임시 트리는 기준 tsconfig 를 extends 하는 자기 tsconfig 를 둔다.
// 타입 기반 규칙은 파일에서 가장 가까운 tsconfig 의 프로그램에 든 파일만 읽기 때문이다. 어느 tsconfig 에도
// 들지 않은 파일은 규칙이 아니라 파싱 오류로 빨개지므로, 사례마다 "빨갛다"가 아니라 기대한 규칙이 보고됐는지를
// 본다.

import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, relative, sep } from "node:path";
import { ESLint } from "eslint";
import { afterAll, beforeAll, describe, expect, test } from "vitest";

const WEB = import.meta.dirname;
const CONFIG = join(WEB, "eslint.config.mjs");

let tree = "";
let eslint: ESLint;

function tsconfig(): string {
  const base = relative(tree, join(WEB, "tsconfig.base.json")).split(sep).join("/");
  return JSON.stringify({
    extends: base,
    compilerOptions: {
      module: "preserve",
      moduleResolution: "bundler",
      jsx: "preserve",
      lib: ["es2024", "dom"],
      types: [],
    },
    include: ["**/*"],
  });
}

/** 파일 하나를 임시 트리에 쓰고 판정자를 돌려, 보고된 규칙 이름(`ruleId`)과 메시지를 돌려준다. */
async function lint(
  path: string,
  code: string,
): Promise<readonly ESLint.LintResult["messages"][number][]> {
  const file = join(tree, path);
  mkdirSync(dirname(file), { recursive: true });
  writeFileSync(file, code);
  const [result] = await eslint.lintFiles([file]);
  if (result === undefined) {
    throw new Error(`판정자가 ${path} 를 읽지 않았다`);
  }
  return result.messages;
}

async function rules(path: string, code: string): Promise<(string | null)[]> {
  return (await lint(path, code)).map((message) => message.ruleId);
}

beforeAll(() => {
  tree = mkdtempSync(join(tmpdir(), "rag-judge-"));
  writeFileSync(join(tree, "tsconfig.json"), tsconfig());
  eslint = new ESLint({ cwd: tree, overrideConfigFile: CONFIG });
});

afterAll(() => {
  rmSync(tree, { recursive: true, force: true, maxRetries: 5 });
});

describe("타입 우회를 잡는다", () => {
  test("any 를 잡는다", async () => {
    expect(
      await rules("a.ts", "export function 받는다(값: any): void {\n  void 값;\n}\n"),
    ).toContain("@typescript-eslint/no-explicit-any");
  });

  test("as 단언을 잡는다", async () => {
    const code = "const 값: unknown = 1;\nexport const 수 = 값 as number;\n";
    expect(await rules("b.ts", code)).toContain("@typescript-eslint/consistent-type-assertions");
  });

  test("꺾쇠 단언을 잡는다", async () => {
    expect(await rules("c.ts", "export const 수 = <number>(<unknown>1);\n")).toContain(
      "@typescript-eslint/consistent-type-assertions",
    );
  });

  test("값이 있다고 우기는 ! 를 잡는다", async () => {
    const code = "export function 첫째(목록: readonly string[]): string {\n  return 목록[0]!;\n}\n";
    expect(await rules("d.ts", code)).toContain("@typescript-eslint/no-non-null-assertion");
  });

  test("값이 있다고 우기는 확정 할당 단언(변수)을 잡는다", async () => {
    const code = "export function 읽는다(): number {\n  let 값!: number;\n  return 값;\n}\n";
    expect(await rules("d2.ts", code)).toContain("no-restricted-syntax");
  });

  test("값이 있다고 우기는 확정 할당 단언(클래스 필드)을 잡는다", async () => {
    const code = "export class 보관함 {\n  값!: number;\n}\n";
    expect(await rules("d3.ts", code)).toContain("no-restricted-syntax");
  });

  test("@ts-ignore 를 잡는다", async () => {
    expect(await rules("e.ts", "// @ts-ignore: 옛 코드\nexport const 수: number = 1;\n")).toContain(
      "@typescript-eslint/ban-ts-comment",
    );
  });

  test("@ts-nocheck 를 잡는다", async () => {
    expect(await rules("f.ts", "// @ts-nocheck\nexport const 수 = 1;\n")).toContain(
      "@typescript-eslint/ban-ts-comment",
    );
  });

  test("타입 시험 파일 밖의 @ts-expect-error 를 잡는다", async () => {
    const code =
      "// @ts-expect-error: 숫자는 문자열 자리에 들어가지 않는다\nexport const 글: string = 1;\n";
    expect(await rules("g.ts", code)).toContain("@typescript-eslint/ban-ts-comment");
  });

  test("any 가 다른 값으로 번지는 자리를 잡는다", async () => {
    const code = 'const 값 = JSON.parse("1");\nexport const 수: number = 값;\n';
    expect(await rules("h.ts", code)).toContain("@typescript-eslint/no-unsafe-assignment");
  });

  test(".d.ts 의 any 도 잡는다", async () => {
    expect(await rules("i.d.ts", "export declare const 값: any;\n")).toContain(
      "@typescript-eslint/no-explicit-any",
    );
  });

  test(".tsx 의 단언도 잡는다", async () => {
    const code =
      "const 값: unknown = 1;\nexport const 수 = 값 as number;\nexport const 화면 = <p>{수}</p>;\n";
    expect(await rules("j.tsx", code)).toContain("@typescript-eslint/consistent-type-assertions");
  });
});

describe("줄마다 규칙을 끄는 주석을 막는다", () => {
  test("끄는 주석은 듣지 않고 경고로 알린다", async () => {
    const messages = await lint(
      "k.ts",
      "// eslint-disable-next-line @typescript-eslint/no-explicit-any\nexport const 값: any = 1;\n",
    );

    expect(messages.map((message) => message.ruleId)).toContain(
      "@typescript-eslint/no-explicit-any",
    );
    // noInlineConfig 가 낸 경고는 규칙 이름이 없고 심각도가 1 이다. 린트 명령의 --max-warnings 0 이 이것을 빨갛게 한다.
    expect(messages.some((message) => message.ruleId === null && message.severity === 1)).toBe(
      true,
    );
  });
});

describe("쓸 수 있는 것은 통과한다", () => {
  test("as const 는 단언이 아니다", async () => {
    expect(await rules("l.ts", 'export const 종류 = ["a", "b"] as const;\n')).toEqual([]);
  });

  test("꺾쇠로 쓴 const 단언도 as const 와 같아 통과한다", async () => {
    expect(await rules("l2.ts", 'export const 종류 = <const>["a", "b"];\n')).toEqual([]);
  });

  test("타입 시험 파일은 까닭을 적은 @ts-expect-error 를 쓸 수 있다", async () => {
    const code =
      "// @ts-expect-error: 숫자는 문자열 자리에 들어가지 않는다\nexport const 글: string = 1;\n";
    expect(await rules("m.test-d.ts", code)).toEqual([]);
  });

  test("타입 시험 파일에서도 까닭 없는 @ts-expect-error 와 @ts-ignore 는 잡는다", async () => {
    expect(
      await rules("n.test-d.ts", "// @ts-expect-error\nexport const 글: string = 1;\n"),
    ).toContain("@typescript-eslint/ban-ts-comment");
    expect(
      await rules(
        "o.test-d.ts",
        "// @ts-ignore: 옛 코드를 그대로 둔다\nexport const 수: number = 1;\n",
      ),
    ).toContain("@typescript-eslint/ban-ts-comment");
  });

  test("타입이 맞는 평범한 코드는 보고가 없다", async () => {
    const code =
      "export function 더한다(왼쪽: number, 오른쪽: number): number {\n  return 왼쪽 + 오른쪽;\n}\n";
    expect(await rules("p.ts", code)).toEqual([]);
  });
});

// ADR 0036 "그래프 라이브러리": Recharts 는 그래프 부품 하나에 가두고 다른 화면 코드가 직접 부르지 않는다.
describe("그래프 라이브러리는 그래프 부품만 부른다", () => {
  const CHART = "apps/admin/components/molecules/TrendChart.tsx";

  test.each([
    ['import { LineChart } from "recharts";\nexport const 그림 = LineChart;\n'],
    ['import type { LineProps } from "recharts";\nexport type 선 = LineProps;\n'],
    ['export { Line } from "recharts";\n'],
    ['import "recharts/es6/index.js";\n'],
    ['export const 늦게 = import("recharts");\n'],
    ["export const 늦게 = import(`recharts`);\n"],
    ['export const 늦게 = import("recharts/es6/index.js");\n'],
    ['export type 선 = import("recharts").LineProps;\n'],
  ])("다른 파일의 import 를 잡는다: %s", async (code) => {
    const found = await rules("apps/admin/components/organisms/Other.tsx", code);
    expect(
      found.some((rule) => rule === "no-restricted-imports" || rule === "no-restricted-syntax"),
    ).toBe(true);
  });

  test("그래프 부품의 import 는 보고하지 않는다", async () => {
    const found = await rules(CHART, 'export { LineChart } from "recharts";\n');
    expect(found).not.toContain("no-restricted-imports");
  });

  test.each([
    ['export { 것 } from "recharts-like";\n'],
    ['export const 늦게 = import("recharts-like");\n'],
    ['export type 것 = import("recharts-like").Thing;\n'],
  ])("이름이 비슷한 다른 패키지는 보고하지 않는다: %s", async (code) => {
    const found = await rules("q.ts", code);
    expect(found).not.toContain("no-restricted-imports");
    expect(found).not.toContain("no-restricted-syntax");
  });
});
