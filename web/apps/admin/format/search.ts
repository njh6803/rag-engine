// 검색 시험의 값 규칙(admin 명세 "검색 시험", 티켓 14). 입력 칸의 글을 요청 본문으로 바꾸고, 서버가 거절한 까닭을 칸마다 사람의 말로
// 바꾸고, 점수와 걸린 시간을 글로 쓴다. 결과 수와 최소 점수는 숫자 모양만 보고 범위는 서버의 판정을 그대로 따른다(명세 "검색 시험":
// 최소 점수는 화면이 미리 막지 않는다). 서버가 준 `msg` 는 영어일 수 있어 화면에 그대로 보이지 않는다.

import type { RequestFailure } from "../api/failure";
import type { SearchBody } from "../api/search";

/** 지식베이스에 든 그룹 하나. 그룹 거르기의 고를 항목이다. */
export interface GroupChoice {
  readonly id: string;
  readonly name: string;
  readonly is_default: boolean;
  /** 그 그룹의 지워지지 않은 문서 수. 고르기 목록의 이름 옆에 보인다. */
  readonly document_count: number;
}

/** 고르기 칸의 지식베이스 하나. 사람에게는 이름이 보이고 서버에는 UUID 가 간다. `groups` 는 그 지식베이스에 든 그룹이다. */
export interface KnowledgeBaseChoice {
  readonly id: string;
  readonly name: string;
  readonly groups: readonly GroupChoice[];
}

/** 고른 지식베이스에 든 그룹만 남긴다. 지식베이스를 바꿨거나 그룹이 빠졌으면 그 그룹은 거르기에서 빠진다. */
export function groupsWithin(
  chosen: readonly string[],
  knowledgeBase: KnowledgeBaseChoice | undefined,
): readonly string[] {
  const present = new Set((knowledgeBase?.groups ?? []).map((group) => group.id));
  return chosen.filter((id) => present.has(id));
}

/** 입력 칸의 글. 모두 사람이 적은 그대로다. 단 `knowledgeBase` 는 이름이 아니라 고른 지식베이스의 UUID 다. */
export interface SearchDraft {
  readonly query: string;
  /** 고른 지식베이스의 UUID. 비어 있으면 아직 고르지 않은 것이다. */
  readonly knowledgeBase: string;
  /** 거를 그룹의 UUID 들. 비우면 그 지식베이스의 모든 그룹에서 찾는다. 지식베이스를 바꾸면 비운다. */
  readonly groups: readonly string[];
  /** 비우면 서버의 기본값이다. */
  readonly topK: string;
  /** 비우면 지식베이스의 기본값이다. */
  readonly minScore: string;
  /** `YYYY-MM-DD`. 비우면 거르지 않는다. */
  readonly after: string;
  readonly before: string;
}

export const EMPTY_DRAFT: SearchDraft = {
  query: "",
  knowledgeBase: "",
  groups: [],
  topK: "10",
  minScore: "",
  after: "",
  before: "",
};

/** 말을 보일 칸. `rest` 는 칸을 가리지 못한 것이고 화면 위의 알림에 보인다. */
export interface SearchIssues {
  readonly query?: string;
  readonly topK?: string;
  readonly minScore?: string;
  readonly after?: string;
  readonly before?: string;
  readonly rest?: string;
}

const FALLBACK = "입력한 값이 맞지 않습니다. 고쳐서 다시 하세요.";
const DATE_ISSUE = "날짜를 다시 고르세요.";
const INTEGER = /^[+-]?\d+$/u;
const DECIMAL = /^[+-]?(\d+\.?\d*|\.\d+)$/u;
const DAY = /^(\d{4})-(\d{2})-(\d{2})$/u;

/** 고른 날의 0시(브라우저 시간대)를 오프셋이 붙은 시각(UTC `Z`)으로 쓴다. 없는 날이면 null 이다. */
function startOfDay(text: string): string | null {
  const match = DAY.exec(text);
  if (match === null) {
    return null;
  }
  const [year, month, day] = [Number(match[1]), Number(match[2]), Number(match[3])];
  const at = new Date(year, month - 1, day);
  // 13월이나 40일은 날짜가 밀려 다른 날이 된다. 같은 날로 돌아오는 것만 받는다.
  if (at.getFullYear() !== year || at.getMonth() !== month - 1 || at.getDate() !== day) {
    return null;
  }
  return at.toISOString();
}

/**
 * 모양이 맞고 유한한 수인지. 아주 긴 자리(309자리 넘게)는 `Number()` 가 `Infinity` 가 되고 `JSON.stringify` 가 그것을 `null`
 * 로 바꿔 보내므로, 값이 조용히 기본값이 되지 않게 여기서 막는다.
 */
function isNumber(shape: RegExp, text: string): boolean {
  return shape.test(text) && Number.isFinite(Number(text));
}

/** 입력 칸을 요청 본문으로 바꾼다. 보낼 수 없는 칸이 있으면 요청 없이 그 칸의 말을 돌려준다. */
export function bodyOf(
  draft: SearchDraft,
): { readonly body: SearchBody } | { readonly issues: SearchIssues } {
  const topK = draft.topK.trim();
  const minScore = draft.minScore.trim();
  const after = draft.after === "" ? null : startOfDay(draft.after);
  const before = draft.before === "" ? null : startOfDay(draft.before);
  const issues: SearchIssues = {
    ...(draft.query.trim() === "" ? { query: "질문을 적으세요." } : {}),
    ...(draft.knowledgeBase === "" ? { rest: "찾을 지식베이스를 고르세요." } : {}),
    ...(topK !== "" && !isNumber(INTEGER, topK) ? { topK: "결과 수는 정수로 적으세요." } : {}),
    ...(minScore !== "" && !isNumber(DECIMAL, minScore)
      ? { minScore: "최소 점수는 숫자로 적으세요. 예: 0.5" }
      : {}),
    ...(draft.after !== "" && after === null ? { after: DATE_ISSUE } : {}),
    ...(draft.before !== "" && before === null ? { before: DATE_ISSUE } : {}),
  };
  if (Object.keys(issues).length > 0) {
    return { issues };
  }
  return {
    body: {
      query: draft.query,
      knowledge_base: draft.knowledgeBase,
      ...(draft.groups.length === 0 ? {} : { groups: [...draft.groups] }),
      ...(topK === "" ? {} : { top_k: Number(topK) }),
      ...(minScore === "" ? {} : { min_score: Number(minScore) }),
      ...(after === null ? {} : { updated_after: after }),
      ...(before === null ? {} : { updated_before: before }),
    },
  };
}

/** 422 의 칸 하나. `loc` 의 마지막이 서버가 가리킨 요청 칸의 이름이다. */
function fieldIssue(loc: readonly (string | number)[]): SearchIssues {
  switch (loc.at(-1)) {
    case "query":
      return { query: "질문을 적으세요." };
    case "top_k":
      return {
        topK: "결과 수가 허용 범위 밖입니다. 1 이상이고 서버가 정한 상한 이하인 정수로 적으세요.",
      };
    case "min_score":
      return {
        minScore:
          "최소 점수는 0 이상 1 이하의 수로 적으세요. 리랭커가 없는 지식베이스에는 쓸 수 없습니다.",
      };
    case "updated_after":
      return { after: DATE_ISSUE };
    case "updated_before":
      return { before: DATE_ISSUE };
    default:
      return { rest: FALLBACK };
  }
}

/** 서버가 거절한 까닭(422)을 칸마다의 말로 나눈다. 같은 칸의 말이 여럿이면 처음 것만 쓴다. 422 가 아니면 빈 값이다. */
export function issuesOfFailure(failure: RequestFailure): SearchIssues {
  let found: SearchIssues = {};
  for (const issue of failure.issues) {
    found = { ...fieldIssue(issue.loc), ...found };
  }
  return found;
}

/** 점수. 리랭크 점수는 0 과 1 사이라 둘째 자리까지, 리랭커가 없을 때의 점수는 작아서 셋째 자리까지 쓴다. */
export function scoreText(score: number): string {
  return score.toFixed(score >= 0.1 ? 2 : 3);
}

/** 결과 머리. 걸린 시간은 정수 밀리초다. */
export function resultsHeading(count: number, tookMs: number): string {
  return `결과 ${String(count)}건, ${String(Math.round(tookMs))}ms 걸림`;
}
