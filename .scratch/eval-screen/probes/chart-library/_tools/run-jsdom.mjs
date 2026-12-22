// 후보의 부품을 jsdom(저장소의 화면 시험이 도는 환경과 같은 30.1.1) 안에서 React 로 그려 보고 무엇이 나오는지 남긴다.
// run-render.mjs 가 옮겨 둔 dist/ 의 JS 를 쓴다. 후보 하나를 프로세스 하나에서 본다(전역을 jsdom 것으로 바꾸기 때문이다).
// jsdom 에는 ResizeObserver 와 canvas 의 getContext 가 없다. 저장소의 시험 환경(vitest 의 jsdom)도 같다.
// 사용: node run-jsdom.mjs <프로브 뿌리> <후보 폴더 이름>   -> <후보>/out/jsdom.html, <후보>/out/jsdom-summary.json
import { writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { join } from "node:path";
import { JSDOM, VirtualConsole } from "jsdom";

const [root, name] = process.argv.slice(2);
if (root === undefined || name === undefined) {
  throw new Error("사용: node run-jsdom.mjs <프로브 뿌리> <후보 폴더 이름>");
}
const directory = join(root, name);

const messages = [];
const virtualConsole = new VirtualConsole();
for (const level of ["error", "warn", "jsdomError"]) {
  virtualConsole.on(level, (...args) => {
    messages.push(`${level}: ${args.map((arg) => (arg instanceof Error ? arg.message : String(arg))).join(" ")}`.slice(0, 300));
  });
}
const dom = new JSDOM('<!doctype html><html><body><div id="root"></div></body></html>', {
  pretendToBeVisual: true,
  url: "http://localhost/",
  virtualConsole,
});

// 라이브러리가 불러올 때 window 를 보는 일이 있어, 전역을 먼저 jsdom 것으로 채운 뒤 부품을 불러온다.
const { window } = dom;
for (const key of Object.getOwnPropertyNames(window)) {
  if (!(key in globalThis)) {
    Object.defineProperty(globalThis, key, {
      configurable: true,
      get: () => window[key],
      set: (value) => {
        Object.defineProperty(globalThis, key, { configurable: true, writable: true, value });
      },
    });
  }
}
Object.defineProperty(globalThis, "window", { configurable: true, value: window });
Object.defineProperty(globalThis, "document", { configurable: true, value: window.document });
Object.defineProperty(globalThis, "navigator", { configurable: true, value: window.navigator });
globalThis.IS_REACT_ACT_ENVIRONMENT = true;

const original = { error: console.error, warn: console.warn };
console.error = (...args) => {
  messages.push(`console.error: ${args.map(String).join(" ")}`.slice(0, 300));
};
console.warn = (...args) => {
  messages.push(`console.warn: ${args.map(String).join(" ")}`.slice(0, 300));
};

const require = createRequire(join(directory, "package.json"));
let html = "";
let failure = null;
try {
  const React = require("react");
  const { createRoot } = require("react-dom/client");
  const { EvalTrendChart } = require("./dist/EvalTrendChart.js");
  const { SAMPLE, BASELINE } = require("./dist/sample.js");
  const container = window.document.getElementById("root");
  const reactRoot = createRoot(container);
  await React.act(async () => {
    reactRoot.render(
      React.createElement(EvalTrendChart, { points: SAMPLE, baseline: BASELINE, width: 640, height: 320 }),
    );
  });
  // 효과와 타이머가 한 번 더 돌 틈을 준다.
  await React.act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 200));
  });
  html = container.innerHTML;
  await React.act(async () => {
    reactRoot.unmount();
  });
} catch (error) {
  failure = error instanceof Error ? `${error.name}: ${error.message}` : String(error);
}
console.error = original.error;
console.warn = original.warn;

const { summarize } = require("./dist/summarize.js");
const summary = {
  node: process.version,
  jsdom: createRequire(import.meta.url)("jsdom/package.json").version,
  error: failure,
  hasResizeObserver: typeof window.ResizeObserver !== "undefined",
  messages: [...new Set(messages)],
  ...summarize(html),
};
writeFileSync(join(directory, "out", "jsdom.html"), html);
writeFileSync(join(directory, "out", "jsdom-summary.json"), JSON.stringify(summary, null, 2));
console.log(`=== ${name}`);
console.log(failure === null ? summary.verdict : `오류: ${failure}`);
console.log(JSON.stringify({ tags: summary.tags, roles: summary.roles, tabindexCount: summary.tabindexCount, classNames: summary.classNames.slice(0, 12), messages: summary.messages }, null, 1));
process.exit(0);
