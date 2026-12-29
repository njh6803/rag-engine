// 내보내기 프로브. 감사 기록을 내보내는 큰 응답이 관리자 페이지의 중계(Next의 `rewrites`)를 지나 브라우저에서 파일로 저장될
// 때까지를 잰다. 관리자 페이지 앱(web/apps/admin)을 `next build`와 `next start`로 띄우고, 서버 자리에는 길이가
// 같고 값이 다른 줄을 흘려보내는 Node 대역을 세운다. 서버가 답을 다 모으지 않고 흘려보내는 경로는 이 제품에 아직 없다.
// JSON Lines의 `Content-Type`은 `application/x-ndjson`, CSV는 `text/csv`로 보낸다. 줄의 모양은 두 형식이 같다.
//
//   N   Node의 http 요청으로 Next에 바로 붙어 받는다.
//     N-full     JSON Lines로 줄 100만을 쉬지 않고 받는다. 받은 줄과 걸린 시간, 중계가 압축했는지, 그동안 Next 프로세스의
//                가장 큰 메모리. 받는 쪽은 브라우저처럼 gzip을 받는다고 알린다.
//     N-csv      CSV로 같은 것을 받는다.
//     N-break    절반을 보낸 뒤 대역이 연결을 끊는다(서버가 보내다 죽은 때). 받는 쪽이 정상 끝으로 보는지 오류로 보는지.
//     N-25, N-35 절반을 보낸 뒤 25초, 35초를 쉬고 이어 보낸다. 중계의 30초 한도가 답을 흘려보내는 동안에도 걸리는지.
//     N-45       45초에 걸쳐 고르게 나눠 보낸다. 그 한도가 쉰 시간에 걸리는지 전체 시간에 걸리는지. N-25, N-35와 함께
//                받는다.
//   B   같은 앱의 화면(/login)을 Chromium으로 열고 그 안에서 받는다.
//     B-link     내려받기 링크(`<a download>`)로 100만 줄을 받는다. 저장된 파일의 줄과 걸린 시간, Chromium 프로세스들의
//                메모리를 더한 값의 가장 큰 값.
//     B-csv      같은 링크로 CSV를 받는다.
//     B-cut      같은 링크로 받다가 절반에서 끊긴다. 브라우저가 실패로 표시하는지.
//     B-refused  링크가 부른 경로가 401과 Problem Details로 답한다. 브라우저가 그 답을 파일로 저장하는지.
//     B-fetch    fetch로 받으며 줄을 세고, 다 받으면 Blob으로 묶어 파일로 저장한다. B-link와 견주는 다른 길이다.
//
// 프록시(nginx)는 길에 없다. 100MiB 내려받기가 프록시와 중계를 지나는 것은 admin 프로브 `admin_port_relay`의 D 회차가 쟀다.
// 줄의 길이(671바이트)와 줄 수는 프로브 `chosen-indexes`의 7절에서 100만 줄이 671MB였던 것에서 왔다.
//
// 실행: 저장소 루트에서 `pnpm -C web install` 뒤에
//   node .scratch/change-log/probes/export-relay/relay.mjs > .scratch/change-log/probes/export-relay/run_out.txt
// 리눅스에서만 돈다(메모리를 /proc에서 읽는다). Chromium이 다른 자리에 있으면 `PROBE_CHROMIUM`에 실행 파일의 경로를 준다.
// `PROBE_LINES`로 줄 수를 줄여 먼저 돌려 볼 수 있다.

import { spawn, spawnSync } from "node:child_process";
import { randomUUID } from "node:crypto";
import { createReadStream, mkdtempSync, readdirSync, readFileSync, rmSync } from "node:fs";
import { createServer, request as httpRequest } from "node:http";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { createGunzip } from "node:zlib";

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = join(HERE, "..", "..", "..", "..");
const APP = join(ROOT, "web", "apps", "admin");
const requireFromApp = createRequire(join(APP, "package.json"));
const requireFromWeb = createRequire(join(ROOT, "web", "package.json"));
const NEXT_BIN = requireFromApp.resolve("next/dist/bin/next");
const NEXT_VERSION = requireFromApp("next/package.json").version;
const { chromium } = requireFromWeb("playwright");

const STUB_PORT = 18210;
const APP_PORT = 13210;
const LINES = Number(process.env.PROBE_LINES ?? 1_000_000);
const LINE_BYTES = 671;
const LINES_PER_CHUNK = 1000;
const EXPORT_PATH = "/api/v1/admin/audit-events/export";
const COUNT_HEADER = "x-record-count";

const say = (line = "") => process.stdout.write(`${line}\n`);
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const seconds = (since) => ((Date.now() - since) / 1000).toFixed(1);
const mb = (bytes) => Math.round(bytes / 1e6);
const count = (value) => value.toLocaleString("en");

/** 길이가 `LINE_BYTES`인 줄 하나. 번호 여섯이 줄마다 달라 같은 줄을 되풀이할 때보다 덜 압축된다. */
function makeLine() {
  const ids = Array.from({ length: 6 }, () => randomUUID());
  const body = JSON.stringify({ format_version: 1, ids, words: "출장비 정산 기준 " });
  return `${body}${"가".repeat(Math.floor((LINE_BYTES - 1 - Buffer.byteLength(body)) / 3))}`;
}

/** 줄 1,000개의 묶음. 마지막 줄바꿈까지 한 줄이 꼭 `LINE_BYTES`가 되게 빈칸을 채운다. */
function makeChunk() {
  const lines = Array.from({ length: LINES_PER_CHUNK }, () => {
    const line = makeLine();
    return `${line}${" ".repeat(LINE_BYTES - 1 - Buffer.byteLength(line))}\n`;
  });
  return Buffer.from(lines.join(""));
}

// 묶음 여덟을 미리 만들어 돌려 가며 보낸다(보내는 동안 줄을 만드는 시간이 섞이지 않게).
const CHUNKS = Array.from({ length: 8 }, makeChunk);

/** 받는 쪽이 따라올 때까지 기다린다. */
function drained(res) {
  return new Promise((resolve) => {
    const resume = () => {
      res.off("drain", resume);
      res.off("close", resume);
      resolve();
    };
    res.on("drain", resume);
    res.on("close", resume);
  });
}

/** 줄을 1,000개씩 흘려보내는 서버 대역. `stop`이 `break`면 절반에서 끊고, 숫자면 절반에서 그 초만큼 쉰다. `spread`는
 * 그 초에 걸쳐 고르게 나눠 보내라는 말이다. */
function stub() {
  const server = createServer(async (req, res) => {
    const asked = new URL(req.url, "http://stub").searchParams;
    const stop = asked.get("stop");
    const csv = asked.get("format") === "csv";
    const spread = Number(asked.get("spread") ?? 0) * 1000;
    if (stop === "refuse") {
      res.writeHead(401, { "content-type": "application/problem+json" });
      res.end(JSON.stringify({ code: "unauthenticated" }));
      return;
    }
    res.writeHead(200, {
      "content-type": csv ? "text/csv; charset=utf-8" : "application/x-ndjson",
      "content-disposition": `attachment; filename="audit.${csv ? "csv" : "jsonl"}"`,
      "cache-control": "private, no-store",
      [COUNT_HEADER]: String(LINES),
    });
    const chunks = LINES / LINES_PER_CHUNK;
    for (let index = 0; index < chunks && !res.destroyed; index += 1) {
      if (index === Math.floor(chunks / 2) && stop === "break") {
        await sleep(200);
        res.socket.destroy();
        return;
      }
      if (index === Math.floor(chunks / 2) && stop !== null) await sleep(Number(stop) * 1000);
      if (spread > 0) await sleep(spread / chunks);
      if (!res.write(CHUNKS[index % CHUNKS.length]) && !res.destroyed) await drained(res);
    }
    res.end();
  });
  return new Promise((resolve) => {
    server.listen(STUB_PORT, "127.0.0.1", () => resolve(server));
  });
}

/** `/proc`에서 뿌리 프로세스들과 그 자식들의 메모리(`VmRSS`)를 더한다. */
function residentBytes(roots) {
  const parents = new Map();
  const resident = new Map();
  for (const name of readdirSync("/proc")) {
    if (!/^\d+$/.test(name)) continue;
    try {
      const status = readFileSync(`/proc/${name}/status`, "utf8");
      parents.set(Number(name), Number(/^PPid:\s+(\d+)/m.exec(status)?.[1] ?? 0));
      resident.set(Number(name), Number(/^VmRSS:\s+(\d+)/m.exec(status)?.[1] ?? 0) * 1024);
    } catch {
      // 읽는 사이에 끝난 프로세스다.
    }
  }
  const belongs = (pid) => roots(pid, parents) || (parents.has(pid) && pid > 1 && belongs(parents.get(pid)));
  return [...resident].reduce((sum, [pid, bytes]) => (belongs(pid) ? sum + bytes : sum), 0);
}

/** 일을 하는 동안 0.2초마다 메모리를 재어 가장 큰 값을 함께 낸다. */
async function watching(roots, work) {
  let peak = residentBytes(roots);
  const before = peak;
  const timer = setInterval(() => {
    peak = Math.max(peak, residentBytes(roots));
  }, 200);
  try {
    const result = await work();
    return { result, memory: `받기 전 ${mb(before)}MB, 받는 동안 가장 큰 값 ${mb(peak)}MB` };
  } finally {
    clearInterval(timer);
  }
}

function countLines(buffer) {
  let lines = 0;
  for (let at = buffer.indexOf(10); at !== -1; at = buffer.indexOf(10, at + 1)) lines += 1;
  return lines;
}

function receive(query) {
  const startedAt = Date.now();
  return new Promise((resolve) => {
    let lines = 0;
    let bytes = 0;
    let wire = 0;
    let packing = "";
    let settled = false;
    const finish = (outcome) => {
      if (settled) return;
      settled = true;
      resolve({ outcome, lines, bytes, wire, packing, took: seconds(startedAt) });
    };
    const options = {
      host: "127.0.0.1",
      port: APP_PORT,
      path: `${EXPORT_PATH}${query}`,
      headers: { "accept-encoding": "gzip" },
    };
    const req = httpRequest(options, (res) => {
      packing = res.headers["content-encoding"] ?? "";
      const plain = packing === "gzip" ? res.pipe(createGunzip()) : res;
      res.on("data", (chunk) => (wire += chunk.length));
      plain.on("data", (chunk) => {
        lines += countLines(chunk);
        bytes += chunk.length;
      });
      plain.on("end", () => finish(`정상 끝(상태 ${res.statusCode}, 줄 수 머리 ${res.headers[COUNT_HEADER]})`));
      plain.on("error", (error) => finish(`오류 ${error.code ?? error.message}`));
      res.on("error", (error) => finish(`오류 ${error.code ?? error.message}`));
      res.on("aborted", () => finish("받다가 끊겼다"));
    });
    req.on("error", (error) => finish(`오류 ${error.code ?? error.message}`));
    req.end();
  });
}

function sayReceived(label, result) {
  say(`== ${label}`);
  say(`  결과: ${result.outcome}`);
  say(`  받은 줄 ${count(result.lines)}, ${mb(result.bytes)}MB, 걸린 시간 ${result.took}초`);
  if (result.packing !== "") say(`  중계가 ${result.packing}으로 압축했다. 오간 크기 ${mb(result.wire)}MB`);
}

async function nodeRounds(nextPid) {
  const full = await watching(
    (pid) => pid === nextPid,
    () => receive(""),
  );
  sayReceived("N-full: JSON Lines를 쉬지 않고 받는다", full.result);
  say(`  Next 프로세스의 메모리: ${full.memory}`);
  const csv = await watching(
    (pid) => pid === nextPid,
    () => receive("?format=csv"),
  );
  sayReceived("N-csv: CSV를 쉬지 않고 받는다", csv.result);
  say(`  Next 프로세스의 메모리: ${csv.memory}`);
  sayReceived("N-break: 절반을 보낸 뒤 서버 자리가 끊는다", await receive("?stop=break"));
  const slow = await Promise.all([receive("?stop=25"), receive("?stop=35"), receive("?spread=45")]);
  sayReceived("N-25: 절반을 보낸 뒤 25초를 쉰다(셋을 함께)", slow[0]);
  sayReceived("N-35: 절반을 보낸 뒤 35초를 쉰다(셋을 함께)", slow[1]);
  sayReceived("N-45: 45초에 걸쳐 고르게 나눠 보낸다(셋을 함께)", slow[2]);
}

/** 화면 안에서 도는 코드. 내려받기 링크를 만들어 누른다. */
function pressLink(url) {
  const link = document.createElement("a");
  link.href = url;
  link.download = "audit.jsonl";
  link.click();
}

/** 화면 안에서 도는 코드. 흘려받으며 줄을 세고, 머리에 적힌 줄 수와 같을 때만 저장한다. */
async function fetchAndSave({ url, header }) {
  let lines = 0;
  const response = await fetch(url);
  const expected = Number(response.headers.get(header));
  const reader = response.body.getReader();
  const parts = [];
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    for (let at = value.indexOf(10); at !== -1; at = value.indexOf(10, at + 1)) lines += 1;
    parts.push(value);
  }
  if (lines !== expected) throw new Error(`줄 수가 다르다(${expected}, ${lines})`);
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob(parts));
  link.download = "audit.jsonl";
  link.click();
}

function linesOfFile(path) {
  return new Promise((resolve, reject) => {
    let lines = 0;
    createReadStream(path)
      .on("data", (chunk) => (lines += countLines(chunk)))
      .on("end", () => resolve(lines))
      .on("error", reject);
  });
}

/** 화면에서 `start`를 돌려 생긴 내려받기가 끝나기를 기다린다. */
async function downloaded(page, start) {
  const startedAt = Date.now();
  const [download] = await Promise.all([page.waitForEvent("download", { timeout: 120_000 }), start()]);
  const failure = await download.failure();
  if (failure !== null) return { text: `브라우저가 적은 실패 ${failure}, ${seconds(startedAt)}초` };
  const took = seconds(startedAt);
  return { text: `실패 없음, 저장된 파일의 줄 ${count(await linesOfFile(await download.path()))}, ${took}초` };
}

async function browserRounds(nextPid) {
  const executablePath = process.env.PROBE_CHROMIUM;
  const browser = await chromium.launch(executablePath === undefined ? {} : { executablePath });
  // 이 스크립트의 자식은 Next와 Chromium 둘뿐이다.
  const chromiumOnly = (pid, parents) => pid !== nextPid && parents.get(pid) === process.pid;
  try {
    const page = await browser.newPage({ acceptDownloads: true });
    await page.goto(`http://127.0.0.1:${APP_PORT}/login`);
    say(`== B: Chromium ${browser.version()}`);
    const linked = await watching(chromiumOnly, () => downloaded(page, () => page.evaluate(pressLink, EXPORT_PATH)));
    say(`  B-link(링크로 받기): ${linked.result.text}`);
    say(`    Chromium 프로세스들의 메모리: ${linked.memory}`);
    const csv = await downloaded(page, () => page.evaluate(pressLink, `${EXPORT_PATH}?format=csv`));
    say(`  B-csv(링크로 CSV를 받기): ${csv.text}`);
    const cut = await downloaded(page, () => page.evaluate(pressLink, `${EXPORT_PATH}?stop=break`));
    say(`  B-cut(링크로 받다가 절반에서 끊김): ${cut.text}`);
    const refused = await downloaded(page, () => page.evaluate(pressLink, `${EXPORT_PATH}?stop=refuse`));
    say(`  B-refused(링크가 부른 경로가 401): ${refused.text}`);
    const fetched = await watching(chromiumOnly, () =>
      downloaded(page, () => page.evaluate(fetchAndSave, { url: EXPORT_PATH, header: COUNT_HEADER })),
    );
    say(`  B-fetch(fetch로 받아 Blob으로 저장): ${fetched.result.text}`);
    say(`    Chromium 프로세스들의 메모리: ${fetched.memory}`);
  } finally {
    await browser.close();
  }
}

async function waitUntilUp() {
  const deadline = Date.now() + 60_000;
  while (Date.now() < deadline) {
    try {
      await fetch(`http://127.0.0.1:${APP_PORT}/login`);
      return;
    } catch {
      await sleep(300);
    }
  }
  throw new Error("관리자 페이지가 60초 안에 뜨지 않았다");
}

say(`Node ${process.version}, Next ${NEXT_VERSION}, 측정 시작 ${new Date().toISOString()}`);
say(`줄 ${count(LINES)}개, 한 줄 ${CHUNKS[0].length / LINES_PER_CHUNK}바이트, 1,000줄씩 흘려보낸다`);

const env = { ...process.env, RAG_SERVER_URL: `http://127.0.0.1:${STUB_PORT}` };
const build = spawnSync(process.execPath, [NEXT_BIN, "build"], { cwd: APP, env, encoding: "utf8", timeout: 600_000 });
say(`next build 종료 코드 ${build.status}`);
if (build.status !== 0) {
  say(build.stdout);
  say(build.stderr);
  process.exit(1);
}

const server = await stub();
const scratch = mkdtempSync(join(tmpdir(), "export-relay-"));
const next = spawn(process.execPath, [NEXT_BIN, "start", "--hostname", "127.0.0.1", "--port", String(APP_PORT)], {
  cwd: APP,
  env: { ...env, TMPDIR: scratch },
  stdio: "ignore",
});
try {
  await waitUntilUp();
  await nodeRounds(next.pid);
  await browserRounds(next.pid);
} finally {
  next.kill("SIGTERM");
  server.close();
  rmSync(scratch, { recursive: true, force: true });
}
