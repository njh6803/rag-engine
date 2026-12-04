// "전용 처리기" 후보. 올리는 요청 하나만 rewrites 대신 이 처리기가 받아, 본문을 모으지 않고 검색 서버 자리로 흘려 넘긴다.
// 경로가 고정이라(`/api/v1/ingest/stream`) next.config.mjs 의 rewrites(`/api/:path*`)보다 먼저 잡히는지도 이 프로브가 잰다.
// 대역은 경로의 마지막 두 토막(동작, 태그)을 보므로 둘을 질의로 받아 경로로 옮긴다. 나머지 질의는 그대로 넘긴다.
// `x-probe-relay` 는 이 처리기를 지났다는 표지다. 후보의 일부가 아니다.

const upstream = process.env.RAG_PROBE_UPSTREAM ?? "http://server:8000";
// 한 구간에서만 뜻이 있는 머리. 넘기지 않는다.
const HOP_BY_HOP = [
  "connection",
  "keep-alive",
  "proxy-authenticate",
  "proxy-authorization",
  "te",
  "trailer",
  "transfer-encoding",
  "upgrade",
];
const NO_BODY = [204, 205, 304];

export async function POST(request) {
  const url = new URL(request.url);
  const action = url.searchParams.get("action") ?? "documents";
  const tag = url.searchParams.get("tag") ?? "";
  url.searchParams.delete("action");
  url.searchParams.delete("tag");

  const headers = new Headers(request.headers);
  for (const name of [...HOP_BY_HOP, "host"]) headers.delete(name);
  headers.set("x-forwarded-host", request.headers.get("host") ?? "");
  headers.set("x-probe-relay", "handler");

  const answer = await fetch(`${upstream}/api/v1/ingest/${action}/${tag}${url.search}`, {
    method: "POST",
    headers,
    body: request.body,
    duplex: "half",
    redirect: "manual",
    cache: "no-store",
  });

  const out = new Headers(answer.headers);
  for (const name of HOP_BY_HOP) out.delete(name);
  return new Response(NO_BODY.includes(answer.status) ? null : answer.body, { status: answer.status, headers: out });
}
