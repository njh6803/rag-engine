// 느린 올리기 프로브(admin 15). 관리자 페이지 앱(web/apps/admin)을 `next build` 와 `next start` 로 띄우고,
// 중계를 지나 서버 자리에 닿는 파일 올리기를 아주 느리게 보내 끊기는지 잰다. 명세 "큰 파일 올리기와 중계의 30초
// 한도"가 티켓 15에 넘긴 물음 둘이다.
//
//   T30   본문을 보내는 데 30초를 넘기는 올리기(약 48초). 중계의 `experimental.proxyTimeout`(30초)이 본문을 보내는
//         동안에도 걸리는지.
//   T300  본문을 보내는 데 300초를 넘기는 올리기(약 384초). `next start` 의 Node http 서버가 요청 하나를 다 받는
//         데 거는 한도(`requestTimeout` 300초)가 그대로인지.
//   C     대조. 같은 길로 1MiB 를 빨리 보낸다. 이 길이 열려 있다는 것을 보이는 회차다.
//   P300  T300 이 끊기고 사용자가 "관리자 페이지 이미지에서 Node 한도를 푼다"를 골라, 그 길이 `next start` 에서 듣는지 본다.
//         Next 를 `NODE_OPTIONS=--require=lift_request_timeout.cjs` 로 다시 띄워 T300 과 같은 올리기를 보낸다.
//
// 서버 자리의 대역도 Node http 서버라 자기 `requestTimeout`(300초)을 가진다. 그대로 두면 T300 의 408 이 Next 때문인지
// 대역 때문인지 가릴 수 없어서(첫 실행이 그랬다), 대역은 `requestTimeout = 0` 으로 풀어 두고 잰다. 그러면 T300 의 끊김과
// P300 의 통과는 Next 쪽 한도만의 차이다. 결과는 run_out.txt: C 202, T30 202(48.9초), T300 408(309.9초, 4079903바이트에서
// 끊김), P300 202(397.6초, 5242880바이트를 다 받음).
//
// 보내는 파일은 5MiB 로 중계의 본문 한도(`experimental.proxyClientMaxBodySize` 의 기본 10MiB) 안이다. 한도를 더하는
// 변경은 이 프로브 뒤에 한다(그 뒤의 트리에서는 한도가 101MiB 이고 5MiB 는 두 한도 모두의 안이다). 시간이 문제이고 크기가
// 아니므로 느리게 보내는 쪽을 조절했다(한 조각씩 보내고 쉰다).
// 서버 자리에는 받은 본문의 길이를 세고 다 받은 뒤에 202 로 답하는 Node 대역을 세웠다. 이 저장소의 서버 코드가
// 어떻게 판정하는지는 잰 것이 아니다. 브라우저를 쓰지 않고 Node 의 http 요청으로 Next 에 바로 보낸다. 프록시(nginx)와
// 브라우저는 길에 없다(프록시와 브라우저가 느린 본문을 끊는지는 이 프로브가 잰 것이 아니다).
//
// 회차마다 적는 것: 보낸 바이트, 보내는 데 걸린 초, 응답의 상태(또는 끊긴 오류의 이름), 응답까지 걸린 초, 서버 자리가
// 받은 바이트와 받기를 마쳤는지, 서버 자리가 첫 바이트를 받은 때와 마지막을 받은 때(요청을 보내기 시작한 때부터 센
// 초). 마지막 둘은 중계가 본문을 다 받은 뒤에 서버로 넘기는지(버퍼) 흘려 넘기는지를 가른다.
//
// 측정은 Windows 개발 PC 에서 한다. 프로세스를 끝낼 때 `taskkill` 을 쓰므로 Windows 전용이다.
// 실행: node .scratch/admin/probes/slow_upload/relay.mjs > .scratch/admin/probes/slow_upload/run_out.txt
// (저장소 루트에서. 먼저 `pnpm -C web install` 로 의존성이 깔려 있어야 한다. 네 회차가 보내는 시간만 더해도 756.4초(약
// 12.6분)다. 출력의 보낸 초가 C 0.0, T30 48.9, T300 309.9, P300 397.6 이다(T300 은 408 로 끊긴 때까지의 초다). `next build` 와 서버를 띄우고 끄는 시간이
// 더 들고, 한 번 도는 데 걸리는 전체 시간은 재지 않았다.)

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
const NEXT_VERSION = requireFromApp("next/package.json").version;

const STUB_PORT = 18110;
const APP_PORT = 13110;
const SERVER_URL_ENV = "RAG_SERVER_URL";
const UPLOAD_PATH = "/api/v1/ingest/documents";
const MIB = 1024 * 1024;

function say(line = "") {
  process.stdout.write(`${line}\n`);
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

/** 올리기 요청의 본문을 세고 다 받은 뒤에 202 로 답하는 서버 대역. 요청마다 기록을 쌓는다. */
function stub() {
  const seen = [];
  const server = createServer((req, res) => {
    const entry = { bytes: 0, first: null, last: null, finished: false, closedEarly: false, startedAt: Date.now() };
    seen.push(entry);
    req.on("data", (chunk) => {
      entry.bytes += chunk.length;
      entry.first ??= Date.now();
      entry.last = Date.now();
    });
    req.on("end", () => {
      entry.finished = true;
      res.statusCode = 202;
      res.setHeader("content-type", "application/json");
      res.end(JSON.stringify({ received: entry.bytes }));
    });
    req.on("close", () => {
      if (!entry.finished) entry.closedEarly = true;
    });
  });
  // 대역도 Node http 서버라 요청 하나를 다 받는 데 300초 한도(`requestTimeout` 기본값)가 있다. 풀지 않으면 본문이 300초를
  // 넘게 흐를 때 끊기는 곳이 Next 인지 대역인지 가를 수 없다(이 프로브의 첫 실행이 그랬다). 대역의 한도는 0 으로 푼다.
  server.requestTimeout = 0;
  return new Promise((resolve) => {
    server.listen(STUB_PORT, "127.0.0.1", () => resolve({ seen, server }));
  });
}

function ping(port) {
  return new Promise((resolve, reject) => {
    const req = httpRequest({ host: "127.0.0.1", port, path: "/", method: "GET" }, (res) => {
      res.resume();
      res.on("end", () => resolve(res.statusCode));
    });
    req.on("error", reject);
    req.end();
  });
}

async function waitUntilUp(port) {
  const deadline = Date.now() + 60_000;
  while (Date.now() < deadline) {
    try {
      await ping(port);
      return;
    } catch {
      await sleep(300);
    }
  }
  throw new Error(`포트 ${port} 가 60초 안에 뜨지 않았다`);
}

function stopTree(child) {
  if (child.pid === undefined) return;
  spawnSync("taskkill", ["/T", "/F", "/PID", String(child.pid)], { stdio: "ignore" });
}

/**
 * multipart 올리기 하나를 보낸다. 본문 전체 길이를 미리 알려(Content-Length) 보내고, `chunkBytes` 만큼 쓴 뒤
 * `pauseMs` 쉬기를 되풀이한다. 응답이나 끊김이 먼저 오면 보내기를 멈춘다.
 */
function upload({ totalBytes, chunkBytes, pauseMs }) {
  const boundary = "----probe-slow-upload";
  const head = Buffer.from(
    `--${boundary}\r\nContent-Disposition: form-data; name="source"\r\n\r\nupload\r\n` +
      `--${boundary}\r\nContent-Disposition: form-data; name="key"\r\n\r\nslow.pdf\r\n` +
      `--${boundary}\r\nContent-Disposition: form-data; name="file"; filename="slow.pdf"\r\n` +
      `Content-Type: application/pdf\r\n\r\n`,
  );
  const tail = Buffer.from(`\r\n--${boundary}--\r\n`);
  const fileBytes = totalBytes - head.length - tail.length;
  const startedAt = Date.now();
  const elapsed = () => ((Date.now() - startedAt) / 1000).toFixed(1);

  return new Promise((resolve) => {
    let sent = 0;
    let sendDoneAt = null;
    let settled = false;
    const finish = (outcome) => {
      if (settled) return;
      settled = true;
      resolve({ ...outcome, sent, sendSeconds: sendDoneAt ?? elapsed(), totalSeconds: elapsed(), startedAt });
    };
    const req = httpRequest(
      {
        host: "127.0.0.1",
        port: APP_PORT,
        path: UPLOAD_PATH,
        method: "POST",
        headers: {
          "content-type": `multipart/form-data; boundary=${boundary}`,
          "content-length": String(totalBytes),
        },
      },
      (res) => {
        const chunks = [];
        res.on("data", (chunk) => chunks.push(chunk));
        res.on("end", () => finish({ outcome: `응답 ${res.statusCode}`, body: Buffer.concat(chunks).toString("utf8").slice(0, 80) }));
        res.on("error", (error) => finish({ outcome: `응답을 읽다 오류 ${error.code ?? error.message}` }));
      },
    );
    req.on("error", (error) => finish({ outcome: `끊김 ${error.code ?? error.message}` }));
    req.on("close", () => finish({ outcome: "연결이 닫혔다" }));

    (async () => {
      req.write(head);
      sent += head.length;
      let remaining = fileBytes;
      const filler = Buffer.alloc(chunkBytes, 0x41);
      while (remaining > 0 && !settled) {
        const size = Math.min(chunkBytes, remaining);
        req.write(size === chunkBytes ? filler : filler.subarray(0, size));
        sent += size;
        remaining -= size;
        if (pauseMs > 0) await sleep(pauseMs);
      }
      if (!settled) {
        req.write(tail);
        sent += tail.length;
        req.end();
        sendDoneAt = elapsed();
      }
    })().catch((error) => finish({ outcome: `보내다 오류 ${error.code ?? error.message}` }));
  });
}

function report(label, plan, result, entry) {
  const at = (t) => (t === null || t === undefined ? "-" : ((t - result.startedAt) / 1000).toFixed(1));
  say(`== ${label}`);
  say(`계획: 본문 ${plan.totalBytes} 바이트, 조각 ${plan.chunkBytes} 바이트, 조각 사이 ${plan.pauseMs}ms 쉼`);
  say(`보낸 바이트 ${result.sent}, 보내기를 마친 때 ${result.sendSeconds}초`);
  say(`결과: ${result.outcome}${result.body ? ` ${result.body}` : ""}, 요청을 보내기 시작해 ${result.totalSeconds}초 뒤`);
  if (entry === undefined) {
    say("서버 자리: 요청이 닿지 않았다");
  } else {
    say(
      `서버 자리: 받은 바이트 ${entry.bytes}, 다 받았다 ${entry.finished ? "예" : "아니오"}, ` +
        `중간에 닫혔다 ${entry.closedEarly ? "예" : "아니오"}, 첫 바이트 ${at(entry.first)}초, 마지막 바이트 ${at(entry.last)}초`,
    );
  }
  say();
}

say(`Node ${process.version}, Next ${NEXT_VERSION}, 측정 시작 ${new Date().toISOString()}`);
say();

const { seen, server } = await stub();

const build = spawnSync(process.execPath, [NEXT_BIN, "build"], {
  cwd: APP,
  env: { ...process.env, [SERVER_URL_ENV]: `http://127.0.0.1:${STUB_PORT}` },
  encoding: "utf8",
  timeout: 300_000,
});
say(`next build 종료 코드 ${build.status}`);
if (build.status !== 0) {
  say(build.stdout);
  say(build.stderr);
  process.exit(1);
}

const PRELOAD = join(HERE, "lift_request_timeout.cjs").replaceAll("\\", "/");

/** `next start` 를 띄우고 뜰 때까지 기다린다. `nodeOptions` 는 그 프로세스의 `NODE_OPTIONS` 다. */
async function startNext(nodeOptions) {
  const env = { ...process.env, [SERVER_URL_ENV]: `http://127.0.0.1:${STUB_PORT}` };
  if (nodeOptions === undefined) {
    delete env.NODE_OPTIONS;
  } else {
    env.NODE_OPTIONS = nodeOptions;
  }
  const child = spawn(process.execPath, [NEXT_BIN, "start", "--hostname", "127.0.0.1", "--port", String(APP_PORT)], {
    cwd: APP,
    env,
    stdio: "ignore",
  });
  await waitUntilUp(APP_PORT);
  return child;
}

async function runRounds(rounds) {
  for (const { label, plan } of rounds) {
    const before = seen.length;
    const result = await upload(plan);
    await sleep(500);
    report(label, plan, result, seen[before]);
  }
}

const PLAN_30 = { totalBytes: 5 * MIB, chunkBytes: 65536, pauseMs: 600 };
const PLAN_300 = { totalBytes: 5 * MIB, chunkBytes: 4096, pauseMs: 300 };

let next = null;
try {
  next = await startNext(undefined);
  say("next start 가 떴다(NODE_OPTIONS 없음)");
  say();
  await runRounds([
    { label: "C 대조: 1MiB 를 쉬지 않고 보낸다", plan: { totalBytes: 1 * MIB, chunkBytes: 65536, pauseMs: 0 } },
    { label: "T30 보내는 데 30초를 넘기는 올리기: 5MiB 를 64KiB 씩 0.6초마다", plan: PLAN_30 },
    { label: "T300 보내는 데 300초를 넘기는 올리기: 5MiB 를 4KiB 씩 0.3초마다", plan: PLAN_300 },
  ]);

  stopTree(next);
  await sleep(2000);
  next = await startNext(`--require=${PRELOAD}`);
  say(`next start 가 떴다(NODE_OPTIONS=--require=lift_request_timeout.cjs)`);
  say();
  await runRounds([
    { label: "P300 요청 한도를 푼 서버로 T300 과 같은 올리기: 5MiB 를 4KiB 씩 0.3초마다", plan: PLAN_300 },
  ]);
} finally {
  if (next !== null) {
    stopTree(next);
  }
  server.close();
}
