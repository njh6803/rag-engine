// 관리자 페이지의 Next 설정. Next 는 같은 출처의 /api/* 를 서버(`rag-engine serve`)로 넘기는 중계다
// (admin 명세 "요청이 닿는 길"). 서버 주소는 환경 변수 RAG_SERVER_URL 이고 개발할 때의 기본값은
// http://127.0.0.1:8000 이다. 릴리스 이미지는 http://server:8000 을 준다(admin 21).
//
// - rewrites 의 대상 주소는 지을 때 굳는다. 지을 때와 띄울 때 주소를 달리 주고 쟀더니 요청이 지을 때의 주소에만
//   닿았다(.scratch/admin/probes/web_skeleton/run_out.txt 의 R). 주소를 바꾸면 다시 짓는다. 개발 서버(dev)는 빌드가
//   없어 띄울 때 준 값을 쓴다(이것은 프로브가 아니라 손으로 봤다).
// - headers: 앱이 직접 내는 응답(화면, 404, 정적 파일)에 머리 셋을 붙인다. 프록시가 아니라 Next 가 내므로 프록시가
//   없는 길(개발, 브라우저 e2e)에서도 같다. `/api/` 로 중계한 응답에는 붙지 않고 서버가 낸 머리가 그대로 나간다(같은
//   프로브의 H). `script-src 'self'` 는 붙이지 않는다. 화면이 하이드레이션을 끝내지 못했다(같은 프로브의 S).
// - experimental.proxyClientMaxBodySize: 중계가 받는 본문의 한도다(기본 10MB). 파일 올리기가 이 한도를 넘으면 잘린다.
//   서버의 올리기 상한 RAG_MAX_UPLOAD_MB(기본 100) 에 1MiB 를 더한 값으로 둔다(admin 15, 명세 "큰 파일 올리기와
//   중계의 30초 한도"). 이 값을 지을 때 굳는지 띄울 때 읽는지는 admin 15 의 Comments 에 적었다.
// - agentRules: false. next dev 가 에이전트를 감지하면 앱 폴더에 AGENTS.md 와 CLAUDE.md 를 만든다. 만들어지면
//   하위 폴더의 지침 파일이 생겨 검사가 빨갛고 그 파일이 이 앱 폴더를 읽는 모든 세션에 실린다(agent-os 도 같은 줄을 둔다).

import type { NextConfig } from "next";

export const SERVER_URL_ENV = "RAG_SERVER_URL";
export const DEFAULT_SERVER_URL = "http://127.0.0.1:8000";

export const RESPONSE_HEADERS = [
  { key: "Content-Security-Policy", value: "frame-ancestors 'self'" },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "same-origin" },
] as const;

export const MAX_UPLOAD_ENV = "RAG_MAX_UPLOAD_MB";
/** 서버(`adapters/settings.py`의 `max_upload_mb`)의 기본 상한과 같다. */
export const DEFAULT_MAX_UPLOAD_MB = 100;
const MIB = 1024 * 1024;
/** 서버가 정수로 받는 글의 꼴(공백을 뗀 뒤). 앞의 `+`, 숫자 사이의 밑줄, 소수점 아래가 0뿐인 꼴을 받는다. */
const SERVER_INTEGER = /^\+?[0-9]+(?:_[0-9]+)*(?:\.0+)?$/;

/**
 * 중계가 받는 요청 본문의 한도(바이트). 서버의 올리기 상한(`RAG_MAX_UPLOAD_MB`, MiB)에 1MiB를 더한다.
 * 멀티파트 머리와 다른 칸이 파일 옆에 실리기 때문이다. 서버가 받는 정수 글은 이 앱도 같은 값으로 받는다(ASCII 공백과 안전한
 * 정수 범위 안에서). 서버에 넣어 보니 앞뒤 공백, 앞의 `+`와 0, 소수점 아래가 0뿐인 꼴(`1.0`), 숫자 사이의 밑줄(`1_000`)이 모두
 * 받아졌고 `1e3`, `0x10`, `5.5`는 받지 않았다. 서버만 받는 글이 둘 남는다. 자바스크립트의 `trim` 이 떼지 않는 공백(`U+0085`)과
 * 2^53 을 넘는 정수다(둘 다 `Settings` 에 넣어 보았고 앱은 시작을 막는다). 서버가 뜨는데 이 앱만 죽는 설정이 없게 하려는 것이라
 * 이 두 글은 설정에 쓰지 않는다. 이 글이 아니거나 0 이하이면 시작을 막는다. 받은 값은 메시지에 싣지 않는다.
 */
export function uploadBodyLimitBytes(env: Readonly<Record<string, string | undefined>>): number {
  const given = env[MAX_UPLOAD_ENV];
  if (given === undefined || given === "") {
    return (DEFAULT_MAX_UPLOAD_MB + 1) * MIB;
  }
  const text = given.trim();
  const megabytes = Number(text.replaceAll("_", ""));
  if (!SERVER_INTEGER.test(text) || !Number.isSafeInteger(megabytes) || megabytes <= 0) {
    throw new Error(`${MAX_UPLOAD_ENV} 는 1 이상의 정수(MB)여야 한다.`);
  }
  return (megabytes + 1) * MIB;
}

/** 서버 주소의 출처(스킴, 호스트, 포트). 주소가 아니거나 경로가 들었으면 시작을 막는다. */
function serverOrigin(env: Readonly<Record<string, string | undefined>>): string {
  const given = env[SERVER_URL_ENV];
  const text = given === undefined || given === "" ? DEFAULT_SERVER_URL : given;
  // 받은 값은 메시지에 싣지 않는다. 주소에 계정 정보(http://사용자:비밀번호@호스트)가 들었을 수 있고 이 메시지는
  // 빌드와 시작 로그에 남는다(원칙 V).
  const problem = `${SERVER_URL_ENV} 는 http:// 나 https:// 로 시작하는 서버 주소(경로 없이 호스트와 포트까지)여야 한다.`;
  let url: URL;
  try {
    url = new URL(text);
  } catch {
    throw new Error(problem);
  }
  if ((url.protocol !== "http:" && url.protocol !== "https:") || url.pathname !== "/") {
    throw new Error(problem);
  }
  return url.origin;
}

/** `/api/` 아래로 온 요청을 접두사를 떼지 않고 서버로 넘긴다. */
export function relayRewrites(env: Readonly<Record<string, string | undefined>>) {
  return [{ source: "/api/:path*", destination: `${serverOrigin(env)}/api/:path*` }];
}

const config: NextConfig = {
  agentRules: false,
  experimental: { proxyClientMaxBodySize: uploadBodyLimitBytes(process.env) },
  rewrites() {
    return Promise.resolve(relayRewrites(process.env));
  },
  headers() {
    return Promise.resolve([{ source: "/:path*", headers: [...RESPONSE_HEADERS] }]);
  },
};

export default config;
