// e2e 장면이 서버를 거치지 않고 데이터베이스의 값을 직접 고치는 자리. 지금의 서버에는 "새 릴리스가 낱말 분석기를 바꿔 재색인이
// 필요한 지식베이스"를 만드는 길이 없다(새 릴리스가 없다). 그래서 옛 릴리스가 만든 색인 버전을 흉내 내려고 현재 버전의 칸 하나를
// 고친다.
// 값은 이 e2e 만 쓰는 데이터베이스(`rag_e2e`)에만 쓰고, 주소는 환경 변수로 넘겨 명령줄에 싣지 않는다.

import { spawnSync } from "node:child_process";
import { join } from "node:path";
import { databaseAddresses } from "./env";

const REPO = join(import.meta.dirname, "..", "..", "..", "..");
const COMMAND_MS = 120_000;

// 현재 버전의 낱말 분석기 버전을 옛 값으로 되돌린다. 서버는 이 버전을 "새 릴리스가 낱말 분석기를 바꿨다" 로 읽는다.
const MAKE_TOKENIZER_OUTDATED = [
  "import os",
  "import psycopg",
  "with psycopg.connect(os.environ['E2E_DATABASE_URL'], autocommit=True) as connection:",
  "    connection.execute(\"UPDATE index_versions SET tokenizer_version = '0' WHERE status = 'current'\")",
].join("\n");

/** 기본 지식베이스의 현재 색인 버전을 옛 낱말 분석기 버전으로 만들어, 대시보드가 "다시 색인해야 합니다" 를 보이게 한다. */
export function makeTokenizerOutdated(): void {
  const { e2e: databaseUrl } = databaseAddresses();
  const found = spawnSync("uv", ["run", "--frozen", "python", "-c", MAKE_TOKENIZER_OUTDATED], {
    cwd: REPO,
    encoding: "utf-8",
    timeout: COMMAND_MS,
    env: { ...process.env, PYTHONUTF8: "1", E2E_DATABASE_URL: databaseUrl },
  });
  if (found.status !== 0) {
    // 오류 글에 데이터베이스 주소가 들 수 있어 주소를 지우고 싣는다.
    const reason = (found.error?.message ?? `${found.stdout}${found.stderr}`)
      .replaceAll(databaseUrl, "[데이터베이스 주소]")
      .trim();
    throw new Error(`현재 색인 버전을 고치지 못했다:\n${reason}`);
  }
}
