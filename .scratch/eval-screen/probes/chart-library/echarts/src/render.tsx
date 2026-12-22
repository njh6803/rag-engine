// 부품을 Node 에서 고정 크기로 그려 본다. 둘을 본다.
// 1) react-dom/server 의 renderToStaticMarkup 으로 React 부품(echarts-for-react)을 그린 것 -> ssr.html, ssr-summary.json
// 2) ECharts 자신의 서버 그리기(init 의 ssr: true 와 renderToSVGString)로 같은 설정을 그린 것 -> ssr-native.svg,
//    ssr-native-summary.json. 색에 넣은 CSS 변수(var(--accent))가 그대로 나오는지도 여기서 본다.
// 사용: node dist/render.js <출력 폴더>
import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import * as echarts from "echarts/core";
import { renderToStaticMarkup } from "react-dom/server";
import { EvalTrendChart, trendOption } from "./EvalTrendChart.tsx";
import { BASELINE, SAMPLE } from "./sample.ts";
import { summarize } from "./summarize.ts";

const outDir = process.argv[2];
if (outDir === undefined) {
  throw new Error("출력 폴더를 준다");
}
mkdirSync(outDir, { recursive: true });

function describe(error: unknown): string {
  return error instanceof Error ? `${error.name}: ${error.message}` : String(error);
}

let markup = "";
let failure: string | null = null;
try {
  markup = renderToStaticMarkup(
    <EvalTrendChart points={SAMPLE} baseline={BASELINE} width={640} height={320} />,
  );
} catch (error) {
  failure = describe(error);
}
const summary = { node: process.version, error: failure, ...summarize(markup) };
writeFileSync(join(outDir, "ssr.html"), markup);
writeFileSync(join(outDir, "ssr-summary.json"), JSON.stringify(summary, null, 2));
console.log(failure === null ? `React 부품: ${summary.verdict}` : `React 부품 오류: ${failure}`);

let native = "";
let nativeFailure: string | null = null;
try {
  const chart = echarts.init(null, null, { renderer: "svg", ssr: true, width: 640, height: 320 });
  chart.setOption(trendOption(SAMPLE, BASELINE));
  native = chart.renderToSVGString();
  chart.dispose();
} catch (error) {
  nativeFailure = describe(error);
}
const nativeSummary = { node: process.version, error: nativeFailure, ...summarize(native) };
writeFileSync(join(outDir, "ssr-native.svg"), native);
writeFileSync(join(outDir, "ssr-native-summary.json"), JSON.stringify(nativeSummary, null, 2));
console.log(
  nativeFailure === null
    ? `ECharts 서버 그리기: ${nativeSummary.verdict}`
    : `ECharts 서버 그리기 오류: ${nativeFailure}`,
);
console.log(JSON.stringify({ cssVariables: nativeSummary.cssVariables, tags: nativeSummary.tags }));
