// 관리자 페이지의 Next 설정 시험. 중계(rewrites)와 응답 머리(headers)가 명세 "요청이 닿는 길"과 "화면"의
// 마지막 항목대로인지 본다. 실제로 요청이 서버까지 닿는지와 주소가 굳는 때는 프로브가 쟀다
// (.scratch/admin/probes/web_skeleton/relay.mjs).

import { describe, expect, test } from "vitest";
import config, {
  DEFAULT_MAX_UPLOAD_MB,
  DEFAULT_SERVER_URL,
  MAX_UPLOAD_ENV,
  APP_SOURCE,
  RESPONSE_HEADERS,
  VIEWER_HEADERS,
  VIEWER_POLICY,
  VIEWER_SOURCE,
  EVALUATION_CSV_MAX_MB,
  SERVER_URL_ENV,
  relayRewrites,
  uploadBodyLimitBytes,
} from "./next.config.ts";

describe("중계", () => {
  test("/api/ 아래를 접두사를 떼지 않고 서버로 넘긴다", () => {
    expect(relayRewrites({})).toEqual([
      { source: "/api/:path*", destination: "http://127.0.0.1:8000/api/:path*" },
    ]);
  });

  test("개발할 때의 기본 서버 주소는 rag-engine serve 의 기본 주소다", () => {
    expect(DEFAULT_SERVER_URL).toBe("http://127.0.0.1:8000");
  });

  test("환경 변수로 받은 서버 주소로 넘긴다", () => {
    expect(relayRewrites({ [SERVER_URL_ENV]: "http://server:8000" })).toEqual([
      { source: "/api/:path*", destination: "http://server:8000/api/:path*" },
    ]);
  });

  test("서버 주소 끝의 빗금은 떼고 쓴다", () => {
    expect(relayRewrites({ [SERVER_URL_ENV]: "http://server:8000/" })).toEqual([
      { source: "/api/:path*", destination: "http://server:8000/api/:path*" },
    ]);
  });

  test("환경 변수가 빈 글이면 기본 주소를 쓴다", () => {
    expect(relayRewrites({ [SERVER_URL_ENV]: "" })).toEqual(relayRewrites({}));
  });

  test("주소가 아닌 값은 시작할 때 오류로 알린다", () => {
    expect(() => relayRewrites({ [SERVER_URL_ENV]: "server:8000" })).toThrow(SERVER_URL_ENV);
    expect(() => relayRewrites({ [SERVER_URL_ENV]: "ftp://server" })).toThrow(SERVER_URL_ENV);
  });

  test("경로가 든 주소는 오류로 알린다", () => {
    expect(() => relayRewrites({ [SERVER_URL_ENV]: "http://server:8000/api" })).toThrow(
      SERVER_URL_ENV,
    );
  });

  test("오류 메시지에 받은 값을 싣지 않는다(주소에 든 비밀번호가 로그에 남지 않게)", () => {
    for (const value of [
      "http://user:hunter2@server:8000/api",
      "user:hunter2@server:8000",
      "ftp://user:hunter2@server",
    ]) {
      expect(() => relayRewrites({ [SERVER_URL_ENV]: value })).toThrow(SERVER_URL_ENV);
      expect(() => relayRewrites({ [SERVER_URL_ENV]: value })).not.toThrow(/hunter2/);
    }
  });

  test("설정이 낸 rewrites 가 그 함수의 결과다", async () => {
    expect(await config.rewrites?.()).toEqual(relayRewrites(process.env));
  });
});

describe("올리기 본문 한도", () => {
  const MIB = 1024 * 1024;

  test("서버의 기본 상한(100MB)에 1MiB를 더한 값이 기본이다", () => {
    expect(DEFAULT_MAX_UPLOAD_MB).toBe(100);
    expect(uploadBodyLimitBytes({})).toBe(101 * MIB);
  });

  test("환경 변수로 받은 상한에 1MiB를 더한다(멀티파트 머리와 칸이 차지하는 몫)", () => {
    expect(uploadBodyLimitBytes({ [MAX_UPLOAD_ENV]: "50" })).toBe(51 * MIB);
    expect(uploadBodyLimitBytes({ [MAX_UPLOAD_ENV]: "500" })).toBe(501 * MIB);
  });

  test("문서 상한이 평가 세트 CSV 의 상한보다 작아도 CSV 10MiB 는 지나간다", () => {
    expect(EVALUATION_CSV_MAX_MB).toBe(10);
    for (const value of ["1", "5", "10"]) {
      expect(uploadBodyLimitBytes({ [MAX_UPLOAD_ENV]: value })).toBe(11 * MIB);
    }
    expect(uploadBodyLimitBytes({ [MAX_UPLOAD_ENV]: "11" })).toBe(12 * MIB);
  });

  test("환경 변수가 빈 글이면 기본값을 쓴다", () => {
    expect(uploadBodyLimitBytes({ [MAX_UPLOAD_ENV]: "" })).toBe(uploadBodyLimitBytes({}));
  });

  test("서버가 받는 정수 글은 관리자 페이지도 같은 값으로 받는다(서버만 뜨고 이 앱이 죽지 않게)", () => {
    // 서버(`Settings.max_upload_mb`, pydantic)에 넣어 보니 아래 글이 모두 받아졌고 값은 오른쪽과 같았다.
    // CSV 상한(10)보다 큰 값을 써서 읽은 값이 결과에 드러나게 한다.
    const accepted: readonly (readonly [string, number])[] = [
      [" 50 ", 50],
      ["050", 50],
      ["20.0", 20],
      ["+50", 50],
      ["1_000", 1000],
    ];
    for (const [value, mb] of accepted) {
      expect(uploadBodyLimitBytes({ [MAX_UPLOAD_ENV]: value })).toBe((mb + 1) * MIB);
    }
  });

  test("양의 정수가 아닌 값은 시작할 때 오류로 알린다(서버도 받지 않는 글이다)", () => {
    for (const value of ["0", "-1", "1.5", "abc", "1e3", "0x10"]) {
      expect(() => uploadBodyLimitBytes({ [MAX_UPLOAD_ENV]: value })).toThrow(MAX_UPLOAD_ENV);
    }
  });

  test("설정이 낸 proxyClientMaxBodySize 가 그 함수의 결과다", () => {
    expect(config.experimental?.proxyClientMaxBodySize).toBe(uploadBodyLimitBytes(process.env));
  });
});

describe("응답 머리", () => {
  test("다른 사이트가 이 화면을 틀에 넣지 못하게 하고 형식을 추측하지 않으며 참조 주소를 같은 출처로 좁힌다", () => {
    expect(RESPONSE_HEADERS).toEqual([
      { key: "Content-Security-Policy", value: "frame-ancestors 'self'" },
      { key: "X-Content-Type-Options", value: "nosniff" },
      { key: "Referrer-Policy", value: "same-origin" },
    ]);
  });

  test("뷰어 파일(/pdfjs/ 아래)을 뺀 모든 경로의 응답에 붙이고, 뷰어 파일에는 뷰어의 머리를 붙인다", async () => {
    expect(await config.headers?.()).toEqual([
      { source: APP_SOURCE, headers: RESPONSE_HEADERS },
      { source: VIEWER_SOURCE, headers: VIEWER_HEADERS },
    ]);
  });

  test("앱 쪽 경로는 /pdfjs/ 아래만 빼고 모든 경로를 덮는다(뷰어가 앱의 정책을 겹쳐 받지 않는다)", () => {
    const covers = new RegExp(`^${APP_SOURCE}$`, "u");

    expect(covers.test("/")).toBe(true);
    expect(covers.test("/documents/abc")).toBe(true);
    expect(covers.test("/_next/static/chunks/a.js")).toBe(true);
    expect(covers.test("/pdfjs-notes")).toBe(true);
    expect(covers.test("/pdfjs/web/viewer.html")).toBe(false);
    expect(covers.test("/pdfjs/build/pdf.mjs")).toBe(false);
  });

  test("뷰어의 정책은 스크립트를 같은 출처로만 받고 플러그인을 막으며 다른 사이트의 틀을 막는다", () => {
    const directives = VIEWER_POLICY.split("; ");

    expect(directives).toContain("default-src 'none'");
    expect(directives).toContain("script-src 'self' 'wasm-unsafe-eval'");
    expect(directives).toContain("object-src 'none'");
    expect(directives).toContain("frame-ancestors 'self'");
    expect(VIEWER_POLICY).not.toContain("unsafe-inline");
    expect(VIEWER_POLICY).not.toMatch(/'unsafe-eval'/u);
    expect(VIEWER_HEADERS[0]).toEqual({ key: "Content-Security-Policy", value: VIEWER_POLICY });
  });

  test("script-src 는 붙이지 않는다(붙이면 화면이 하이드레이션을 끝내지 못한다)", () => {
    const policy = RESPONSE_HEADERS.find((header) => header.key === "Content-Security-Policy");

    expect(policy?.value).not.toContain("script-src");
  });
});

describe("개발 서버", () => {
  test("next dev 가 앱 폴더에 에이전트 지침 파일을 만들지 않게 끈다", () => {
    expect(config.agentRules).toBe(false);
  });
});
