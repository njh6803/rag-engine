// 후보 폴더마다 src/ 의 부품을 저장소와 같은 ESLint 규칙(eslint.config.mjs)으로 보고 결과를 out/eslint.txt 에 남긴다.
// 경고도 실패로 센다(저장소의 lint 명령이 --max-warnings 0 이다).
// 사용: node run-lint.mjs <프로브 뿌리> <후보 폴더 이름...>
import { readFileSync, writeFileSync } from "node:fs";
import { join, relative } from "node:path";
import { ESLint } from "eslint";

const [root, ...names] = process.argv.slice(2);
if (root === undefined || names.length === 0) {
  throw new Error("사용: node run-lint.mjs <프로브 뿌리> <후보 폴더 이름...>");
}

function versionOf(name) {
  return JSON.parse(
    readFileSync(join(import.meta.dirname, "node_modules", name, "package.json"), "utf-8"),
  ).version;
}

const eslint = new ESLint({
  cwd: root,
  overrideConfigFile: join(import.meta.dirname, "eslint.config.mjs"),
});

for (const name of names) {
  const results = await eslint.lintFiles([`${name}/src/**/*.{ts,tsx}`]);
  const lines = [];
  let errors = 0;
  let warnings = 0;
  for (const result of results) {
    errors += result.errorCount;
    warnings += result.warningCount;
    for (const message of result.messages) {
      lines.push(
        `${relative(root, result.filePath)}:${String(message.line)}:${String(message.column)} ${message.severity === 2 ? "error" : "warning"} ${String(message.ruleId)} ${message.message}`,
      );
    }
  }
  const report = [
    `돌린 시각: ${new Date().toISOString()}`,
    `ESLint ${versionOf("eslint")}, typescript-eslint ${versionOf("typescript-eslint")}, TypeScript ${versionOf("typescript")}`,
    `본 파일: ${results.map((result) => relative(root, result.filePath)).join(", ")}`,
    `오류 ${String(errors)}개, 경고 ${String(warnings)}개`,
    ...lines,
    "",
  ].join("\n");
  writeFileSync(join(root, name, "out", "eslint.txt"), report);
  console.log(`=== ${name}\n${report}`);
}
