// admin_port_relay 프로브의 브라우저 회차 가운데 프록시가 없는 길. 개발과 PR마다 도는 브라우저 시험이 이 길로 연다.
// run.py 가 `docker compose run --rm browser_local` 로 한 번 돌리고, 이 스크립트가 표준 출력에 찍은 JSON 을 그대로 싣는다.
// 이 컨테이너는 관리자 페이지 자리(admin)의 네트워크를 함께 쓴다. 그래서 Chromium 이 치는 127.0.0.1:3000 이 곧 Next 다.
//
// 브라우저가 치는 주소(셋 다 TLS 가 없는 http 다)
//   http://127.0.0.1:3000   프록시 없는 길. Next 중계 → 대역
//   http://localhost:3000   같은 길의 다른 이름
//   http://admin:3000       대조. https 도 아니고 이 기계 자신을 가리키는 이름도 아니다
//
// 재는 것
//   L1  로그인 응답의 Set-Cookie 두 줄(`__Host-` 접두사, Secure)을 브라우저가 저장하는지, 거절하면 그 까닭
//   L2  그 뒤 같은 출처의 fetch(GET, POST)에 쿠키가 실리는지와 대역이 받는 Sec-Fetch-Site, Origin, Host
//   L3  로그아웃 응답의 지우는 줄이 저장소를 비우는지
//
// 표지(회차마다 재려는 상황이 실제로 났는지. 없으면 그 회차는 측정이 아니다)
//   - 그 태그의 요청이 대역에 하나만 닿았고, 프록시를 지나지 않았다(X-Probe-Hop 이 없다)
//   - Next 를 지났다(x-forwarded-host 가 있고 TCP 상대가 관리자 페이지 자리의 컨테이너다)
//   - 브라우저가 그 요청을 실제로 보냈고(CDP 의 requestWillBeSent), 페이지의 출처가 그 회차의 주소다
// 미리 적은 기대와 견주지 않는다. 결과만 낸다.

import { lookup } from "node:dns/promises";
import { chromium } from "playwright";

const NONCE = process.env.PROBE_NONCE ?? "x";
// 회차 이름, 요청 꼬리표에 넣는 글(주소의 경로에 들어가므로 ASCII 만 쓴다), 주소.
const ORIGINS = [
  ["127", "127", "http://127.0.0.1:3000"],
  ["localhost", "localhost", "http://localhost:3000"],
  ["이름", "name", "http://admin:3000"],
];
const LOG = "http://server:8001/log";
const COOKIES = ["__Host-rag_at", "__Host-rag_rt"];
const SETTLE_MS = 5000;
const PICKED = ["host", "x-forwarded-for", "x-forwarded-proto", "x-forwarded-host", "origin", "sec-fetch-site", "cookie"];

const sleep = (ms) => new Promise((done) => setTimeout(done, ms));
const t = (id) => `${id}-${NONCE}`;

async function stubLog() {
  const answer = await fetch(LOG);
  return answer.json();
}

async function entriesOf(tag, method) {
  const deadline = Date.now() + SETTLE_MS;
  for (;;) {
    const found = (await stubLog()).filter((entry) => entry.tag === tag);
    if (found.some((entry) => entry.method === method)) {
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

let adminAddress = null;

function nameAddress(value) {
  if (value === null || value === undefined || adminAddress === null) return value;
  return String(value).replaceAll(adminAddress, "<admin 컨테이너>");
}

function picked(entry) {
  if (entry === null || entry === undefined) return null;
  const out = { peer: nameAddress(entry.peer) };
  for (const name of PICKED) out[name] = nameAddress(headerOf(entry, name));
  return out;
}

function chainProblems(entries, method) {
  const matching = entries.filter((entry) => entry.method === method);
  if (matching.length !== 1) return [`대역에 닿은 ${method} 요청이 ${matching.length}개다`];
  const [entry] = matching;
  const problems = [];
  const hop = headerOf(entry, "x-probe-hop");
  if (hop !== null) problems.push(`X-Probe-Hop 이 ${hop} 이다(프록시를 지났다)`);
  if (headerOf(entry, "x-forwarded-host") === null) problems.push("x-forwarded-host 가 없다(Next 를 지나지 않았다)");
  if (entry.peer !== adminAddress) problems.push(`TCP 상대가 admin 컨테이너가 아니다(${nameAddress(entry.peer)})`);
  return problems;
}

function jarLines(cookies) {
  return cookies
    .filter((cookie) => COOKIES.includes(cookie.name))
    .map(
      (cookie) =>
        `${cookie.name}=${cookie.value}; domain=${cookie.domain}; path=${cookie.path}; httpOnly=${cookie.httpOnly}; ` +
        `secure=${cookie.secure}; sameSite=${cookie.sameSite}`,
    )
    .sort();
}

function newRecorder() {
  const requests = new Map();
  const requestCookies = new Map();
  const responses = new Map();
  const tagOf = (url) => URL.parse(url)?.pathname.split("/").filter(Boolean).at(-1) ?? null;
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
    async sent(tag, method) {
      const associated = await wait(() => {
        const id = find(tag, method);
        return id === null ? null : requestCookies.get(id);
      });
      if (associated === null) return null;
      return associated
        .filter((item) => item.blockedReasons.length === 0)
        .map((item) => `${item.cookie.name}@${item.cookie.domain}`)
        .sort();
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

const rounds = [];
const facts = {};
const versions = {};
let failure = null;
let browser = null;

async function round(label, body) {
  const slot = { entry: null };
  const mark = (problems, result) => {
    slot.entry = { label, measured: problems.length === 0, result: problems.length === 0 ? result : problems.join("; ") };
  };
  try {
    await body(mark);
  } catch (error) {
    rounds.push({ label, measured: false, result: `예외: ${error?.stack ?? error}` });
    return;
  }
  rounds.push(slot.entry ?? { label, measured: false, result: "표지를 적지 않았다" });
}

try {
  adminAddress = (await lookup("admin", { family: 4 })).address;
  browser = await chromium.launch();
  versions.chromium = browser.version();
  versions.node = process.version;

  for (const [name, slug, origin] of ORIGINS) {
    // 주소마다 새 저장소로 연다. 앞 주소에서 받은 쿠키가 섞이지 않게 한다.
    const context = await browser.newContext();
    const recorder = newRecorder();
    const page = await context.newPage();
    await recorder.attach(context, page);
    await page.goto(`${origin}/`, { waitUntil: "load" });
    const atOrigin = () => (new URL(page.url()).origin === origin ? [] : [`페이지의 출처가 ${new URL(page.url()).origin} 이다`]);
    const secure = await page.evaluate(() => window.isSecureContext);

    await round(`L1-${name}-로그인-쿠키줄`, async (mark) => {
      const tag = t(`l-login-${slug}`);
      const outcome = await pageFetch(page, `/api/v1/auth/login/${tag}`, { method: "POST" });
      const entries = await entriesOf(tag, "POST");
      const problems = [...atOrigin(), ...chainProblems(entries, "POST")];
      if (!(await recorder.attempted(tag, "POST"))) problems.push("CDP 에 그 요청이 없다");
      const entry = entries.find((item) => item.method === "POST") ?? null;
      const answer = await recorder.response(tag, "POST");
      if (answer === null) problems.push("CDP 가 그 응답을 적지 않았다");
      const jar = jarLines(await context.cookies());
      facts[`L1-${name}-로그인-쿠키줄`] = {
        page: origin,
        isSecureContext: secure,
        outcome,
        atServer: entry?.set_cookie ?? null,
        atBrowser: answer?.setCookie ?? null,
        blocked: answer?.blocked ?? null,
        jar,
      };
      mark(problems, `안전한 문맥 ${secure}, 거절 ${answer?.blocked?.length ?? "?"}줄, 저장소 ${jar.length}개`);
    });

    for (const [method, init] of [
      ["GET", undefined],
      ["POST", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name: "probe" }) }],
    ]) {
      await round(`L2-${name}-같은출처-${method}`, async (mark) => {
        const tag = t(`l-${method.toLowerCase()}-${slug}`);
        const outcome = await pageFetch(page, `/api/v1/admin/echo/${tag}`, init);
        const entries = await entriesOf(tag, method);
        const problems = [...atOrigin(), ...chainProblems(entries, method)];
        if (!(await recorder.attempted(tag, method))) problems.push("CDP 에 그 요청이 없다");
        const entry = entries.find((item) => item.method === method) ?? null;
        const sent = await recorder.sent(tag, method);
        facts[`L2-${name}-같은출처-${method}`] = { page: origin, outcome, atServer: picked(entry), browserSent: sent };
        mark(
          problems,
          `Cookie=${headerOf(entry, "cookie") ?? "없음"} SFS=${headerOf(entry, "sec-fetch-site")} ` +
            `Origin=${headerOf(entry, "origin") ?? "없음"} Host=${headerOf(entry, "host")}`,
        );
      });
    }

    await round(`L3-${name}-로그아웃-지우는줄`, async (mark) => {
      const tag = t(`l-logout-${slug}`);
      const before = jarLines(await context.cookies());
      const outcome = await pageFetch(page, `/api/v1/auth/logout/${tag}`, { method: "POST" });
      const entries = await entriesOf(tag, "POST");
      const problems = [...atOrigin(), ...chainProblems(entries, "POST")];
      const answer = await recorder.response(tag, "POST");
      if (answer === null) problems.push("CDP 가 그 응답을 적지 않았다");
      const after = jarLines(await context.cookies());
      facts[`L3-${name}-로그아웃-지우는줄`] = {
        page: origin,
        outcome,
        atBrowser: answer?.setCookie ?? null,
        blocked: answer?.blocked ?? null,
        jarBefore: before,
        jarAfter: after,
      };
      mark(problems, `지우기 전 저장소 ${before.length}개, 지운 뒤 ${after.length}개`);
    });
    await context.close();
  }
} catch (error) {
  failure = String(error?.stack ?? error);
} finally {
  if (browser !== null) await browser.close().catch(() => undefined);
}

console.log(JSON.stringify({ versions, rounds, facts, failure }, null, 2));
const unmeasured = rounds.filter((entry) => !entry.measured).length;
process.exit(failure === null && unmeasured === 0 && rounds.length > 0 ? 0 : 1);
