/**
 * pdf.js 뷰어(배포 zip)를 내려받아 관리자 페이지의 정적 파일 자리(`apps/admin/public/pdfjs/`)에 푼다(admin 18, tech.md).
 * 푼 파일은 커밋하지 않고(`.gitignore`) 개발 환경을 차릴 때(README)와 관리자 페이지 이미지의 짓기 단계
 * (`deploy/images/admin.Dockerfile`)와 브라우저 시험(e2e)을 도는 CI 가 이 스크립트로 받는다.
 *
 * - 버전과 sha256 을 코드에 고정한다. 받은 파일의 sha256 이 다르면 아무것도 쓰지 않고 실패한다. 버전을 올릴 때는 상수 둘을 같이
 *   고치고, 아래 패치 단계가 맞는 자리를 찾지 못하면 실패하므로 뷰어의 모양이 바뀐 것을 그 자리에서 안다.
 * - 외부 꾸러미 없이 Node 내장(`node:zlib`)만 쓴다. zip 을 푸는 일이 이 파일 하나에만 쓰여 의존성을 더하지 않는다. 풀 때 이름이 바깥을
 *   가리키는 줄(`..`, 절대 경로, 역빗금)과 암호화·zip64 항목은 거절하고, 항목마다 크기와 CRC 를 맞대어 본다.
 * - 풀면서 둘을 바꾼다. 소스 지도(`*.map`)와 견본 PDF(`compressed.tracemonkey-pldi-09.pdf`)는 풀지 않고, `web/viewer.html` 에
 *   우리 가드(`pdfjs/guard.js`, 같은 폴더의 `web/guard.js` 로 복사)를 뷰어 스크립트보다 먼저 싣는다. 가드는 뷰어가 PDF 안의
 *   스크립트를 돌리지 않게 하고 `file=` 로 원본 경로 밖의 주소가 오면 뷰어를 열지 않는다(티켓 18 Comments 의 pdf.js 확인).
 * - 이미 같은 버전과 같은 가드로 풀려 있으면(`.installed` 표지) 받지 않고 끝낸다. `--force` 는 다시 받는다.
 *
 * 사용: node tools/fetch-pdfjs.ts [--force] [--zip <내려받아 둔 zip 의 경로>]. `--zip` 도 sha256 을 맞대어 본다.
 */

import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, renameSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join, posix, resolve } from "node:path";
import { crc32, inflateRawSync } from "node:zlib";

export const PDFJS_VERSION = "6.5.438";
export const PDFJS_URL = `https://github.com/mozilla/pdf.js/releases/download/v${PDFJS_VERSION}/pdfjs-${PDFJS_VERSION}-dist.zip`;
export const PDFJS_SHA256 = "fcbe9ba21d9911843e3502adc178a7f549a524a4055f887bedc942e5490c6ba1";

const WEB = dirname(import.meta.dirname);
export const TARGET = join(WEB, "apps", "admin", "public", "pdfjs");
export const GUARD_SOURCE = join(WEB, "apps", "admin", "pdfjs", "guard.js");
const MARKER = ".installed";

/** 풀지 않는 파일. 소스 지도와 뷰어가 기본으로 여는 견본 PDF 다. */
const SKIPPED = [/\.map$/u, /(^|\/)compressed\.tracemonkey-pldi-09\.pdf$/u];

/** 가드를 싣는 자리. 뷰어 스크립트(모듈)보다 앞이어야 하고, 이 글이 한 번만 있어야 한다. */
export const GUARD_ANCHOR = '<script src="../build/pdf.mjs" type="module"></script>';
export const GUARD_TAG = '<script src="guard.js"></script>';

export interface ZipEntry {
  readonly name: string;
  readonly data: Buffer;
}

const END_SIGNATURE = 0x06054b50;
const CENTRAL_SIGNATURE = 0x02014b50;
const LOCAL_SIGNATURE = 0x04034b50;
const END_FIXED_SIZE = 22;
const ZIP64_MARK = 0xffffffff;

function need(condition: boolean, message: string): asserts condition {
  if (!condition) {
    throw new Error(`zip 을 읽지 못했다: ${message}`);
  }
}

/** 항목 이름이 풀 자리 안에 머무는가. 바깥을 가리키는 이름은 거절한다. */
export function isSafeName(name: string): boolean {
  if (name === "" || name.includes("\\") || name.includes("\0") || name.startsWith("/")) {
    return false;
  }
  if (/^[A-Za-z]:/u.test(name)) {
    return false;
  }
  return !name.split("/").some((part) => part === "..");
}

/** zip 을 푼다. 폴더 항목은 건너뛴다. 압축은 저장(0)과 deflate(8)만 받는다. */
export function unzip(zip: Buffer): ZipEntry[] {
  let end = -1;
  for (
    let at = zip.length - END_FIXED_SIZE;
    at >= 0 && at >= zip.length - END_FIXED_SIZE - 0xffff;
    at -= 1
  ) {
    if (zip.readUInt32LE(at) === END_SIGNATURE) {
      end = at;
      break;
    }
  }
  need(end >= 0, "끝 기록이 없다");
  const count = zip.readUInt16LE(end + 10);
  const centralOffset = zip.readUInt32LE(end + 16);
  need(count !== 0xffff && centralOffset !== ZIP64_MARK, "zip64 는 받지 않는다");

  const entries: ZipEntry[] = [];
  let at = centralOffset;
  for (let index = 0; index < count; index += 1) {
    need(zip.readUInt32LE(at) === CENTRAL_SIGNATURE, "중앙 목록이 어긋났다");
    const flags = zip.readUInt16LE(at + 8);
    const method = zip.readUInt16LE(at + 10);
    const crc = zip.readUInt32LE(at + 16);
    const compressedSize = zip.readUInt32LE(at + 20);
    const size = zip.readUInt32LE(at + 24);
    const nameLength = zip.readUInt16LE(at + 28);
    const extraLength = zip.readUInt16LE(at + 30);
    const commentLength = zip.readUInt16LE(at + 32);
    const localOffset = zip.readUInt32LE(at + 42);
    const name = zip.toString("utf8", at + 46, at + 46 + nameLength);
    at += 46 + nameLength + extraLength + commentLength;

    need((flags & 1) === 0, `${name} 은 암호화돼 있다`);
    need(compressedSize !== ZIP64_MARK && size !== ZIP64_MARK, "zip64 는 받지 않는다");
    need(isSafeName(name), `이름이 바깥을 가리킨다(${name})`);
    if (name.endsWith("/")) {
      continue;
    }
    need(zip.readUInt32LE(localOffset) === LOCAL_SIGNATURE, `${name} 의 본문 머리가 어긋났다`);
    const start =
      localOffset + 30 + zip.readUInt16LE(localOffset + 26) + zip.readUInt16LE(localOffset + 28);
    const packed = zip.subarray(start, start + compressedSize);
    need(method === 0 || method === 8, `${name} 의 압축 방식(${String(method)})을 모른다`);
    const data = method === 0 ? Buffer.from(packed) : inflateRawSync(packed);
    need(data.length === size, `${name} 의 크기가 맞지 않는다`);
    need(crc32(data) === crc, `${name} 의 CRC 가 맞지 않는다`);
    entries.push({ name, data });
  }
  return entries;
}

/** 풀 항목. 소스 지도와 견본 PDF 를 뺀다. */
export function selectEntries(entries: readonly ZipEntry[]): ZipEntry[] {
  return entries.filter((entry) => !SKIPPED.some((pattern) => pattern.test(entry.name)));
}

/** 뷰어 페이지에 가드 스크립트를 싣는다. 싣는 자리가 정확히 하나가 아니면 던진다(뷰어의 모양이 바뀐 것이다). */
export function patchViewerHtml(html: string): string {
  const found = html.split(GUARD_ANCHOR).length - 1;
  if (found !== 1) {
    throw new Error(
      `viewer.html 에서 가드를 싣는 자리(${GUARD_ANCHOR})가 ${String(found)}곳이다. 정확히 한 곳이어야 한다. pdf.js 를 올렸다면 이 자리를 다시 본다.`,
    );
  }
  return html.replace(GUARD_ANCHOR, `${GUARD_TAG}\n${GUARD_ANCHOR}`);
}

function sha256Of(data: Buffer | string): string {
  return createHash("sha256").update(data).digest("hex");
}

/** 푼 결과의 표지에 적는 글. 버전과 zip 의 sha256, 가드 파일의 sha256 이다. 셋이 같으면 다시 받지 않는다. */
export function markerText(guard: string): string {
  return `${PDFJS_VERSION} ${PDFJS_SHA256} ${sha256Of(guard)}\n`;
}

/** 받은 zip 이 고정한 sha256 과 같은지 보고, 다르면 던진다. */
export function verifyZip(zip: Buffer): void {
  const actual = sha256Of(zip);
  if (actual !== PDFJS_SHA256) {
    throw new Error(
      `pdf.js 배포 파일의 sha256 이 고정한 값과 다르다. 고정 ${PDFJS_SHA256}, 받은 것 ${actual}. 아무것도 쓰지 않았다.`,
    );
  }
}

/** 풀 파일의 목록을 만든다(이름, 내용). 뷰어 페이지를 고치고 가드를 더한다. */
export function planFiles(entries: readonly ZipEntry[], guard: string): ZipEntry[] {
  const files = selectEntries(entries).map((entry) =>
    entry.name === "web/viewer.html"
      ? {
          name: entry.name,
          data: Buffer.from(patchViewerHtml(entry.data.toString("utf8")), "utf8"),
        }
      : entry,
  );
  if (!files.some((file) => file.name === "web/viewer.html")) {
    throw new Error("zip 에 web/viewer.html 이 없다");
  }
  return [...files, { name: "web/guard.js", data: Buffer.from(guard, "utf8") }];
}

/** 파일들을 `target` 아래에 쓴다. 임시 폴더에 쓰고 바꿔 끼우므로, 도중에 실패해도 앞의 결과가 반쯤 남지 않는다. */
export function writeFiles(files: readonly ZipEntry[], target: string, marker: string): void {
  const root = resolve(target);
  const staging = `${root}.partial`;
  rmSync(staging, { recursive: true, force: true });
  for (const file of files) {
    const path = resolve(staging, ...file.name.split("/"));
    if (!path.startsWith(`${staging}${posix.sep}`) && !path.startsWith(`${staging}\\`)) {
      throw new Error(`풀 자리 밖을 가리키는 이름이다: ${file.name}`);
    }
    mkdirSync(dirname(path), { recursive: true });
    writeFileSync(path, file.data);
  }
  writeFileSync(join(staging, MARKER), marker);
  rmSync(root, { recursive: true, force: true });
  renameSync(staging, root);
}

export interface InstallOptions {
  readonly force: boolean;
  /** 내려받아 둔 zip 의 경로. 없으면 `PDFJS_URL` 에서 받는다. */
  readonly zipPath: string | null;
  readonly target?: string;
}

/** 이미 같은 버전이 풀려 있는가. */
export function isInstalled(target: string, guard: string): boolean {
  const marker = join(target, MARKER);
  return existsSync(marker) && readFileSync(marker, "utf8") === markerText(guard);
}

async function readZip(zipPath: string | null): Promise<Buffer> {
  if (zipPath !== null) {
    return readFileSync(zipPath);
  }
  const response = await fetch(PDFJS_URL);
  if (!response.ok) {
    throw new Error(`pdf.js 배포 파일을 받지 못했다: ${String(response.status)} ${PDFJS_URL}`);
  }
  return Buffer.from(await response.arrayBuffer());
}

/** 받아서 풀고 돌려준다. 이미 풀려 있으면 `"already"`, 새로 풀었으면 `"installed"`. */
export async function install({
  force,
  zipPath,
  target = TARGET,
}: InstallOptions): Promise<"already" | "installed"> {
  const guard = readFileSync(GUARD_SOURCE, "utf8");
  if (!force && isInstalled(target, guard)) {
    return "already";
  }
  const zip = await readZip(zipPath);
  verifyZip(zip);
  writeFiles(planFiles(unzip(zip), guard), target, markerText(guard));
  return "installed";
}

function parse(argv: readonly string[]): InstallOptions {
  const zipIndex = argv.indexOf("--zip");
  const zipPath = zipIndex < 0 ? null : (argv[zipIndex + 1] ?? null);
  if (zipIndex >= 0 && zipPath === null) {
    throw new Error("--zip 뒤에 zip 파일의 경로를 준다");
  }
  return { force: argv.includes("--force"), zipPath };
}

if (import.meta.main) {
  install(parse(process.argv.slice(2))).then(
    (outcome) => {
      console.log(
        outcome === "already"
          ? `pdf.js ${PDFJS_VERSION} 은 이미 ${TARGET} 에 있다`
          : `pdf.js ${PDFJS_VERSION} 을 ${TARGET} 에 풀었다`,
      );
    },
    (error: unknown) => {
      console.error(error instanceof Error ? error.message : String(error));
      process.exitCode = 1;
    },
  );
}
