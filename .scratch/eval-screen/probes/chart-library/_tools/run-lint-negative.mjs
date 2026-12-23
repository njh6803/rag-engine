// 대조 시험용. 파일 하나를 같은 설정으로 보고 결과를 출력 파일에 남긴다.
// 사용: node run-lint-negative.mjs <프로브 뿌리> <뿌리 기준 파일> <출력 파일>
import { writeFileSync } from "node:fs";
import { join, relative } from "node:path";
import { ESLint } from "eslint";

const [root, file, out] = process.argv.slice(2);
const eslint = new ESLint({ cwd: root, overrideConfigFile: join(import.meta.dirname, "eslint.config.mjs") });
const results = await eslint.lintFiles([file]);
const lines = results.flatMap((result) =>
  result.messages.map(
    (message) =>
      `${relative(root, result.filePath)}:${String(message.line)}:${String(message.column)} ${String(message.ruleId)} ${message.message}`,
  ),
);
const report = [`돌린 시각: ${new Date().toISOString()}`, `오류와 경고 ${String(lines.length)}개`, ...lines, ""].join("\n");
writeFileSync(out, report);
console.log(report);
