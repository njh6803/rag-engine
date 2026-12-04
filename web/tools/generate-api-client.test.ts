// 생성 스크립트(generate-api-client.ts)의 테스트. 생성물 최신성은 저장소 상태와 계약 사본의 변이로 잰다.
// 변이는 저장소 밖 임시 사본에 넣는다. 커밋한 계약과 생성물을 건드리지 않는다.

import { spawnSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, relative } from "node:path";
import { afterEach, describe, expect, test } from "vitest";
import { CONTRACT, GENERATED, generate } from "./generate-api-client.ts";

const WEB = dirname(import.meta.dirname);
const TOOL = join(import.meta.dirname, "generate-api-client.ts");

const temporaries: string[] = [];

afterEach(() => {
  for (const root of temporaries.splice(0)) {
    rmSync(root, { recursive: true, force: true, maxRetries: 5 });
  }
});

/** 계약의 글 한 곳을 바꾼 사본에 최신성 검사를 CLI 로 돌린다. 바꿀 글은 계약에 정확히 한 번 있어야 한다. */
function checkWithEdit(before: string, after: string): { status: number | null; stdout: string } {
  const 계약 = readFileSync(CONTRACT, "utf-8");
  expect(계약.split(before).length - 1).toBe(1);
  const root = mkdtempSync(join(tmpdir(), "generate-api-client-"));
  temporaries.push(root);
  const 사본 = join(root, "openapi.json");
  writeFileSync(사본, 계약.replace(before, after));
  const run = spawnSync(process.execPath, [TOOL, "--check", 사본], { cwd: WEB, encoding: "utf-8" });
  return { status: run.status, stdout: run.stdout };
}

/** 제목 한 줄을 바꾼다. 제목은 생성물에 실리지 않는다. */
function checkWithEditedTitle(): { status: number | null; stdout: string } {
  return checkWithEdit('"title": "rag-engine"', '"title": "다른 이름"');
}

/** 오퍼레이션 이름 하나를 바꾼다. 생성물의 타입 이름이 달라진다. */
function checkWithRenamedOperation(): { status: number | null; stdout: string } {
  return checkWithEdit('"operationId": "list_tokens"', '"operationId": "list_all_tokens"');
}

describe("생성물 최신성", () => {
  test("이 저장소의 생성물은 루트 openapi.json 에서 다시 생성한 것과 바이트까지 같다", async () => {
    expect(await generate(CONTRACT)).toBe(readFileSync(GENERATED, "utf-8"));
  });

  test("계약 파일은 저장소 뿌리의 것이고 생성물은 api-client 패키지의 것이다", () => {
    // 저장소를 어느 폴더 아래에 체크아웃해도 같도록 저장소 뿌리 기준의 상대 경로로 견준다.
    const repository = dirname(WEB);
    expect(relative(repository, CONTRACT).replaceAll("\\", "/")).toBe("openapi.json");
    expect(relative(repository, GENERATED).replaceAll("\\", "/")).toBe(
      "web/packages/api-client/src/generated/openapi.ts",
    );
  });

  test("계약의 제목 한 줄을 바꾼 사본에서는 생성물이 같아 최신성 검사가 초록이다", () => {
    // 제목은 생성물에 실리지 않는다. 계약 파일만 고치고 생성물을 다시 만들지 않아도 되는 변경이다.
    const run = checkWithEditedTitle();

    expect(run.status).toBe(0);
    expect(run.stdout).toBe("");
  });

  test("오퍼레이션 이름을 바꾼 사본에서 최신성 검사가 빨갛고 다시 생성하라고 말한다", () => {
    const run = checkWithRenamedOperation();

    expect(run.status).toBe(1);
    expect(run.stdout).toContain("pnpm -C web run generate:api-client");
  });

  test("최신성 검사는 어긋남을 찾아도 커밋된 생성물을 고쳐 쓰지 않는다", async () => {
    checkWithRenamedOperation();

    // 실행 직전의 파일과 비교하지 않는다. 앞 테스트가 이미 고쳐 썼다면 둘이 같아 초록이 된다.
    expect(readFileSync(GENERATED, "utf-8")).toBe(await generate(CONTRACT));
  });

  test("계약을 주지 않은 최신성 검사는 이 저장소에서 초록이다", () => {
    const run = spawnSync(process.execPath, [TOOL, "--check"], { cwd: WEB, encoding: "utf-8" });

    expect(run.stdout).toBe("");
    expect(run.status).toBe(0);
  });
});
