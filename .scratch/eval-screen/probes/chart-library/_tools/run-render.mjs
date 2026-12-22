// 후보 폴더마다 부품을 JS 로 옮긴 뒤(tsconfig.emit.json, 타입 검사 없이 CommonJS 로) Node 에서 한 번 그려 본다.
// Node 는 .tsx 를 그대로 돌리지 못해 옮기는 단계가 하나 낀다. 옮긴 JS 는 dist/ 에, 결과는 out/render.txt 와 render.tsx 가
// 쓰는 out/ssr.html, out/ssr-summary.json 에 남는다.
// 사용: node run-render.mjs <프로브 뿌리> <후보 폴더 이름...>
import { spawnSync } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const [root, ...names] = process.argv.slice(2);
if (root === undefined || names.length === 0) {
  throw new Error("사용: node run-render.mjs <프로브 뿌리> <후보 폴더 이름...>");
}

function run(directory, args) {
  const result = spawnSync(process.execPath, args, {
    cwd: directory,
    encoding: "utf-8",
    timeout: 180000,
  });
  return {
    status: result.status,
    error: result.error === undefined ? null : String(result.error),
    output: `${result.stdout ?? ""}${result.stderr ?? ""}`.trim(),
  };
}

for (const name of names) {
  const directory = join(root, name);
  const tsc = join(directory, "node_modules", "typescript", "bin", "tsc");
  const emit = run(directory, [tsc, "--pretty", "false", "-p", join(directory, "tsconfig.emit.json")]);
  // 후보 폴더의 package.json 은 "type": "module" 이라, 옮긴 CommonJS 가 든 dist/ 에 따로 적는다.
  mkdirSync(join(directory, "dist"), { recursive: true });
  writeFileSync(join(directory, "dist", "package.json"), '{ "type": "commonjs" }\n');
  const render = run(directory, [join(directory, "dist", "render.js"), join(directory, "out")]);
  const report = [
    `돌린 시각: ${new Date().toISOString()}, Node ${process.version}`,
    `1) 옮기기: tsc -p tsconfig.emit.json -> 종료 코드 ${String(emit.status)}${emit.error === null ? "" : ` (${emit.error})`}`,
    emit.output === "" ? "(출력 없음)" : emit.output,
    `2) 그리기: node dist/render.js out -> 종료 코드 ${String(render.status)}${render.error === null ? "" : ` (${render.error})`}`,
    render.output === "" ? "(출력 없음)" : render.output,
    "",
  ].join("\n");
  writeFileSync(join(directory, "out", "render.txt"), report);
  console.log(`=== ${name}\n${report}`);
}
