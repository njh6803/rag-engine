// 후보 폴더마다 그 폴더에 깔린 TypeScript 로 `tsc --noEmit -p tsconfig.json` 을 돌리고 결과를 out/tsc.txt 에 남긴다.
// 사용: node run-tsc.mjs <프로브 뿌리> <후보 폴더 이름...>
import { spawnSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const [root, ...names] = process.argv.slice(2);
if (root === undefined || names.length === 0) {
  throw new Error("사용: node run-tsc.mjs <프로브 뿌리> <후보 폴더 이름...>");
}

for (const name of names) {
  const directory = join(root, name);
  const tsc = join(directory, "node_modules", "typescript", "bin", "tsc");
  const version = JSON.parse(
    readFileSync(join(directory, "node_modules", "typescript", "package.json"), "utf-8"),
  ).version;
  const started = Date.now();
  const run = spawnSync(
    process.execPath,
    [tsc, "--noEmit", "--pretty", "false", "-p", join(directory, "tsconfig.json")],
    { cwd: directory, encoding: "utf-8", timeout: 180000 },
  );
  const seconds = ((Date.now() - started) / 1000).toFixed(1);
  const output = `${run.stdout ?? ""}${run.stderr ?? ""}`.trim();
  const report = [
    `명령: tsc --noEmit --pretty false -p tsconfig.json (TypeScript ${version}, Node ${process.version})`,
    `돌린 시각: ${new Date().toISOString()}, 걸린 시간 ${seconds}초`,
    `종료 코드: ${String(run.status)}${run.error === undefined ? "" : ` (${String(run.error)})`}`,
    `출력:`,
    output === "" ? "(없음)" : output,
    "",
  ].join("\n");
  writeFileSync(join(directory, "out", "tsc.txt"), report);
  console.log(`=== ${name}\n${report}`);
}
