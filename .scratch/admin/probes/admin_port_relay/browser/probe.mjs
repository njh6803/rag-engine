// admin_port_relay 프로브의 브라우저 회차. compose 네트워크 안의 컨테이너에서 실제 Chromium 으로 프록시에 건다.
// run.py 가 `docker compose run --rm browser` 로 한 번 돌리고, 이 스크립트가 표준 출력에 찍은 JSON 을 그대로 싣는다.
//
// 브라우저가 치는 주소(이름 둘은 compose 의 네트워크 별칭이고 둘 다 프록시 컨테이너로 풀린다)
//   https://admin.test:9443   관리 포트의 후보. 프록시 → 관리자 페이지 자리(Next 중계) → 대역
//   https://admin.test:8443   443 자리의 후보(쿠키를 지운다). 프록시 → 대역
//   https://admin.test:8444   443 자리의 대조(배포의 지금 설정). 프록시 → 대역
//   https://evil.test:9443    같은 주소로 풀리는 다른 이름(DNS rebinding 흉내)
//   https://admin.test:9445   큰 파일 올리기의 후보 "한도 올림". 프록시 → 본문 한도를 올린 관리자 페이지 자리 → 대역
//   https://admin.test:9446   큰 파일 올리기의 후보 "프록시 직행". 수집 API 경로는 프록시 → 대역
// 호스트의 발행 포트를 지나지 않는다. 브라우저가 친 포트는 컨테이너 안의 번호다.
//
// 재는 것
//   W1  로그인 응답의 Set-Cookie 두 줄이 브라우저에 닿아 저장되는 모양
//   W2  같은 출처의 fetch(GET, POST)에 실리는 쿠키와 대역이 받는 Sec-Fetch-Site, Origin, Host, X-Forwarded-*
//   W3  관리 포트에서 받은 쿠키가 같은 이름의 443 자리로 가는 요청에 실리는지, 후보 설정이 그것을 지우는지(대조: 지우지 않는 설정)
//   W4  다른 이름의 페이지가 보낸 요청(같은 출처로 보낸 것, 진짜 이름으로 보낸 것)
//   W5  브라우저가 올리는 100MiB multipart 본문(관리 포트의 rewrites 와 큰 파일 올리기의 후보 셋)과 내려받는 100MiB 응답,
//       Range 요청
//   W6  로그아웃 응답의 지우는 줄
//
// 표지(회차마다 재려는 상황이 실제로 났는지. 없으면 그 회차는 측정이 아니다)
//   - 그 태그의 요청이 대역에 하나만 닿았고, 대역이 받은 X-Probe-Hop 이 그 리스너의 이름이다
//   - Next 를 지나는 길은 Next 의 중계가 붙이는 x-forwarded-host 가 있고 TCP 상대가 그 관리자 페이지 자리의 컨테이너다.
//     443 자리와 프록시 직행의 길은 TCP 상대가 프록시 컨테이너다
//   - 전용 처리기를 지난 요청은 x-probe-relay 가 있고 그 밖의 요청은 없다
//   - 브라우저가 그 요청을 실제로 보냈다(CDP 의 requestWillBeSent)
//   - 쿠키가 실릴 수 있는 상황이었다(요청 직전 저장소에 admin.test 의 쿠키 둘이 있다)
// 미리 적은 기대와 견주지 않는다. 결과만 낸다.

import { createHash } from "node:crypto";
import { lookup } from "node:dns/promises";
import { networkInterfaces } from "node:os";
import { chromium } from "playwright";

const NONCE = process.env.PROBE_NONCE ?? "x";
const A = "https://admin.test:9443";
const API = "https://admin.test:8443";
const API_CONTROL = "https://admin.test:8444";
const E = "https://evil.test:9443";
const BIG = "https://admin.test:9445";
const SPLIT = "https://admin.test:9446";
const LOG = "http://server:8001/log";
// 리스너마다 대역이 보는 TCP 상대. 프록시 직행 리스너는 수집 API 경로만 재므로 상대가 프록시다.
const PEER_OF = {
  admin: "admin",
  admin_no_temp: "admin",
  admin_big: "admin_big",
  admin_split: "proxy",
  api: "proxy",
  api_control: "proxy",
};
const BLOCK = 1024 * 1024;
const BLOCKS = 100;
const SIZE = BLOCK * BLOCKS;
const COOKIES = ["__Host-rag_at", "__Host-rag_rt"];
const SETTLE_MS = 5000;
const BOUNDARY = "----ragprobeboundary";
const HEAD =
  `--${BOUNDARY}\r\nContent-Disposition: form-data; name="file"; filename="probe.pdf"\r\n` +
  "Content-Type: application/pdf\r\n\r\n";
const TAIL =
  `\r\n--${BOUNDARY}\r\nContent-Disposition: form-data; name="key"\r\n\r\nprobe/probe.pdf\r\n--${BOUNDARY}--\r\n`;

const sleep = (ms) => new Promise((done) => setTimeout(done, ms));
const t = (id) => `${id}-${NONCE}`;

function block(index) {
  const out = Buffer.alloc(BLOCK);
  for (let i = 0; i < BLOCK; i += 1) out[i] = i % 256;
  out.writeBigUInt64BE(BigInt(index), 0);
  return out;
}

function content(start, stop) {
  const parts = [];
  let position = start;
  while (position < stop) {
    const index = Math.floor(position / BLOCK);
    const offset = position % BLOCK;
    const take = Math.min(BLOCK - offset, stop - position);
    parts.push(block(index).subarray(offset, offset + take));
    position += take;
  }
  return Buffer.concat(parts);
}

function expectedHashes() {
  const blob = createHash("sha256");
  const multipart = createHash("sha256");
  multipart.update(HEAD);
  for (let index = 0; index < BLOCKS; index += 1) {
    const piece = block(index);
    blob.update(piece);
    multipart.update(piece);
  }
  multipart.update(TAIL);
  return { blob: blob.digest("hex"), multipart: multipart.digest("hex") };
}

class Rounds {
  entries = [];
  async round(label, body) {
    const slot = {
      entry: null,
      mark(measured, result = "") {
        slot.entry = { label, measured, result };
      },
    };
    try {
      await body(slot);
    } catch (error) {
      this.entries.push({ label, measured: false, result: `예외: ${error?.stack ?? error}` });
      return;
    }
    this.entries.push(slot.entry ?? { label, measured: false, result: "표지를 적지 않았다" });
  }
}

async function stubLog() {
  const answer = await fetch(LOG);
  return answer.json();
}

async function entriesOf(tag, method) {
  const deadline = Date.now() + SETTLE_MS;
  for (;;) {
    const found = (await stubLog()).filter((entry) => entry.tag === tag);
    if (found.some((entry) => method === undefined || entry.method === method)) {
      await sleep(300);
      return (await stubLog()).filter((entry) => entry.tag === tag);
    }
    if (Date.now() > deadline) return found;
    await sleep(100);
  }
}

function headerOf(entry, name) {
  if (entry === null || entry === undefined) return null;
  const found = entry.headers.filter(([key]) => key.toLowerCase() === name).map(([, value]) => value);
  return found.length === 0 ? null : found.join(" | ");
}

const topo = {};

function chainProblems(entries, method, hop, handler = false) {
  const matching = entries.filter((entry) => entry.method === method);
  if (matching.length !== 1) return [`대역에 닿은 ${method} 요청이 ${matching.length}개다`];
  const [entry] = matching;
  const problems = [];
  const seen = headerOf(entry, "x-probe-hop");
  if (seen !== hop) problems.push(`X-Probe-Hop 이 ${seen} 이다(기대한 길 ${hop})`);
  const peer = PEER_OF[hop];
  if (peer !== "proxy" && headerOf(entry, "x-forwarded-host") === null) problems.push("x-forwarded-host 가 없다(Next 를 지나지 않았다)");
  if (entry.peer !== topo[peer]) problems.push(`TCP 상대가 ${peer} 컨테이너가 아니다(${entry.peer})`);
  const relay = headerOf(entry, "x-probe-relay");
  if (relay !== (handler ? "handler" : null)) problems.push(`x-probe-relay 가 ${relay} 이다(전용 처리기를 지나는 요청: ${handler})`);
  return problems;
}

const PICKED = [
  "host",
  "x-forwarded-for",
  "x-forwarded-proto",
  "x-forwarded-host",
  "origin",
  "sec-fetch-site",
  "sec-fetch-mode",
  "sec-fetch-dest",
  "cookie",
  "content-type",
  "content-length",
  "transfer-encoding",
  "range",
];

function nameAddress(value) {
  if (value === null || value === undefined) return value;
  let text = String(value);
  for (const [name, address] of Object.entries(topo)) text = text.replaceAll(address, `<${name} 컨테이너>`);
  return text;
}

function picked(entry) {
  if (entry === null || entry === undefined) return null;
  const out = { peer: nameAddress(entry.peer) };
  for (const name of PICKED) out[name] = nameAddress(headerOf(entry, name));
  return out;
}

function newRecorder() {
  const requests = new Map();
  const requestCookies = new Map();
  const responses = new Map();
  // 태그는 경로의 마지막 토막이고, 전용 처리기로 보내는 요청은 질의 `tag` 다.
  const tagOf = (url) => {
    const parsed = URL.parse(url);
    return parsed?.searchParams.get("tag") ?? parsed?.pathname.split("/").filter(Boolean).at(-1) ?? null;
  };
  const find = (tag, method) => {
    for (const [id, request] of requests) {
      if (request.method === method && tagOf(request.url) === tag) return id;
    }
    return null;
  };
  const wait = async (probe) => {
    const deadline = Date.now() + SETTLE_MS;
    for (;;) {
      const found = probe();
      if (found !== null && found !== undefined) return found;
      if (Date.now() > deadline) return null;
      await sleep(50);
    }
  };
  return {
    async attach(context, page) {
      const cdp = await context.newCDPSession(page);
      await cdp.send("Network.enable");
      cdp.on("Network.requestWillBeSent", (event) =>
        requests.set(event.requestId, { url: event.request.url, method: event.request.method }),
      );
      cdp.on("Network.requestWillBeSentExtraInfo", (event) => requestCookies.set(event.requestId, event.associatedCookies));
      cdp.on("Network.responseReceivedExtraInfo", (event) => responses.set(event.requestId, event));
    },
    attempted: (tag, method) => wait(() => (find(tag, method) === null ? null : true)).then((found) => found === true),
    async cookies(tag, method) {
      const associated = await wait(() => {
        const id = find(tag, method);
        return id === null ? null : requestCookies.get(id);
      });
      if (associated === null) return null;
      return {
        sent: associated
          .filter((item) => item.blockedReasons.length === 0)
          .map((item) => `${item.cookie.name}@${item.cookie.domain}`)
          .sort(),
        withheld: associated
          .filter((item) => item.blockedReasons.length > 0)
          .map((item) => `${item.cookie.name}@${item.cookie.domain}: ${[...item.blockedReasons].sort().join(",")}`)
          .sort(),
      };
    },
    async response(tag, method) {
      const event = await wait(() => {
        const id = find(tag, method);
        return id === null ? null : responses.get(id);
      });
      if (event === null) return null;
      const key = Object.keys(event.headers).find((name) => name.toLowerCase() === "set-cookie");
      return {
        setCookie: key === undefined ? [] : event.headers[key].split("\n"),
        blocked: (event.blockedCookies ?? []).map(
          (item) => `${item.cookieLine.split("=")[0]}: ${[...item.blockedReasons].sort().join(",")}`,
        ),
      };
    },
  };
}

function pageFetch(page, url, init) {
  return page.evaluate(
    async ([target, options]) => {
      try {
        const answer = await fetch(target, options);
        return `응답 ${answer.status} type=${answer.type}`;
      } catch (error) {
        return `거부 ${error.name}: ${error.message}`;
      }
    },
    [url, init ?? {}],
  );
}

function jarLines(cookies) {
  return cookies
    .filter((cookie) => COOKIES.includes(cookie.name))
    .map(
      (cookie) =>
        `${cookie.name}=${cookie.value}; domain=${cookie.domain}; path=${cookie.path}; httpOnly=${cookie.httpOnly}; ` +
        `secure=${cookie.secure}; sameSite=${cookie.sameSite}; ` +
        `${cookie.expires === -1 ? "session" : `expires(+${Math.round((cookie.expires - Date.now() / 1000) / 60)}분)`}`,
    )
    .sort();
}

const hasAdminCookies = (cookies) =>
  COOKIES.every((name) => cookies.some((cookie) => cookie.name === name && cookie.domain === "admin.test"));

const rounds = new Rounds();
const facts = {};
const versions = {};
let failure = null;
let browser = null;

try {
  topo.admin = (await lookup("admin", { family: 4 })).address;
  topo.admin_big = (await lookup("admin_big", { family: 4 })).address;
  topo.proxy = (await lookup("proxy", { family: 4 })).address;
  topo.server = (await lookup("server", { family: 4 })).address;
  const own = Object.values(networkInterfaces())
    .flat()
    .find((item) => item?.family === "IPv4" && !item.internal);
  if (own !== undefined) topo.browser = own.address;

  const expected = expectedHashes();
  browser = await chromium.launch();
  versions.chromium = browser.version();
  versions.node = process.version;
  const context = await browser.newContext({ ignoreHTTPSErrors: true });
  const recorder = newRecorder();
  const open = async (url) => {
    const page = await context.newPage();
    await recorder.attach(context, page);
    await page.goto(url, { waitUntil: "load" });
    return page;
  };

  /** 페이지가 요청 하나를 보내고, 대역의 기록과 CDP 의 기록을 맞대 표지를 본다. */
  const send = async ({ page, tag, method, hop, run, needCookies = true, handler = false }) => {
    const problems = [];
    if (needCookies && !hasAdminCookies(await context.cookies())) problems.push("요청 직전 저장소에 admin.test 의 쿠키 둘이 없다");
    const outcome = await run();
    const entries = await entriesOf(tag, method);
    problems.push(...chainProblems(entries, method, hop, handler));
    if (!(await recorder.attempted(tag, method))) problems.push("CDP 에 그 요청이 없다");
    const entry = entries.find((item) => item.method === method) ?? null;
    return {
      problems,
      entry,
      fact: {
        page: new URL(page.url()).origin,
        outcome,
        atServer: picked(entry),
        browserCookies: await recorder.cookies(tag, method),
      },
    };
  };
  const finish = (slot, problems, result) => slot.mark(problems.length === 0, problems.length === 0 ? result : problems.join("; "));
  const brief = (fact) =>
    `Cookie=${fact.atServer?.cookie ?? "없음"} SFS=${fact.atServer?.["sec-fetch-site"]} Origin=${fact.atServer?.origin ?? "없음"}`;

  const pageA = await open(`${A}/`);
  facts.pageTitle = await pageA.title();

  await rounds.round("W1-로그인-쿠키줄", async (slot) => {
    const tag = t("w-login");
    const outcome = await pageFetch(pageA, `/api/v1/auth/login/${tag}`, { method: "POST" });
    const entries = await entriesOf(tag, "POST");
    const problems = chainProblems(entries, "POST", "admin");
    const entry = entries.find((item) => item.method === "POST") ?? null;
    const answer = await recorder.response(tag, "POST");
    if (answer === null) problems.push("CDP 가 그 응답을 적지 않았다");
    const jar = await context.cookies();
    const same = JSON.stringify(answer?.setCookie ?? null) === JSON.stringify(entry?.set_cookie ?? null);
    facts["W1-로그인-쿠키줄"] = {
      outcome,
      atServer: entry?.set_cookie ?? null,
      atBrowser: answer?.setCookie ?? null,
      blocked: answer?.blocked ?? null,
      same,
      jar: jarLines(jar),
    };
    finish(slot, problems, `${same ? "줄마다 같다" : "다르다"}, 거절 ${answer?.blocked?.length ?? "?"}줄, 저장소 ${jarLines(jar).length}개`);
  });

  const sameOrigin = async (name, id, method, init) => {
    await rounds.round(name, async (slot) => {
      const tag = t(id);
      const { problems, fact, entry } = await send({
        page: pageA,
        tag,
        method,
        hop: "admin",
        run: () => pageFetch(pageA, `/api/v1/admin/echo/${tag}`, init),
      });
      fact.xffIsBrowserContainer = headerOf(entry, "x-forwarded-for") === topo.browser;
      facts[name] = fact;
      finish(slot, problems, brief(fact));
    });
  };
  await sameOrigin("W2-같은출처-GET", "w-get", "GET");
  await sameOrigin("W2-같은출처-POST", "w-post", "POST", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name: "probe" }),
  });

  const navigate = async (name, id, base, hop) => {
    await rounds.round(name, async (slot) => {
      const tag = t(id);
      const page = await context.newPage();
      await recorder.attach(context, page);
      const { problems, fact } = await send({
        page,
        tag,
        method: "GET",
        hop,
        run: async () => {
          await page.goto(`${base}/api/v1/admin/echo/${tag}`, { waitUntil: "load" });
          return "주소창 이동";
        },
      });
      facts[name] = fact;
      await page.close();
      finish(slot, problems, `${brief(fact)} 브라우저가 실은 쿠키 ${fact.browserCookies?.sent.length ?? "?"}개`);
    });
  };
  await navigate("W3-443자리-후보-이동", "w-api-nav", API, "api");
  await navigate("W3-443자리-대조-이동", "w-apic-nav", API_CONTROL, "api_control");

  const crossPort = async (name, id, base, hop) => {
    await rounds.round(name, async (slot) => {
      const tag = t(id);
      const { problems, fact } = await send({
        page: pageA,
        tag,
        method: "GET",
        hop,
        run: () => pageFetch(pageA, `${base}/api/v1/admin/echo/${tag}`, { credentials: "include", mode: "no-cors" }),
      });
      facts[name] = fact;
      finish(slot, problems, `${brief(fact)} 브라우저가 실은 쿠키 ${fact.browserCookies?.sent.length ?? "?"}개`);
    });
  };
  await crossPort("W3-443자리-후보-fetch", "w-api-fetch", API, "api");
  await crossPort("W3-443자리-대조-fetch", "w-apic-fetch", API_CONTROL, "api_control");

  const pageE = await open(`${E}/`);
  await rounds.round("W4-다른이름-같은출처-로그인POST", async (slot) => {
    const tag = t("w-evil-login");
    const { problems, fact, entry } = await send({
      page: pageE,
      tag,
      method: "POST",
      hop: "admin",
      run: () => pageFetch(pageE, `/api/v1/auth/login/${tag}`, { method: "POST" }),
    });
    if (new URL(pageE.url()).hostname !== "evil.test") problems.push("페이지가 evil.test 가 아니다");
    const jar = await context.cookies();
    fact.setCookieAtServer = entry?.set_cookie ?? null;
    fact.jar = jarLines(jar);
    facts["W4-다른이름-같은출처-로그인POST"] = fact;
    finish(slot, problems, `${brief(fact)} XFH=${fact.atServer?.["x-forwarded-host"]}`);
  });
  await rounds.round("W4-다른이름에서-진짜이름으로", async (slot) => {
    const tag = t("w-evil-cross");
    const { problems, fact } = await send({
      page: pageE,
      tag,
      method: "GET",
      hop: "admin",
      run: () => pageFetch(pageE, `${A}/api/v1/admin/echo/${tag}`, { credentials: "include", mode: "no-cors" }),
    });
    facts["W4-다른이름에서-진짜이름으로"] = fact;
    finish(slot, problems, `${brief(fact)} 뺀 쿠키 ${fact.browserCookies?.withheld.length ?? "?"}개`);
  });
  await rounds.round("W4-다른이름-뒤-진짜이름", async (slot) => {
    const tag = t("w-admin-after");
    const { problems, fact } = await send({
      page: pageA,
      tag,
      method: "GET",
      hop: "admin",
      run: () => pageFetch(pageA, `/api/v1/admin/echo/${tag}`),
    });
    facts["W4-다른이름-뒤-진짜이름"] = fact;
    finish(slot, problems, brief(fact));
  });

  /** 페이지가 100MiB 의 multipart 본문을 지어 같은 출처의 `path(tag)` 로 올린다. */
  const uploadRound = async (name, id, page, hop, path, handler = false) => {
    await rounds.round(name, async (slot) => {
      const tag = t(id);
      const { problems, fact, entry } = await send({
        page,
        tag,
        method: "POST",
        hop,
        handler,
        run: () =>
          page.evaluate(
            async ([url, head, tail, blocks, blockSize, boundary]) => {
              const base = new Uint8Array(blockSize);
              for (let i = 0; i < blockSize; i += 1) base[i] = i % 256;
              const parts = [head];
              for (let index = 0; index < blocks; index += 1) {
                const piece = base.slice();
                new DataView(piece.buffer).setBigUint64(0, BigInt(index));
                parts.push(piece);
              }
              parts.push(tail);
              const body = new Blob(parts);
              const started = Date.now();
              try {
                const answer = await fetch(url, {
                  method: "POST",
                  body,
                  headers: { "Content-Type": `multipart/form-data; boundary=${boundary}` },
                });
                return { status: answer.status, sentBytes: body.size, ms: Date.now() - started };
              } catch (error) {
                return { status: `거부 ${error.name}: ${error.message}`, sentBytes: body.size, ms: Date.now() - started };
              }
            },
            [path(tag), HEAD, TAIL, BLOCKS, BLOCK, BOUNDARY],
          ),
      });
      const sentBytes = Buffer.byteLength(HEAD) + SIZE + Buffer.byteLength(TAIL);
      fact.request = `POST ${path("<tag>")}`;
      fact.server = {
        bodyBytes: entry?.body_bytes ?? null,
        bodyChunked: entry?.body_chunked ?? null,
        sameBytes: entry?.body_bytes === sentBytes,
        sameHash: entry?.body_sha256 === expected.multipart,
      };
      facts[name] = fact;
      if (fact.outcome?.sentBytes !== sentBytes) problems.push(`브라우저가 지은 본문이 ${fact.outcome?.sentBytes} 바이트다(기대 ${sentBytes})`);
      finish(slot, problems, `상태 ${fact.outcome?.status}, 대역이 받은 ${entry?.body_bytes} 바이트, 해시 ${fact.server.sameHash ? "같다" : "다르다"}`);
    });
  };
  const plainPath = (tag) => `/api/v1/ingest/documents/${tag}`;
  await uploadRound("W5-올리기-100MiB", "w-upload", pageA, "admin", plainPath);
  await uploadRound(
    "W5-올리기-전용처리기",
    "w-upload-handler",
    pageA,
    "admin",
    (tag) => `/api/v1/ingest/stream?action=documents&tag=${tag}`,
    true,
  );
  const pageBig = await open(`${BIG}/`);
  await uploadRound("W5-올리기-한도올림", "w-upload-big", pageBig, "admin_big", plainPath);
  await pageBig.close();
  const pageSplit = await open(`${SPLIT}/`);
  await uploadRound("W5-올리기-프록시직행", "w-upload-split", pageSplit, "admin_split", plainPath);
  await pageSplit.close();

  await rounds.round("W5-내려받기-100MiB", async (slot) => {
    const tag = t("w-download");
    const { problems, fact } = await send({
      page: pageA,
      tag,
      method: "GET",
      hop: "admin",
      run: () =>
        pageA.evaluate(
          async ([url]) => {
            const started = Date.now();
            const answer = await fetch(url);
            const buffer = await answer.arrayBuffer();
            const digest = await crypto.subtle.digest("SHA-256", buffer);
            const sha256 = [...new Uint8Array(digest)].map((byte) => byte.toString(16).padStart(2, "0")).join("");
            const headers = {};
            for (const [key, value] of answer.headers) headers[key] = value;
            return { status: answer.status, bytes: buffer.byteLength, sha256, headers, ms: Date.now() - started };
          },
          [`/api/v1/admin/blob/${tag}?size=${SIZE}`],
        ),
    });
    fact.sameBytes = fact.outcome?.bytes === SIZE;
    fact.sameHash = fact.outcome?.sha256 === expected.blob;
    facts["W5-내려받기-100MiB"] = fact;
    finish(slot, problems, `상태 ${fact.outcome?.status}, ${fact.outcome?.bytes} 바이트, 해시 ${fact.sameHash ? "같다" : "다르다"}`);
  });

  await rounds.round("W5-Range", async (slot) => {
    const tag = t("w-range");
    const start = BLOCK - 6;
    const stop = BLOCK + 14;
    const { problems, fact } = await send({
      page: pageA,
      tag,
      method: "GET",
      hop: "admin",
      run: () =>
        pageA.evaluate(
          async ([url, range]) => {
            const answer = await fetch(url, { headers: { Range: range } });
            const bytes = [...new Uint8Array(await answer.arrayBuffer())];
            return {
              status: answer.status,
              contentRange: answer.headers.get("content-range"),
              contentLength: answer.headers.get("content-length"),
              bytes,
            };
          },
          [`/api/v1/admin/blob/${tag}?size=${SIZE}`, `bytes=${start}-${stop - 1}`],
        ),
    });
    fact.sameBytes = Buffer.from(fact.outcome?.bytes ?? []).equals(content(start, stop));
    fact.outcome.bytes = `${fact.outcome?.bytes?.length} 바이트`;
    facts["W5-Range"] = fact;
    finish(slot, problems, `상태 ${fact.outcome?.status}, Content-Range ${fact.outcome?.contentRange}, 본문 ${fact.sameBytes ? "같다" : "다르다"}`);
  });

  await rounds.round("W6-로그아웃-지우는줄", async (slot) => {
    const tag = t("w-logout");
    const before = await context.cookies();
    const problems = hasAdminCookies(before) ? [] : ["지우기 직전 저장소에 admin.test 의 쿠키 둘이 없다"];
    const outcome = await pageFetch(pageA, `/api/v1/auth/logout/${tag}`, { method: "POST" });
    const entries = await entriesOf(tag, "POST");
    problems.push(...chainProblems(entries, "POST", "admin"));
    const entry = entries.find((item) => item.method === "POST") ?? null;
    const answer = await recorder.response(tag, "POST");
    if (answer === null) problems.push("CDP 가 그 응답을 적지 않았다");
    const after = await context.cookies();
    const same = JSON.stringify(answer?.setCookie ?? null) === JSON.stringify(entry?.set_cookie ?? null);
    facts["W6-로그아웃-지우는줄"] = {
      outcome,
      atServer: entry?.set_cookie ?? null,
      atBrowser: answer?.setCookie ?? null,
      blocked: answer?.blocked ?? null,
      same,
      jarBefore: jarLines(before),
      jarAfter: jarLines(after),
    };
    const left = after.filter((cookie) => cookie.domain === "admin.test" && COOKIES.includes(cookie.name)).length;
    finish(slot, problems, `${same ? "줄마다 같다" : "다르다"}, 지운 뒤 admin.test 쿠키 ${left}개`);
  });
  await context.close();
} catch (error) {
  failure = String(error?.stack ?? error);
} finally {
  if (browser !== null) await browser.close().catch(() => undefined);
}

const named = Object.fromEntries(Object.keys(topo).map((name) => [name, `<${name} 컨테이너>`]));
console.log(JSON.stringify({ versions, topology: named, rounds: rounds.entries, facts, failure }, null, 2));
const unmeasured = rounds.entries.filter((entry) => !entry.measured).length;
process.exit(failure === null && unmeasured === 0 && rounds.entries.length > 0 ? 0 : 1);
