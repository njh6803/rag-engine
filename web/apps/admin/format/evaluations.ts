// 검색 평가 화면이 보이는 글과, 주소에 실은 거르기를 정하는 규칙(eval-screen 명세 "화면", 티켓 07).

import type {
  Evidence,
  EvidenceKind,
  EvidenceProblem,
  NeedsCheck,
  QueryFilter,
  QueryStyle,
} from "../api/evaluations";
import { count } from "./time";

/** 문체의 이름. */
export const STYLE_LABEL: Record<QueryStyle, string> = {
  sentence: "문장형",
  keyword: "키워드형",
};

/** 기대 근거를 정하는 방식의 이름. */
export const KIND_LABEL: Record<EvidenceKind, string> = {
  passage: "문서와 글귀",
  page: "문서와 쪽",
  document: "문서만",
};

/** 지식베이스를 알 수 없을 때의 이름. */
const UNNAMED_KNOWLEDGE_BASE = "지식베이스";

/** 알림에 적는 까닭 한 조각. 뒤에 "이 N건" 이 붙는다. */
const PHRASE: Record<EvidenceProblem, (knowledgeBase: string) => string> = {
  document_not_found: () => "문서를 찾지 못한 것",
  document_deleted: () => "문서가 삭제된 것",
  passage_not_in_document: () => "글귀가 문서에 없는 것",
  page_not_in_document: () => "쪽이 문서에 없는 것",
  document_not_in_knowledge_base: (knowledgeBase) =>
    `최근에 돌린 ${knowledgeBase}에 없는 문서를 가리키는 것`,
};

/** 위쪽 알림의 본문. 서버가 준 차례대로 까닭마다의 수를 적는다. */
export function needsCheckSentence(needsCheck: NeedsCheck): string {
  const knowledgeBase = needsCheck.knowledge_base?.name ?? UNNAMED_KNOWLEDGE_BASE;
  const reasons = needsCheck.problems
    .map((line) => `${PHRASE[line.problem](knowledgeBase)}이 ${count(line.query_count)}건`)
    .join(", ");
  return `${reasons}입니다. 기대 근거를 수정하거나 문서가 다시 들어올 때까지 지표에서 빠집니다.`;
}

/** 질의 줄의 기대 근거 아래에 보이는 말. `knowledgeBase` 는 까닭을 대어 본 지식베이스의 이름이다. */
export function problemSentence(problem: EvidenceProblem, knowledgeBase: string | null): string {
  switch (problem) {
    case "document_not_found":
      return "문서를 찾지 못했습니다";
    case "document_deleted":
      return "문서가 삭제됐습니다";
    case "passage_not_in_document":
      return "글귀가 문서에 없습니다";
    case "page_not_in_document":
      return "쪽이 문서에 없습니다";
    case "document_not_in_knowledge_base":
      return `${knowledgeBase ?? "최근에 돌린 지식베이스"}에 없는 문서입니다`;
  }
}

/** 질의 줄의 기대 근거 방식. 쪽 방식은 쪽도 적는다. */
export function methodLabel(evidence: Evidence): string {
  return evidence.kind === "page" && evidence.page !== null
    ? `${KIND_LABEL.page}, ${String(evidence.page)}쪽`
    : KIND_LABEL[evidence.kind];
}

/**
 * 질의 줄에 보일 기대 근거와 숨긴 수. 첫 근거를 늘 보이고, 지금 문서와 맞지 않는 근거는 모두 보인다(어느 근거가 확인할
 * 것인지 알 수 있게).
 */
export function shownEvidence(evidence: readonly Evidence[]): {
  readonly shown: readonly Evidence[];
  readonly hidden: number;
} {
  const shown = evidence.filter((line, index) => index === 0 || line.problem !== null);
  return { shown, hidden: evidence.length - shown.length };
}

/** 꼬리표 칸의 글(쉼표로 나눠 적는다). 앞뒤 공백을 떼고 빈 것과 겹친 것을 뺀다. */
export function tagsIn(text: string): string[] {
  const tags = text
    .split(",")
    .map((tag) => tag.trim())
    .filter((tag) => tag !== "");
  return [...new Set(tags)];
}

/** 아무것도 거르지 않는 조건. */
export const NO_FILTER: QueryFilter = {
  style: null,
  tag: null,
  untagged: false,
  kind: null,
  needsCheck: false,
};

/** 문체를 고르는 선택지. 거르기와 질의의 창이 함께 쓴다. */
export const STYLE_OPTIONS: ReadonlyArray<{ readonly value: QueryStyle; readonly label: string }> =
  [
    { value: "sentence", label: STYLE_LABEL.sentence },
    { value: "keyword", label: STYLE_LABEL.keyword },
  ];

export function isQueryStyle(value: string): value is QueryStyle {
  return value === "sentence" || value === "keyword";
}

export function isEvidenceKind(value: string): value is EvidenceKind {
  return value === "passage" || value === "page" || value === "document";
}

/**
 * 주소의 질의 인자에서 거르기를 읽는다. 모르는 문체와 방식, 비었거나 쉼표가 든 꼬리표(꼬리표에는 쉼표를 쓸 수 없다)는 거르지
 * 않는다. 쓰인 적 없는 꼬리표는 그대로 걸러 빈 목록이 된다.
 */
export function filterFrom(url: URL): QueryFilter {
  const params = url.searchParams;
  const style = params.get("style") ?? "";
  const kind = params.get("kind") ?? "";
  const untagged = params.get("untagged") === "true";
  const tag = params.get("tag");
  return {
    style: isQueryStyle(style) ? style : null,
    tag: untagged || tag === null || tag === "" || tag.includes(",") ? null : tag,
    untagged,
    kind: isEvidenceKind(kind) ? kind : null,
    needsCheck: params.get("needs_check") === "true",
  };
}

/** 거르기를 주소의 질의 인자에 쓴다. 거르지 않는 칸은 지운다. 다른 인자는 그대로 둔다. */
export function filterParams(params: URLSearchParams, filter: QueryFilter): void {
  const values: ReadonlyArray<readonly [string, string | null]> = [
    ["style", filter.style],
    ["tag", filter.tag],
    ["untagged", filter.untagged ? "true" : null],
    ["kind", filter.kind],
    ["needs_check", filter.needsCheck ? "true" : null],
  ];
  for (const [name, value] of values) {
    if (value === null) {
      params.delete(name);
    } else {
      params.set(name, value);
    }
  }
}
