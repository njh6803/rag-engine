// 토큰 화면의 값 규칙(admin 명세 "토큰", 티켓 12). 목록에서 보일 토큰 거르기, 만료됨 판정, 지식베이스 범위의 글, 발급 창의 만료
// 시각 읽기다. 서버 요청은 모른다.

import type { ScopedKnowledgeBase, Token } from "../api/tokens";

/** 목록에 보일 토큰. 회수한 토큰은 뺀다. 만료된 토큰은 남겨 두고 화면이 표지를 단다(운영자가 보고 회수하거나 새로 발급한다). */
export function liveTokens(tokens: readonly Token[]): readonly Token[] {
  return tokens.filter((token) => token.revoked_at === null);
}

/** 만료 시각이 지났는가. 서버는 만료 시각과 같은 때부터 거부하므로 같은 때도 만료다. */
export function isExpired(token: Token, now: Date): boolean {
  return token.expires_at !== null && new Date(token.expires_at).getTime() <= now.getTime();
}

/** 범위를 가진 값. 목록의 토큰과 발급 응답이 모두 이 모양이다. */
interface Scoped {
  readonly knowledge_bases: readonly ScopedKnowledgeBase[];
}

/**
 * 토큰 범위를 이름이 있는 것과 삭제된 것으로 가른다. 지운 지식베이스는 UUID 만 남고 이름이 `null` 이다. 삭제는 토큰 범위에서
 * 지워지지 않고 UUID 로 남기 때문에, 화면이 "삭제된 지식베이스"로 알린다.
 */
export interface Scope {
  /** 이름이 있는 지식베이스의 이름들. 서버가 준 차례다. */
  readonly names: readonly string[];
  /** 삭제된 지식베이스의 UUID 들. */
  readonly deleted: readonly string[];
}

export function scopeOf(token: Scoped): Scope {
  const names: string[] = [];
  const deleted: string[] = [];
  for (const knowledgeBase of token.knowledge_bases) {
    if (knowledgeBase.name === null) {
      deleted.push(knowledgeBase.id);
    } else {
      names.push(knowledgeBase.name);
    }
  }
  return { names, deleted };
}

/** 삭제된 지식베이스를 가리키기만 하는 토큰인가. 이 토큰은 아무것도 찾지 못한다. */
export function pointsOnlyAtDeleted(token: Scoped): boolean {
  const { names, deleted } = scopeOf(token);
  return names.length === 0 && deleted.length > 0;
}

/** UUID 의 앞 열세 글자와 말줄임표. 목록에서 삭제된 지식베이스 하나를 알아볼 만큼만 보인다. */
export function shortId(id: string): string {
  return id.length > 13 ? `${id.slice(0, 13)}…` : id;
}

/**
 * 지식베이스 범위의 글. 비면 전부다. 삭제된 것이 하나뿐이고 이름 있는 것이 없으면 그 UUID 를 줄여 적고, 그 밖에는
 * "삭제된 지식베이스 N개" 로 센다.
 */
export function scopeText(token: Scoped): string {
  if (token.knowledge_bases.length === 0) {
    return "전부";
  }
  const { names, deleted } = scopeOf(token);
  const gone = deleted.length === 0 ? [] : [deletedText(names, deleted)];
  return [...names, ...gone].join(", ");
}

function deletedText(names: readonly string[], deleted: readonly string[]): string {
  const [only] = deleted;
  if (names.length === 0 && deleted.length === 1 && only !== undefined) {
    return `삭제된 지식베이스 ${shortId(only)}`;
  }
  return `삭제된 지식베이스 ${String(deleted.length)}개`;
}

/** 발급 창에 적은 만료 시각을 읽은 결과. */
export type Expiry =
  | { readonly kind: "none" }
  | { readonly kind: "at"; readonly iso: string }
  | { readonly kind: "invalid"; readonly message: string };

const SHAPE = /^(\d{4})-(\d{2})-(\d{2})(?: (\d{2}):(\d{2}))?$/;
const BAD_SHAPE = "만료 시각을 2027-05-31 00:00 꼴로 적으세요.";

/**
 * 만료 시각 칸의 글을 읽는다. 화면 시간대의 `2027-05-31 00:00`(날짜만 적으면 그날 00:00)이고 서버가 받는 시각으로 바꾼다. 비면
 * 만료가 없다. 없는 날짜(2월 31일)와 이미 지난 시각은 서버가 되돌리기 전에 이 칸에서 알린다.
 */
export function expiryOf(text: string, now: Date): Expiry {
  const trimmed = text.trim();
  if (trimmed === "") {
    return { kind: "none" };
  }
  const found = SHAPE.exec(trimmed);
  if (found === null) {
    return { kind: "invalid", message: BAD_SHAPE };
  }
  // 시각을 적지 않았으면 그 두 칸은 비어 있고 0 으로 읽는다.
  const [year, month, day, hour, minute] = [1, 2, 3, 4, 5].map((index) =>
    Number(found[index] ?? 0),
  );
  if (
    year === undefined ||
    month === undefined ||
    day === undefined ||
    hour === undefined ||
    minute === undefined
  ) {
    return { kind: "invalid", message: BAD_SHAPE };
  }
  const at = new Date(year, month - 1, day, hour, minute);
  // 월이나 일이 넘치면 Date 가 다음 달로 굴려 준다. 굴러 간 값은 적은 값과 달라 없는 날짜로 가른다.
  if (
    at.getFullYear() !== year ||
    at.getMonth() !== month - 1 ||
    at.getDate() !== day ||
    at.getHours() !== hour ||
    at.getMinutes() !== minute
  ) {
    return { kind: "invalid", message: BAD_SHAPE };
  }
  if (at.getTime() <= now.getTime()) {
    return { kind: "invalid", message: "이미 지난 시각입니다. 앞날의 시각을 적으세요." };
  }
  return { kind: "at", iso: at.toISOString() };
}
