// web 뼈대 티켓(admin 01)의 프로브. 지은 관리자 페이지 앱(web/apps/admin)을 실제로 띄워 셋을 잰다.
//
//   R  중계의 서버 주소가 지을 때 굳는지 뜰 때 읽히는지. 지을 때 서버 대역 A(18001)를 주고, 띄울 때 B(18002)를
//      준다. /api/v1/ping 요청이 어느 대역에 닿는지 본다. 같은 요청에 실은 Authorization 머리가 대역에 그대로
//      닿는지도 본다(R 회차의 같은 요청).
//   H  앱이 내는 응답에 머리 셋(Content-Security-Policy, X-Content-Type-Options, Referrer-Policy)이 붙는지.
//      화면(/), 중계한 응답(/api/v1/ping), 없는 경로(404), 정적 파일(/_next/static/…)에서 본다.
//   S  화면에 `script-src 'self'` 를 더하면 화면이 뜨는지. 앱 앞에 응답 머리만 덧붙이는 얇은 대리 서버를 세워
//      같은 Chromium 으로 두 번 연다(대조: 덧붙이지 않은 것, 시험: `script-src 'self'` 를 덧붙인 것). 앱의 설정을
//      고치지 않는다. 뜨는지는 화면의 글(본문), 브라우저의 콘솔 오류와 페이지 오류, 정책 위반으로 막힌 스크립트의
//      수, 하이드레이션이 끝났는지(문서에 React 의 컨테이너 표지가 있는지)로 본다. 첫 실행에는 `self.__next_f` 가
//      있는지도 봤는데, 막힌 회차에서도 있어(바깥 묶음이 만든다) 가르는 지표가 아니라서 뺐다.
//
// 측정은 Windows 개발 PC 에서 `next build` 와 `next start`(Next 16.3.6, Node 24.19.0)로 지은 앱으로 했고,
// 서버 자리에는 받은 요청을 적는 Node 대역을 세웠다. 이 저장소의 서버 코드가 어떻게 판정하는지는 잰 것이
// 아니다. 브라우저는 Playwright 의 Chromium(캐시에 있는 것)이다.
//
// 실행: node .scratch/admin/probes/web_skeleton/relay.mjs > .scratch/admin/probes/web_skeleton/run_out.txt
// (저장소 루트에서. 먼저 `pnpm -C web install` 로 의존성이 깔려 있어야 한다.)

import { spawn, spawnSync } from "node:child_process";
import { createServer, request as httpRequest } from "node:http";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = join(HERE, "..", "..", "..", "..");
const APP = join(ROOT, "web", "apps", "admin");
const requireFromApp = createRequire(join(APP, "package.json"));
const NEXT_BIN = requireFromApp.resolve("next/dist/bin/next");

const STUB_A = 18001;
const STUB_B = 18002;
const APP_PORT = 13000;
const FRONT_PORT = 13001;
const SERVER_URL_ENV = "RAG_SERVER_URL";

function say(line = "") {
  process.stdout.write(`${line}\n`);
}

/** 받은 요청을 적고 JSON 으로 답하는 서버 대역. */
function stub(name, port) {
  const seen = [];
  const server = createServer((req, res) => {
    seen.push({ url: req.url, authorization: req.headers.authorization ?? null });
    res.setHeader("content-type", "application/json");
    res.end(JSON.stringify({ stub: name }));
  });
  return new Promise((resolve) => {
    server.listen(port, "127.0.0.1", () => resolve({ name, seen, server }));
  });
}

function get(port, path, headers = {}) {
  return new Promise((resolve, reject) => {
    const req = httpRequest(
      { host: "127.0.0.1", port, path, headers, method: "GET" },
      (res) => {
        const chunks = [];
        res.on("data", (chunk) => chunks.push(chunk));
        res.on("end", () =>
          resolve({ status: res.statusCode, headers: res.headers, body: Buffer.concat(chunks).toString("utf8") }),
        );
      },
    );
    req.on("error", reject);
    req.end();
  });
}

async function waitUntilUp(port) {
  const deadline = Date.now() + 60_000;
  while (Date.now() < deadline) {
    try {
      await get(port, "/");
      return;
    } catch {
      await new Promise((resolve) => setTimeout(resolve, 300));
    }
  }
  throw new Error(`포트 ${port} 가 60초 안에 뜨지 않았다`);
}

function runNext(args, env) {
  return spawnSync(process.execPath, [NEXT_BIN, ...args], {
    cwd: APP,
    env: { ...process.env, ...env },
    encoding: "utf8",
    timeout: 300_000,
  });
}

function startNext(env) {
  const child = spawn(process.execPath, [NEXT_BIN, "start", "--hostname", "127.0.0.1", "--port", String(APP_PORT)], {
    cwd: APP,
    env: { ...process.env, ...env },
    stdio: "ignore",
  });
  return child;
}

function stopTree(child) {
  if (child.pid === undefined) return;
  spawnSync("taskkill", ["/T", "/F", "/PID", String(child.pid)], { stdio: "ignore" });
}

const a = await stub("A", STUB_A);
const b = await stub("B", STUB_B);

say("== 지을 때 서버 주소 A, 띄울 때 서버 주소 B");
const build = runNext(["build"], { [SERVER_URL_ENV]: `http://127.0.0.1:${STUB_A}` });
say(`next build 종료 코드 ${build.status}`);
if (build.status !== 0) {
  say(build.stdout);
  say(build.stderr);
  process.exit(1);
}

const app = startNext({ [SERVER_URL_ENV]: `http://127.0.0.1:${STUB_B}` });
try {
  await waitUntilUp(APP_PORT);

  say("");
  say("== R. /api/v1/ping 을 Authorization 머리와 함께 보낸다");
  const relayed = await get(APP_PORT, "/api/v1/ping", { authorization: "Bearer probe-token" });
  say(`응답 ${relayed.status} ${relayed.body}`);
  say(`대역 A 가 받은 요청 ${JSON.stringify(a.seen)}`);
  say(`대역 B 가 받은 요청 ${JSON.stringify(b.seen)}`);
  const hitA = a.seen.length > 0;
  const hitB = b.seen.length > 0;
  say(`표지: 요청이 대역 하나에만 닿았다 = ${hitA !== hitB}`);
  say(`판정: 서버 주소는 ${hitA ? "지을 때(A)" : hitB ? "뜰 때(B)" : "알 수 없음"} 정해진다`);

  say("");
  say("== H. 응답 머리");
  const page = await get(APP_PORT, "/");
  const asset = /\/_next\/static\/[^"']+\.js/.exec(page.body)?.[0];
  const targets = [
    ["/ (화면)", await get(APP_PORT, "/")],
    ["/api/v1/ping (중계한 응답)", relayed],
    ["/no-such-path (404)", await get(APP_PORT, "/no-such-path")],
    [`${asset ?? "(정적 파일 경로를 찾지 못함)"} (정적 파일)`, asset === undefined ? { status: 0, headers: {} } : await get(APP_PORT, asset)],
  ];
  for (const [label, response] of targets) {
    say(`${label}: 상태 ${response.status}`);
    for (const name of ["content-security-policy", "x-content-type-options", "referrer-policy"]) {
      say(`  ${name}: ${response.headers[name] ?? "(없음)"}`);
    }
  }

  say("");
  say("== S. script-src 'self' 를 덧붙인 화면");
  const { chromium } = requireFromApp("@playwright/test");
  const browser = await chromium.launch();
  for (const [label, extra] of [
    ["대조(덧붙이지 않음)", null],
    ["시험(script-src 'self')", "script-src 'self'"],
  ]) {
    const front = createServer((req, res) => {
      const upstream = httpRequest(
        { host: "127.0.0.1", port: APP_PORT, path: req.url, method: req.method, headers: req.headers },
        (answer) => {
          const headers = { ...answer.headers };
          if (extra !== null) {
            headers["content-security-policy"] = `${headers["content-security-policy"] ?? ""}; ${extra}`;
          }
          res.writeHead(answer.statusCode ?? 502, headers);
          answer.pipe(res);
        },
      );
      req.pipe(upstream);
    });
    await new Promise((resolve) => front.listen(FRONT_PORT, "127.0.0.1", resolve));
    const context = await browser.newContext();
    const tab = await context.newPage();
    const problems = [];
    tab.on("console", (message) => {
      if (message.type() === "error") problems.push(`console: ${message.text().slice(0, 160)}`);
    });
    tab.on("pageerror", (error) => problems.push(`pageerror: ${String(error).slice(0, 160)}`));
    const response = await tab.goto(`http://127.0.0.1:${FRONT_PORT}/`, { waitUntil: "load" });
    await tab.waitForTimeout(1500);
    const state = await tab.evaluate(() => ({
      heading: document.querySelector("h1")?.textContent ?? null,
      hydrated: Object.keys(document).some((key) => key.startsWith("__reactContainer")),
    }));
    say(`${label}: 상태 ${response?.status()}, CSP 머리 "${response?.headers()["content-security-policy"]}"`);
    const blocked = problems.filter((problem) => problem.includes("Content Security Policy")).length;
    say(`  본문 제목 ${JSON.stringify(state.heading)}, 하이드레이션이 끝났다 ${state.hydrated}`);
    say(`  정책 위반으로 막힌 스크립트 ${blocked}건, 오류 전체 ${problems.length}건`);
    for (const problem of problems.slice(0, 4)) say(`    ${problem}`);
    await context.close();
    await new Promise((resolve) => front.close(resolve));
  }
  await browser.close();
} finally {
  stopTree(app);
  a.server.close();
  b.server.close();
}
