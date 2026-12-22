// 부품을 Node 에서 고정 크기로 그려 본다(react-dom/server 의 renderToStaticMarkup). 브라우저가 없어 useEffect 는 돌지 않는다.
// 사용: node dist/render.js <출력 폴더>. 마크업은 ssr.html, 센 것은 ssr-summary.json 에 남긴다.
import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { renderToStaticMarkup } from "react-dom/server";
import { EvalTrendChart } from "./EvalTrendChart.tsx";
import { BASELINE, SAMPLE } from "./sample.ts";
import { summarize } from "./summarize.ts";

const outDir = process.argv[2];
if (outDir === undefined) {
  throw new Error("출력 폴더를 준다");
}
mkdirSync(outDir, { recursive: true });

let markup = "";
let failure: string | null = null;
try {
  markup = renderToStaticMarkup(
    <EvalTrendChart points={SAMPLE} baseline={BASELINE} width={640} height={320} />,
  );
} catch (error) {
  failure = error instanceof Error ? `${error.name}: ${error.message}` : String(error);
}

const summary = { node: process.version, error: failure, ...summarize(markup) };
writeFileSync(join(outDir, "ssr.html"), markup);
writeFileSync(join(outDir, "ssr-summary.json"), JSON.stringify(summary, null, 2));
console.log(failure === null ? summary.verdict : `오류: ${failure}`);
console.log(JSON.stringify({ tags: summary.tags, cssVariables: summary.cssVariables }));
