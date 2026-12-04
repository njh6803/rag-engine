// pdf.js 뷰어 가드(`guard.js`)의 시험(admin 18). 뷰어가 열 파일이 문서 원본 경로 하나뿐인지, PDF 안의 스크립트를 끄는 설정을 남기는지를
// 본다. 가드는 브라우저의 일반 스크립트라 글을 읽어 가짜 `location` 과 `localStorage` 를 준 격리 실행(`node:vm`)으로 돌린다. 진짜 브라우저에서 뷰어가 이 설정을
// 따르는지와 다른 주소가 열리지 않는지는 e2e 가 본다.

import { readFileSync } from "node:fs";
import { join } from "node:path";
import { runInNewContext } from "node:vm";
import { describe, expect, test } from "vitest";

const SOURCE = readFileSync(join(import.meta.dirname, "guard.js"), "utf8");
const ID = "0190f2c1-0000-7000-8000-0000000000aa";
const ORIGINAL = `/api/v1/admin/documents/${ID}/original`;

interface Outcome {
  readonly refused: boolean;
  readonly stopped: boolean;
  readonly cleared: boolean;
  /** 가드가 남긴 설정(`localStorage` 의 값을 푼 것). 남기지 않았으면 null 이다. */
  readonly stored: unknown;
}

function run(
  search: string,
  options: { readonly saved?: string | null; readonly failSave?: boolean } = {},
): Outcome {
  const { saved = null, failSave = false } = options;
  let stored: string | null = saved;
  let stopped = false;
  let cleared = false;
  const localStorage = {
    getItem: (): string | null => stored,
    setItem: (_key: string, value: string): void => {
      if (failSave) {
        throw new Error("저장할 수 없다");
      }
      stored = value;
    },
  };
  const environment = {
    location: { search },
    localStorage,
    window: {
      stop: (): void => {
        stopped = true;
      },
    },
    document: {
      documentElement: {
        replaceChildren: (): void => {
          cleared = true;
        },
      },
    },
    URLSearchParams,
  };
  let refused = false;
  try {
    runInNewContext(SOURCE, environment);
  } catch {
    refused = true;
  }
  const parsed: unknown = stored === null ? null : JSON.parse(stored);
  return { refused, stopped, cleared, stored: parsed };
}

const file = (path: string): string => `?file=${encodeURIComponent(path)}`;

describe("뷰어가 여는 파일", () => {
  test("문서의 원본 경로이면 열고 PDF 스크립트를 끄는 설정을 남긴다", () => {
    const outcome = run(file(ORIGINAL));

    expect(outcome.refused).toBe(false);
    expect(outcome.stored).toEqual({ enableScripting: false });
  });

  test("키를 대문자로 쓴 file 하나가 원본 경로이면 연다(pdf.js 도 같은 키로 읽는다)", () => {
    const outcome = run(`?FILE=${encodeURIComponent(ORIGINAL)}`);

    expect(outcome.refused).toBe(false);
    expect(outcome.stored).toEqual({ enableScripting: false });
  });

  test.each([
    ["다른 출처의 주소", file("https://다른.example/x.pdf")],
    ["같은 출처의 다른 경로", file("/api/v1/auth/me")],
    ["원본 경로 뒤에 더한 경로", file(`${ORIGINAL}/../../auth/me`)],
    ["원본 경로 뒤의 질의", file(`${ORIGINAL}?x=1`)],
    ["식별자가 아닌 글", file("/api/v1/admin/documents/abc/original")],
    ["하이픈만 서른여섯 개", file(`/api/v1/admin/documents/${"-".repeat(36)}/original`)],
    // pdf.js 는 키를 소문자로 접고 마지막 값을 쓴다. 가드가 키를 접지 않고 세면 둘째 값이 가드를 지나친다.
    [
      "대문자 키로 더한 둘째 file",
      `${file(ORIGINAL)}&FILE=${encodeURIComponent("/api/v1/auth/me")}`,
    ],
    [
      "섞은 대소문자 키로 더한 둘째 file",
      `${file(ORIGINAL)}&fIlE=${encodeURIComponent("/api/v1/auth/me")}`,
    ],
    [
      "원본 경로가 아닌 file 이 먼저이고 대문자 키가 원본 경로",
      `${file("/api/v1/auth/me")}&FILE=${encodeURIComponent(ORIGINAL)}`,
    ],
    ["상대 경로", file(`api/v1/admin/documents/${ID}/original`)],
    ["file 이 없다", ""],
    ["빈 file", "?file="],
    ["file 이 둘", `${file(ORIGINAL)}&file=${encodeURIComponent("https://다른.example/x.pdf")}`],
  ])("%s 는 뷰어를 열지 않고 설정도 건드리지 않는다", (_name, search) => {
    const outcome = run(search);

    expect(outcome.refused).toBe(true);
    expect(outcome.stopped).toBe(true);
    expect(outcome.cleared).toBe(true);
    expect(outcome.stored).toBeNull();
  });
});

describe("환경 설정", () => {
  test("있던 다른 설정은 두고 스크립트만 끈다", () => {
    const saved = JSON.stringify({ enableScripting: true, sidebarViewOnLoad: 1 });

    const outcome = run(file(ORIGINAL), { saved });

    expect(outcome.stored).toEqual({ enableScripting: false, sidebarViewOnLoad: 1 });
  });

  test.each(["깨진 글", "[1,2]", "null", '"글"'])(
    "저장된 설정이 객체가 아니면(%s) 새로 적는다",
    (saved) => {
      expect(run(file(ORIGINAL), { saved }).stored).toEqual({ enableScripting: false });
    },
  );

  test("설정을 저장할 수 없으면 뷰어를 열지 않는다", () => {
    const outcome = run(file(ORIGINAL), { failSave: true });

    expect(outcome.refused).toBe(true);
    expect(outcome.cleared).toBe(true);
  });
});
