// 시스템 화면의 글자(diag-bundle 명세 "화면", 그려 둔 보드 sys-b, Main, sys-m, sys-del, 티켓 13). 가장 최근 묶음의 점검 결과 상자와
// 목록 줄, 목록 아래의 글을 짓는다. 화면이 서버 요청을 모르게 이 파일은 값만 받아 글자를 돌려준다.
//
// 점검은 일곱이고 이름의 차례가 정해져 있다(명세 "점검과 결과 코드"). 이름을 모르는 점검은 서버가 넘기므로 보이지 않고(너그러운
// 읽기), 아는 일곱 가운데 `checks` 에 없는 점검은 '확인 못 함'으로 센다. 점검을 더한 다음 릴리스가 앞 릴리스의 묶음을 읽을
// 때나 티켓 사이의 dev 가 쓴 묶음을 읽을 때, 빠진 점검이 정상처럼 보이지 않게 하려는 것이다. 시각과 크기의 표기는 백업 화면의
// 것을 그대로 쓴다.

import type { DiagnosticBundle, DiagnosticCheck } from "../api/diagnostics";
import { backupSize, backupWhen } from "./backups";

/** 점검 이름의 차례(`checks` 의 `name` 값). 상자의 줄과 아래 줄이 이 차례를 따른다. */
export const CHECK_ORDER = [
  "database",
  "migration",
  "index",
  "embedding",
  "reranker",
  "sources",
  "admin_page",
] as const;

type CheckName = (typeof CHECK_ORDER)[number];

/** 점검의 화면 이름. */
const CHECK_TITLE: Readonly<Record<CheckName, string>> = {
  database: "데이터베이스 연결",
  migration: "마이그레이션",
  index: "색인",
  embedding: "임베딩 서버",
  reranker: "리랭커",
  sources: "원천 폴더",
  admin_page: "관리자 페이지 컨테이너",
};

/** 빠진 점검의 원인 자리에 적는 글. */
const MISSING_CAUSE = "이 묶음에는 이 점검의 결과가 없습니다.";

/** 줄의 갈래. 빠진 점검(`missing`)은 확인 못 함인 줄과 같은 모양이고 원인 문장만 다르다. */
export type CheckKind = "problem" | "unchecked" | "missing";

/** 상자의 줄 하나. */
export interface CheckLine {
  readonly key: CheckName;
  readonly title: string;
  readonly kind: CheckKind;
  /** 결과 코드. 문제인 줄만 보이고 나머지는 null 이다. */
  readonly code: string | null;
  /** 원인 문장. 서버가 준 글이고 백틱 표기는 `splitBackticks` 가 가른다. */
  readonly cause: string;
}

/** 상자 머리의 표지. 표지 셋의 상태와 글이다. */
export interface ResultBadge {
  readonly state: "problem" | "unchecked" | "ok";
  readonly label: string;
}

/** 가장 최근 묶음의 점검 결과를 화면의 글로 바꾼 것. */
export interface LatestResult {
  readonly badge: ResultBadge;
  /** 문제인 점검과 확인 못 함인 점검. 점검의 차례다. */
  readonly lines: readonly CheckLine[];
  /** 줄 아래의 글. 정상인 점검과 쓰지 않는 점검을 적고, 둘 다 없으면 null 이다. */
  readonly foot: string | null;
  /** 쓰지 않는 점검의 문장("리랭커는 쓰지 않습니다."). 없으면 null 이다. 모두 정상인 문장 끝에도 붙는다. */
  readonly unused: string | null;
}

/** 받침이 있는 글자인가. 한글 음절이 아니면 없는 것으로 본다. */
function hasFinalConsonant(text: string): boolean {
  const code = text.codePointAt(text.length - 1);
  if (code === undefined || code < 0xac00 || code > 0xd7a3) {
    return false;
  }
  return (code - 0xac00) % 28 !== 0;
}

/** 주어 자리의 조사. 받침이 있으면 `은`, 없으면 `는`. */
function topic(name: string): string {
  return hasFinalConsonant(name) ? "은" : "는";
}

/** 점검 하나의 줄. 상태가 정상이나 쓰지 않음이면 null 이다. */
function lineOf(name: CheckName, found: DiagnosticCheck | undefined): CheckLine | null {
  const title = CHECK_TITLE[name];
  if (found === undefined) {
    return { key: name, title, kind: "missing", code: null, cause: MISSING_CAUSE };
  }
  if (found.status === "problem") {
    return { key: name, title, kind: "problem", code: found.code, cause: found.message };
  }
  if (found.status === "unchecked") {
    return { key: name, title, kind: "unchecked", code: null, cause: found.message };
  }
  return null;
}

/**
 * `checks` 를 상자가 그릴 값으로 바꾼다. 같은 이름이 둘이면 앞의 것을 쓴다. 표지는 문제가 있으면 그 수(`문제 N`), 문제는 없고
 * 확인 못 함이 있으면 그 수(`확인 못 함 N`, 빠진 점검 포함), 둘 다 없으면 `정상` 이다.
 */
export function latestResult(checks: readonly DiagnosticCheck[]): LatestResult {
  const lines: CheckLine[] = [];
  const normal: string[] = [];
  const unusedTitles: string[] = [];
  for (const name of CHECK_ORDER) {
    const found = checks.find((one) => one.name === name);
    const line = lineOf(name, found);
    if (line !== null) {
      lines.push(line);
    } else if (found?.status === "ok") {
      normal.push(CHECK_TITLE[name]);
    } else {
      unusedTitles.push(CHECK_TITLE[name]);
    }
  }
  const problems = lines.filter((line) => line.kind === "problem").length;
  const badge: ResultBadge =
    problems > 0
      ? { state: "problem", label: `문제 ${String(problems)}` }
      : lines.length > 0
        ? { state: "unchecked", label: `확인 못 함 ${String(lines.length)}` }
        : { state: "ok", label: "정상" };
  const lastNormal = normal.at(-1);
  const unused =
    unusedTitles.length === 0
      ? null
      : unusedTitles.map((title) => `${title}${topic(title)} 쓰지 않습니다.`).join(" ");
  const parts = [
    lastNormal === undefined ? null : `${normal.join(", ")}${topic(lastNormal)} 정상입니다.`,
    unused,
  ].filter((part) => part !== null);
  return { badge, lines, foot: parts.length === 0 ? null : parts.join(" "), unused };
}

/**
 * 모두 정상일 때의 문장을 생성 시각의 앞과 뒤로 나눈 것. 시각은 고정폭 글자로 사이에 들어가서 문장을 둘로 쪼갠다.
 * `앞 + 시각 + 뒤` 가 문장이고, 쓰지 않는 점검이 있으면 그 문장이 뒤에 붙는다.
 */
export function allOkParts(unused: string | null): readonly [string, string] {
  const tail = ")은 점검이 모두 정상입니다.";
  return ["가장 최근 묶음(", unused === null ? tail : `${tail} ${unused}`];
}

/** 원인 문장의 한 토막. `code` 가 참이면 고정폭 글자다. */
export interface CauseSegment {
  readonly text: string;
  readonly code: boolean;
}

/**
 * 원인 문장을 백틱 쌍을 기준으로 가른다. 쌍으로 싼 부분만 고정폭 토막이 되고 백틱은 토막에 들지 않는다. 짝이 없는 백틱은 글자
 * 그대로 남고, 빈 쌍(``` `` ```)은 아무것도 남기지 않는다.
 */
export function splitBackticks(text: string): readonly CauseSegment[] {
  const segments: CauseSegment[] = [];
  let rest = text;
  for (;;) {
    const open = rest.indexOf("`");
    const close = open < 0 ? -1 : rest.indexOf("`", open + 1);
    if (close < 0) {
      break;
    }
    if (open > 0) {
      segments.push({ text: rest.slice(0, open), code: false });
    }
    if (close > open + 1) {
      segments.push({ text: rest.slice(open + 1, close), code: true });
    }
    rest = rest.slice(close + 1);
  }
  if (rest !== "") {
    segments.push({ text: rest, code: false });
  }
  return segments;
}

/** 생성 방법의 글. `screen` 은 "화면", `command` 는 "명령" 이다. */
export function bundleVia(via: DiagnosticBundle["created_via"]): string {
  return via === "screen" ? "화면" : "명령";
}

/** 목록 줄의 값. 화면이 쓰는 글자로 바꾼 것이다. 이름은 내려받기와 삭제가 쓰는 파일 이름 그대로다. */
export interface BundleRow {
  readonly name: string;
  readonly when: string;
  readonly via: string;
  readonly size: string;
}

export function bundleRow(bundle: DiagnosticBundle, timezone: string): BundleRow {
  return {
    name: bundle.name,
    when: backupWhen(bundle.created_at, timezone),
    via: bundleVia(bundle.created_via),
    size: backupSize(bundle.size_bytes),
  };
}

/** 목록 아래의 글. 남길 개수는 응답의 `retention` 이다. */
export function retentionNote(retention: number): string {
  return `최근 ${String(retention)}개까지 남깁니다. 새로 생성하면 가장 오래된 것부터 삭제합니다. 명령으로 생성한 묶음도 함께 셉니다.`;
}
