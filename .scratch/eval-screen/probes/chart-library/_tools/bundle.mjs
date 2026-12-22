// 후보 폴더마다 부품(src/EvalTrendChart.tsx) 하나를 esbuild 로 브라우저용으로 묶어 크기를 잰다.
// react, react-dom, react/jsx-runtime 은 앱에 이미 있어 묶음에서 뺀다. 줄이기(minify)를 켜고, 원래 크기와 gzip, brotli 크기를 적는다.
// Next 의 실제 묶음(Turbopack)과는 나무 흔들기가 달라 값이 다를 수 있다. 후보끼리 견주는 어림으로 쓴다.
// 사용: node bundle.mjs <프로브 뿌리> <후보 폴더 이름...>
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { brotliCompressSync, gzipSync } from "node:zlib";
import { build, version } from "esbuild";

const [root, ...names] = process.argv.slice(2);
if (root === undefined || names.length === 0) {
  throw new Error("사용: node bundle.mjs <프로브 뿌리> <후보 폴더 이름...>");
}

/** 입력 경로에서 패키지 이름을 뽑는다. pnpm 의 가상 저장소 경로(.pnpm/<id>/node_modules/<이름>)도 푼다. */
function packageOf(path) {
  const parts = path.split("node_modules/");
  const last = parts.at(-1);
  if (parts.length < 2 || last === undefined) {
    return "(부품 자신)";
  }
  const segments = last.split("/");
  return segments[0]?.startsWith("@") === true ? `${segments[0]}/${segments[1] ?? ""}` : (segments[0] ?? "");
}

for (const name of names) {
  const directory = join(root, name);
  const outfile = join(directory, "out", "bundle.min.js");
  const result = await build({
    absWorkingDir: directory,
    entryPoints: [join(directory, "src", "EvalTrendChart.tsx")],
    bundle: true,
    minify: true,
    format: "esm",
    platform: "browser",
    target: "es2022",
    jsx: "automatic",
    external: ["react", "react-dom", "react/jsx-runtime"],
    define: { "process.env.NODE_ENV": '"production"' },
    metafile: true,
    logLevel: "silent",
    outfile,
  });
  const bytes = readFileSync(outfile);
  const byPackage = new Map();
  for (const output of Object.values(result.metafile.outputs)) {
    for (const [input, info] of Object.entries(output.inputs)) {
      const key = packageOf(input);
      byPackage.set(key, (byPackage.get(key) ?? 0) + info.bytesInOutput);
    }
  }
  const top = [...byPackage.entries()].sort((a, b) => b[1] - a[1]);
  const kb = (value) => `${(value / 1024).toFixed(1)} KB`;
  const report = [
    `돌린 시각: ${new Date().toISOString()}, esbuild ${version}`,
    `묶은 것: src/EvalTrendChart.tsx (react, react-dom, react/jsx-runtime 제외, minify, esm, browser)`,
    `줄인 크기 ${kb(bytes.length)}, gzip ${kb(gzipSync(bytes, { level: 9 }).length)}, brotli ${kb(brotliCompressSync(bytes).length)}`,
    `경고 ${String(result.warnings.length)}개${result.warnings.length === 0 ? "" : `: ${result.warnings.map((warning) => warning.text).join(" / ")}`}`,
    `패키지별 묶음 안 크기(큰 것부터, 줄인 뒤 바이트):`,
    ...top.map(([key, value]) => `  ${key}: ${kb(value)}`),
    "",
  ].join("\n");
  writeFileSync(join(directory, "out", "bundle.txt"), report);
  console.log(`=== ${name}\n${report}`);
}
