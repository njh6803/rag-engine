// pdf.js 내려받기 스크립트의 시험(admin 18). zip 풀기(저장·deflate, 위험한 이름과 틀린 CRC 거절), 풀 파일 고르기, 뷰어 페이지에 가드
// 싣기(자리가 정확히 하나여야 한다), sha256 맞대기, 임시 폴더에 쓰고 바꿔 끼우는 쓰기, 이미 풀렸는지 보는 표지, 그리고 명령으로 한 번
// 불렀을 때 틀린 파일이면 실패하고 아무것도 쓰지 않는 것을 본다. 네트워크는 쓰지 않는다.

import { spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync, existsSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { crc32, deflateRawSync } from "node:zlib";
import { afterEach, describe, expect, test } from "vitest";
import {
  GUARD_ANCHOR,
  GUARD_TAG,
  PDFJS_SHA256,
  isInstalled,
  isSafeName,
  markerText,
  patchViewerHtml,
  planFiles,
  selectEntries,
  unzip,
  verifyZip,
  writeFiles,
  type ZipEntry,
} from "./fetch-pdfjs.ts";

interface Member {
  readonly name: string;
  readonly data: string;
  readonly stored?: boolean;
  readonly flags?: number;
  readonly crc?: number;
}

/** 시험용 zip 하나를 만든다. 폴더 항목(이름이 `/` 로 끝남)은 본문 없이 적는다. */
function makeZip(members: readonly Member[]): Buffer {
  const locals: Buffer[] = [];
  const centrals: Buffer[] = [];
  let offset = 0;
  for (const member of members) {
    const raw = Buffer.from(member.data, "utf8");
    const method = member.stored === true ? 0 : 8;
    const packed = method === 0 ? raw : deflateRawSync(raw);
    const name = Buffer.from(member.name, "utf8");
    const crc = member.crc ?? crc32(raw);
    const local = Buffer.alloc(30);
    local.writeUInt32LE(0x04034b50, 0);
    local.writeUInt16LE(20, 4);
    local.writeUInt16LE(member.flags ?? 0, 6);
    local.writeUInt16LE(method, 8);
    local.writeUInt32LE(crc, 14);
    local.writeUInt32LE(packed.length, 18);
    local.writeUInt32LE(raw.length, 22);
    local.writeUInt16LE(name.length, 26);
    const central = Buffer.alloc(46);
    central.writeUInt32LE(0x02014b50, 0);
    central.writeUInt16LE(20, 4);
    central.writeUInt16LE(20, 6);
    central.writeUInt16LE(member.flags ?? 0, 8);
    central.writeUInt16LE(method, 10);
    central.writeUInt32LE(crc, 16);
    central.writeUInt32LE(packed.length, 20);
    central.writeUInt32LE(raw.length, 24);
    central.writeUInt16LE(name.length, 28);
    central.writeUInt32LE(offset, 42);
    locals.push(local, name, packed);
    centrals.push(central, name);
    offset += local.length + name.length + packed.length;
  }
  const centralBytes = Buffer.concat(centrals);
  const end = Buffer.alloc(22);
  end.writeUInt32LE(0x06054b50, 0);
  end.writeUInt16LE(members.length, 8);
  end.writeUInt16LE(members.length, 10);
  end.writeUInt32LE(centralBytes.length, 12);
  end.writeUInt32LE(offset, 16);
  return Buffer.concat([...locals, centralBytes, end]);
}

const VIEWER = `<head>\n<link rel="resource" href="locale/locale.json" />\n${GUARD_ANCHOR}\n<script src="viewer.mjs" type="module"></script>\n</head>`;
const GUARD = "/* 가드 */\n";

const temporary: string[] = [];
function scratch(): string {
  const path = mkdtempSync(join(tmpdir(), "fetch-pdfjs-"));
  temporary.push(path);
  return path;
}
afterEach(() => {
  for (const path of temporary.splice(0)) {
    rmSync(path, { recursive: true, force: true });
  }
});

function names(entries: readonly ZipEntry[]): string[] {
  return entries.map((entry) => entry.name);
}

describe("zip 풀기", () => {
  test("저장한 항목과 deflate 항목을 풀고 폴더 항목은 건너뛴다", () => {
    const zip = makeZip([
      { name: "build/", data: "" },
      { name: "build/pdf.mjs", data: "export {};\n".repeat(50) },
      { name: "LICENSE", data: "Apache-2.0", stored: true },
    ]);

    const entries = unzip(zip);

    expect(names(entries)).toEqual(["build/pdf.mjs", "LICENSE"]);
    expect(entries[0]?.data.toString("utf8")).toBe("export {};\n".repeat(50));
    expect(entries[1]?.data.toString("utf8")).toBe("Apache-2.0");
  });

  test.each([
    "../바깥.txt",
    "web/../../바깥.txt",
    "/절대.txt",
    "web\\역빗금.txt",
    "C:/드라이브.txt",
  ])("풀 자리 밖을 가리키는 이름(%s)은 거절한다", (name) => {
    expect(isSafeName(name)).toBe(false);
    expect(() => unzip(makeZip([{ name, data: "x" }]))).toThrow(/이름이 바깥을 가리킨다/u);
  });

  test("자리 안의 이름은 받는다", () => {
    expect(isSafeName("web/locale/ko/viewer.ftl")).toBe(true);
  });

  test("본문이 CRC 와 다르면 거절한다", () => {
    const zip = makeZip([{ name: "a.txt", data: "내용", crc: 123 }]);

    expect(() => unzip(zip)).toThrow(/CRC/u);
  });

  test("암호화한 항목은 거절한다", () => {
    expect(() => unzip(makeZip([{ name: "a.txt", data: "x", flags: 1 }]))).toThrow(/암호화/u);
  });

  test("zip 이 아닌 글은 거절한다", () => {
    expect(() => unzip(Buffer.from("zip 이 아니다"))).toThrow(/끝 기록이 없다/u);
  });
});

describe("풀 파일 고르기", () => {
  test("소스 지도와 견본 PDF 는 풀지 않는다", () => {
    const entries: ZipEntry[] = [
      "build/pdf.mjs",
      "build/pdf.mjs.map",
      "web/viewer.mjs.map",
      "web/compressed.tracemonkey-pldi-09.pdf",
      "web/viewer.mjs",
      "LICENSE",
    ].map((name) => ({ name, data: Buffer.from("x") }));

    expect(names(selectEntries(entries))).toEqual(["build/pdf.mjs", "web/viewer.mjs", "LICENSE"]);
  });
});

describe("뷰어 페이지에 가드 싣기", () => {
  test("가드를 뷰어 스크립트보다 앞에, 한 번 싣는다", () => {
    const patched = patchViewerHtml(VIEWER);

    expect(patched.split(GUARD_TAG)).toHaveLength(2);
    expect(patched.indexOf(GUARD_TAG)).toBeLessThan(patched.indexOf(GUARD_ANCHOR));
    expect(patched.indexOf(GUARD_TAG)).toBeLessThan(patched.indexOf("viewer.mjs"));
  });

  test("싣는 자리가 없으면 뷰어가 바뀐 것이라 던진다", () => {
    expect(() => patchViewerHtml("<head></head>")).toThrow(/0곳/u);
  });

  test("싣는 자리가 둘이면 던진다", () => {
    expect(() => patchViewerHtml(`${GUARD_ANCHOR}${GUARD_ANCHOR}`)).toThrow(/2곳/u);
  });
});

describe("받은 파일 맞대기", () => {
  test("sha256 이 고정한 값과 다르면 던지고 두 값을 알린다", () => {
    expect(() => {
      verifyZip(Buffer.from("다른 파일"));
    }).toThrow(PDFJS_SHA256);
  });
});

describe("풀 파일 계획", () => {
  test("뷰어 페이지를 고치고 가드 파일을 web/guard.js 로 더한다", () => {
    const entries: ZipEntry[] = [
      { name: "web/viewer.html", data: Buffer.from(VIEWER) },
      { name: "web/viewer.mjs", data: Buffer.from("m") },
      { name: "web/viewer.mjs.map", data: Buffer.from("map") },
    ];

    const files = planFiles(entries, GUARD);

    expect(names(files)).toEqual(["web/viewer.html", "web/viewer.mjs", "web/guard.js"]);
    expect(files[0]?.data.toString("utf8")).toContain(GUARD_TAG);
    expect(files[2]?.data.toString("utf8")).toBe(GUARD);
  });

  test("뷰어 페이지가 없는 zip 은 던진다", () => {
    expect(() => planFiles([{ name: "build/pdf.mjs", data: Buffer.from("x") }], GUARD)).toThrow(
      /viewer\.html/u,
    );
  });
});

describe("쓰기와 표지", () => {
  test("파일을 쓰고 표지를 남기며, 같은 가드면 이미 풀린 것으로 본다", () => {
    const target = join(scratch(), "pdfjs");

    writeFiles([{ name: "web/guard.js", data: Buffer.from(GUARD) }], target, markerText(GUARD));

    expect(readFileSync(join(target, "web", "guard.js"), "utf8")).toBe(GUARD);
    expect(isInstalled(target, GUARD)).toBe(true);
    expect(isInstalled(target, `${GUARD}고침`)).toBe(false);
  });

  test("다시 쓰면 앞의 파일은 남지 않는다", () => {
    const target = join(scratch(), "pdfjs");
    writeFiles([{ name: "옛.txt", data: Buffer.from("옛") }], target, "표지\n");

    writeFiles([{ name: "새.txt", data: Buffer.from("새") }], target, "표지\n");

    expect(existsSync(join(target, "옛.txt"))).toBe(false);
    expect(readFileSync(join(target, "새.txt"), "utf8")).toBe("새");
  });

  test("풀 자리 밖을 가리키는 이름이면 던지고 앞의 결과를 지우지 않는다", () => {
    const target = join(scratch(), "pdfjs");
    writeFiles([{ name: "있던.txt", data: Buffer.from("있던") }], target, "표지\n");

    expect(() => {
      writeFiles([{ name: "../밖.txt", data: Buffer.from("x") }], target, "표지\n");
    }).toThrow(/밖을 가리키는/u);

    expect(readFileSync(join(target, "있던.txt"), "utf8")).toBe("있던");
  });

  test("표지가 없으면 풀리지 않은 것이다", () => {
    const target = join(scratch(), "빈");
    mkdirSync(target);

    expect(isInstalled(target, GUARD)).toBe(false);
  });
});

describe("명령", () => {
  test("틀린 파일을 주면 sha256 을 알리고 종료 코드 1로 끝나며 아무것도 쓰지 않는다", () => {
    const zip = join(scratch(), "틀린.zip");
    writeFileSync(zip, makeZip([{ name: "web/viewer.html", data: VIEWER }]));
    const script = join(import.meta.dirname, "fetch-pdfjs.ts");
    const target = join(
      import.meta.dirname,
      "..",
      "apps",
      "admin",
      "public",
      "pdfjs",
      ".installed",
    );
    const before = existsSync(target) ? readFileSync(target, "utf8") : null;

    const run = spawnSync(process.execPath, [script, "--force", "--zip", zip], {
      encoding: "utf8",
      timeout: 60_000,
    });

    expect(run.status).toBe(1);
    expect(run.stderr).toContain("sha256");
    expect(existsSync(target) ? readFileSync(target, "utf8") : null).toBe(before);
  });
});
