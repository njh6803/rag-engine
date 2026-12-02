// 올리기 본문 한도 프로브(admin 15). 관리자 페이지 앱(web/apps/admin)을 한 번 `next build` 하고, `RAG_MAX_UPLOAD_MB` 만 달리해
// `next start` 를 세 번 띄워(미설정, 2, 5) 같은 크기의 올리기가 중계를 지나 서버 자리에 몇 바이트 닿는지 잰다. 티켓 15의 셋째
// 항목("같은 앱을 환경 변수만 달리해 띄워 한도가 바뀌는 것을 시험이나 손으로 보고 적는다")이다.
//
// 한도는 `next.config.ts` 의 `experimental.proxyClientMaxBodySize` 에 `RAG_MAX_UPLOAD_MB + 1MiB` 로 둔다(기본 100MB 면 101MiB).
// 빌드는 환경 변수 없이 한 번만 한다. 그래서 값이 지을 때 굳는지 띄울 때 읽는지가 이 비교로 드러난다. 띄울 때 읽으면 세 번의
// 한도가 달라지고, 지을 때 굳으면 세 번이 모두 같다.
//
// 서버 자리에는 받은 본문의 길이를 세는 Node 대역을 세운다. 중계가 한도를 넘는 본문을 어떻게 다루는지(끊는지, 한도에서
// 자르고 넘기는지)는 서버 자리가 받은 바이트로 본다. 이 저장소의 서버 코드가 어떻게 판정하는지는 잰 것이 아니다. 브라우저와
// 프록시(nginx)는 길에 없다.
//
// 측정은 Windows 개발 PC 에서 한다. 프로세스를 끝낼 때 `taskkill` 을 쓰므로 Windows 전용이다.
// 실행: node .scratch/admin/probes/upload_limit/limit.mjs > .scratch/admin/probes/upload_limit/run_out.txt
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
const NEXT_VERSION = requireFromApp("next/package.json").version;

const STUB_PORT = 18120;
const APP_PORT = 13120;
const SERVER_URL_ENV = "RAG_SERVER_URL";
const LIMIT_ENV = "RAG_MAX_UPLOAD_MB";
const UPLOAD_PATH = "/api/v1/ingest/documents";
const MIB = 1024 * 1024;

const say = (line = "") => process.stdout.write(`${line}\n`);
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

/** 올리기 요청의 본문을 세고 다 받은 뒤에 202 로 답하는 서버 대역. 요청마다 받은 바이트를 쌓는다. */
function stub() {
  const seen = [];
  const server = createServer((req, res) => {
    const entry = { bytes: 0, finished: false };
    seen.push(entry);
    req.on("data", (chunk) => {
      entry.bytes += chunk.length;
    });
    req.on("end", () => {
      entry.finished = true;
      res.statusCode = 202;
      res.setHeader("content-type", "application/json");
      res.end(JSON.stringify({ received: entry.bytes }));
    });
  });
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

/** multipart 올리기 하나를 한꺼번에 보낸다. 본문 전체가 `totalBytes` 다. */
function upload(totalBytes) {
  const boundary = "----probe-upload-limit";
  const head = Buffer.from(
    `--${boundary}\r\nContent-Disposition: form-data; name="source"\r\n\r\nupload\r\n` +
      `--${boundary}\r\nContent-Disposition: form-data; name="key"\r\n\r\nbig.pdf\r\n` +
      `--${boundary}\r\nContent-Disposition: form-data; name="file"; filename="big.pdf"\r\n` +
      `Content-Type: application/pdf\r\n\r\n`,
  );
  const tail = Buffer.from(`\r\n--${boundary}--\r\n`);
  const body = Buffer.concat([head, Buffer.alloc(totalBytes - head.length - tail.length, 0x41), tail]);

  return new Promise((resolve) => {
    let settled = false;
    const finish = (outcome) => {
      if (!settled) {
        settled = true;
        resolve(outcome);
      }
    };
    const req = httpRequest(
      {
        host: "127.0.0.1",
        port: APP_PORT,
        path: UPLOAD_PATH,
        method: "POST",
        headers: {
          "content-type": `multipart/form-data; boundary=${boundary}`,
          "content-length": String(body.length),
        },
      },
      (res) => {
        const chunks = [];
        res.on("data", (chunk) => chunks.push(chunk));
        res.on("end", () => finish(`응답 ${res.statusCode} ${Buffer.concat(chunks).toString("utf8").slice(0, 60)}`));
        res.on("error", (error) => finish(`응답을 읽다 오류 ${error.code ?? error.message}`));
      },
    );
    req.on("error", (error) => finish(`끊김 ${error.code ?? error.message}`));
    req.on("close", () => finish("연결이 닫혔다"));
    req.end(body);
  });
}

say(`Node ${process.version}, Next ${NEXT_VERSION}, 측정 시작 ${new Date().toISOString()}`);
say();

const { seen, server } = await stub();

const buildEnv = { ...process.env, [SERVER_URL_ENV]: `http://127.0.0.1:${STUB_PORT}` };
delete buildEnv[LIMIT_ENV];
const build = spawnSync(process.execPath, [NEXT_BIN, "build"], { cwd: APP, env: buildEnv, encoding: "utf8", timeout: 300_000 });
say(`next build 종료 코드 ${build.status} (${LIMIT_ENV} 없이 지었다)`);
if (build.status !== 0) {
  say(build.stdout);
  say(build.stderr);
  process.exit(1);
}
say();

/** 이 값으로 `next start` 를 띄워 크기마다 올리기를 보낸다. `limitMb` 가 undefined 면 환경 변수를 두지 않는다. */
async function round(limitMb, sizesMib) {
  const env = { ...buildEnv };
  if (limitMb !== undefined) env[LIMIT_ENV] = String(limitMb);
  const child = spawn(process.execPath, [NEXT_BIN, "start", "--hostname", "127.0.0.1", "--port", String(APP_PORT)], {
    cwd: APP,
    env,
    stdio: "ignore",
  });
  try {
    await waitUntilUp(APP_PORT);
    const expected = limitMb === undefined ? 101 : limitMb + 1;
    say(`== ${LIMIT_ENV}=${limitMb ?? "(없음)"} 로 띄웠다. 기대하는 중계 한도 ${expected}MiB`);
    for (const size of sizesMib) {
      const before = seen.length;
      const outcome = await upload(Math.round(size * MIB));
      await sleep(300);
      const entry = seen[before];
      const reached = entry === undefined ? "닿지 않았다" : `${entry.bytes} 바이트(${(entry.bytes / MIB).toFixed(2)}MiB), 다 받았다 ${entry.finished ? "예" : "아니오"}`;
      say(`보낸 본문 ${Math.round(size * MIB)} 바이트(${size}MiB): ${outcome}. 서버 자리가 받은 것: ${reached}`);
    }
    say();
  } finally {
    stopTree(child);
    await sleep(1500);
  }
}

try {
  // 기본 10MiB 와 101MiB 를 가르는 11MiB, 한도에 가까운 100MiB 와 넘는 102MiB.
  await round(undefined, [1, 11, 100, 102]);
  // 2MB 로 두면 한도 3MiB.
  await round(2, [1, 2.5, 4]);
  // 5MB 로 두면 한도 6MiB.
  await round(5, [4, 5.5, 7]);
} finally {
  server.close();
}
