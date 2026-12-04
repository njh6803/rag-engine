// 관리자 페이지 이미지가 Next 를 띄우기 전에 불러오는 글(runtime/preload.cjs)의 시험. admin 22.
// 두 가지를 본다. Node http 서버의 요청 한도(requestTimeout)를 푸는 것과, 중계 실패 로그 줄의 질의 문자열을 지우는 것.
// 근거는 admin 명세 "큰 파일 올리기와 중계의 30초 한도", "로그"와 티켓 15 의 Comments(P300)다.

import { spawnSync } from "node:child_process";
import { createServer } from "node:http";
import { join } from "node:path";
import { describe, expect, test } from "vitest";
import { liftRequestTimeout, stripQueryFromProxyFailures, stripQuery } from "./hooks.cjs";

const PRELOAD = join(import.meta.dirname, "preload.cjs");

describe("stripQuery", () => {
  test("주소 끝의 질의 문자열을 지운다", () => {
    expect(stripQuery("http://server:8000/api/v1/admin/documents?q=연차&source=a")).toBe(
      "http://server:8000/api/v1/admin/documents",
    );
  });

  test("질의가 없는 글은 그대로 둔다", () => {
    expect(stripQuery("connect ECONNREFUSED 172.18.0.4:8000")).toBe(
      "connect ECONNREFUSED 172.18.0.4:8000",
    );
  });

  test("한 글에 주소가 둘이면 둘 다 지운다", () => {
    expect(stripQuery("a?x=1 b?y=2")).toBe("a b");
  });
});

describe("liftRequestTimeout", () => {
  test("만들어진 서버의 요청 한도를 0(한도 없음)으로 둔다", () => {
    const seen: unknown[] = [];
    const target = {
      createServer: (...args: unknown[]) => {
        seen.push(args);
        return { requestTimeout: 300_000, headersTimeout: 60_000 };
      },
    };
    liftRequestTimeout(target);
    const server = target.createServer("옵션", "수신기");
    expect(server.requestTimeout).toBe(0);
    expect(seen).toEqual([["옵션", "수신기"]]);
  });

  test("헤더를 기다리는 한도는 건드리지 않는다", () => {
    const target = {
      createServer: () => ({ requestTimeout: 300_000, headersTimeout: 60_000 }),
    };
    liftRequestTimeout(target);
    expect(target.createServer().headersTimeout).toBe(60_000);
  });

  test("진짜 Node http 서버의 한도 기본값은 300초이고 풀면 0이다", () => {
    expect(createServer().requestTimeout).toBe(300_000);
    const target = { createServer };
    liftRequestTimeout(target);
    expect(target.createServer().requestTimeout).toBe(0);
  });
});

describe("stripQueryFromProxyFailures", () => {
  function fakeConsole() {
    const lines: unknown[][] = [];
    return {
      lines,
      error: (...args: unknown[]) => {
        lines.push(args);
      },
    };
  }

  test("중계 실패 줄의 주소에서 질의 문자열을 지운다", () => {
    const target = fakeConsole();
    stripQueryFromProxyFailures(target);
    const failure = Object.assign(new Error("connect ECONNREFUSED 172.18.0.4:8000"), {
      code: "ECONNREFUSED",
    });
    target.error("Failed to proxy http://server:8000/api/v1/admin/documents?q=비밀질의", failure);
    const printed = JSON.stringify(target.lines);
    expect(printed).not.toContain("비밀질의");
    expect(printed).not.toContain("?q=");
    expect(printed).toContain("Failed to proxy http://server:8000/api/v1/admin/documents");
    expect(printed).toContain("ECONNREFUSED");
  });

  test("오류 객체의 글에 든 질의 문자열도 지운다", () => {
    const target = fakeConsole();
    stripQueryFromProxyFailures(target);
    target.error(
      "Failed to proxy http://server:8000/x?path=/srv/비밀폴더",
      new Error("socket hang up http://server:8000/x?path=/srv/비밀폴더"),
    );
    expect(JSON.stringify(target.lines)).not.toContain("비밀폴더");
  });

  test("오류 객체가 아닌 값이 와도 던지지 않는다", () => {
    const target = fakeConsole();
    stripQueryFromProxyFailures(target);
    expect(() => {
      target.error("Failed to proxy http://server:8000/x?q=1", undefined);
      target.error("Failed to proxy http://server:8000/x?q=1");
    }).not.toThrow();
    expect(JSON.stringify(target.lines)).not.toContain("q=1");
  });

  test("다른 오류 줄은 그대로 낸다", () => {
    const target = fakeConsole();
    stripQueryFromProxyFailures(target);
    const failure = new Error("왜?");
    target.error("무엇이 안 된다?", failure);
    expect(target.lines).toEqual([["무엇이 안 된다?", failure]]);
  });
});

describe("preload.cjs", () => {
  // 이미지는 NODE_OPTIONS=--require=<이 파일>로 불러온다. 같은 길로 새 프로세스에서 두 가지를 본다.
  function runWithPreload(script: string) {
    const done = spawnSync(process.execPath, ["--require", PRELOAD, "-e", script], {
      encoding: "utf8",
      timeout: 30_000,
    });
    return { code: done.status, out: done.stdout, err: done.stderr };
  }

  test("불러온 프로세스의 http 서버는 요청 한도가 0이다", () => {
    const done = runWithPreload("console.log(require('node:http').createServer().requestTimeout)");
    expect(done.err).toBe("");
    expect(done.out.trim()).toBe("0");
  });

  test("불러온 프로세스의 중계 실패 줄에는 질의 문자열이 없다", () => {
    const done = runWithPreload(
      "console.error('Failed to proxy http://server:8000/api/v1/admin/documents?q=비밀질의', new Error('boom'))",
    );
    expect(done.err).not.toContain("비밀질의");
    expect(done.err).toContain("Failed to proxy http://server:8000/api/v1/admin/documents");
  });

  test("불러오지 않은 프로세스의 기본 한도는 300초다", () => {
    const done = spawnSync(
      process.execPath,
      ["-e", "console.log(require('node:http').createServer().requestTimeout)"],
      { encoding: "utf8", timeout: 30_000 },
    );
    expect(done.stdout.trim()).toBe("300000");
  });
});
