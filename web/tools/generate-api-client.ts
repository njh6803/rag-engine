/**
 * 생성 API 코드의 타입을 계약 파일에서 만든다(ADR 0026). 저장소 뿌리의 `openapi.json`에서
 * `packages/api-client`의 `src/generated/openapi.ts`를 만든다. 생성물은 커밋하고 손으로 고치지 않는다.
 * `--check` 는 다시 생성한 결과가 커밋된 생성물과 바이트까지 같은지 보는 `pnpm -C web verify` 의 한
 * 단계다. 이 단계가 보는 것은 계약 파일(`openapi.json`)과 생성물의 차이뿐이다. 서버와 계약 파일의
 * 차이는 파이썬 시험(`tests/server/test_openapi_contract.py`)이 보고, 계약 파일을 고치고 생성물을
 * 다시 만들지 않으면 이 단계가 빨개진다. 둘이 함께 돌아 계약 파일과 생성물이 같은 PR 에 담긴다.
 * agent-os 의 같은 이름의 도구에서 옮겼고 대상은 하나다.
 *
 * 만드는 차례는 둘이다.
 * 1. openapi-typescript 의 출력. 기본값에 옵션 둘을 더한다(`defaultNonNullable`, 바이너리 칸의 `Blob`.
 *    까닭은 `generate` 안의 주석). CLI 가 아니라 API 를 부른다. CLI 는 머리 주석을 붙이고 Redocly
 *    설정을 따로 찾는다. API 는 operationId 중복을 에러로 보는 기본 설정이다. `--immutable` 을 주지
 *    않는다. openapi-fetch 0.17.0 이 readonly 배열을 배열로 보지 못해 응답을 순회할 수 없다(agent-os
 *    ADR 0021 의 2026-09-29 이력). 열거는 기본값으로 리터럴 유니온이다. 이 저장소의 계약에서는 출력에
 *    `any` 가 나오지 않아 따로 고치는 단계가 없다. 원칙 II 의 판정은 만든 코드에도 걸리므로(ADR 0027)
 *    나오게 되면 판정자가 빨개지고, 그때 그 자리만 바꾸는 단계를 더한다.
 * 2. Prettier. 생성물도 verify 의 포맷 검사(`pnpm run format`) 범위다. 저장소가 `* text=auto eol=lf` 라
 *    윈도우와 CI 가 같은 바이트를 본다.
 *
 * 사용: node tools/generate-api-client.ts [--check] [계약 파일]. 계약 파일을 주지 않으면 저장소 뿌리의
 * `openapi.json` 이다. 쓰는 곳은 늘 커밋된 생성물이다. `--check` 는 쓰지 않고, 어긋나면 한 줄을 쓰고 1.
 */

import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { pathToFileURL } from "node:url";
import openapiTS, { astToString } from "openapi-typescript";
import { format, resolveConfig } from "prettier";
import ts from "typescript";

const WEB = dirname(import.meta.dirname);
const REPOSITORY = dirname(WEB);

export const CONTRACT = join(REPOSITORY, "openapi.json");
export const GENERATED = join(WEB, "packages", "api-client", "src", "generated", "openapi.ts");

const HEADER = [
  "// 생성물이다. 손으로 고치지 않는다. 루트 openapi.json 에서 `pnpm -C web run generate:api-client` 로 만든다.",
  "// openapi-typescript 의 출력 그대로다(web/tools/generate-api-client.ts).",
  "",
  "",
].join("\n");

/** 계약 파일에서 커밋될 생성물의 바이트를 만든다. */
export async function generate(contract: string = CONTRACT): Promise<string> {
  const types = astToString(
    await openapiTS(pathToFileURL(contract), {
      // 요청 본문의 기본값이 있는 칸을 보내지 않아도 되게 둔다. 기본값(true)은 그런 칸을 필수로 만들어
      // 서버가 받는 `{"reread": true}` 를 타입이 거절한다. 대가로 응답 모델의 기본값이 있는 칸도 선택이
      // 된다(지금은 `ProblemDetails.type` 하나). 읽는 쪽이 없는 값을 다루면 되고 서버가 칸을 빼먹지 않는다.
      defaultNonNullable: false,
      // 업로드의 파일 칸은 글자가 아니라 브라우저가 고른 `File`(`Blob`)이다. FastAPI 는 그 칸을
      // `type: string` 과 `contentMediaType`(3.1)으로 적고, `format: binary`(3.0)로 적는 계약도 받는다.
      transform(schemaObject) {
        if (
          schemaObject.format === "binary" ||
          ("contentMediaType" in schemaObject &&
            schemaObject.contentMediaType === "application/octet-stream")
        ) {
          return ts.factory.createTypeReferenceNode("Blob");
        }
        return undefined;
      },
    }),
  );
  const options = await resolveConfig(GENERATED);
  return format(HEADER + types, { ...options, filepath: GENERATED });
}

/** 커밋될 생성물을 쓴다. */
async function write(contract: string): Promise<void> {
  const generated = await generate(contract);
  mkdirSync(dirname(GENERATED), { recursive: true });
  writeFileSync(GENERATED, generated);
}

/** 커밋된 생성물이 계약에서 다시 생성한 것과 다르면 그 진단, 같으면 null. 쓰지 않는다. */
async function staleness(contract: string): Promise<string | null> {
  const generated = await generate(contract);
  if (existsSync(GENERATED) && readFileSync(GENERATED, "utf-8") === generated) {
    return null;
  }
  return `생성물이 계약과 다르다: ${contract}. pnpm -C web run generate:api-client 로 다시 생성해 같은 커밋에 담는다`;
}

if (import.meta.main) {
  const args = process.argv.slice(2);
  const contract = args.find((arg) => arg !== "--check") ?? CONTRACT;
  if (args.includes("--check")) {
    const problem = await staleness(contract);
    if (problem !== null) {
      console.log(problem);
      process.exitCode = 1;
    }
  } else {
    await write(contract);
  }
}
