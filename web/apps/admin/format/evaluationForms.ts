// 검색 평가의 창이 다루는 칸의 값과, 그 값을 요청으로 바꾸고 서버의 거절을 칸마다의 말로 바꾸는 규칙(eval-screen 명세 "평가
// 세트", "오류 코드", 티켓 07). 서버의 422 는 칸의 위치(`loc`)를 싣고 서버가 준 `msg` 는 영어일 수 있어 화면에 그대로 보이지
// 않는다. 빈 칸과 글귀·쪽의 상한은 보내기 전에 알리고, 나머지 상한은 서버가 거절한 칸에 그 규칙을 알린다.

import {
  type EvaluationQuery,
  type EvidenceBody,
  type EvidenceKind,
  EvidenceRefusedFailure,
  type QueryBody,
  type QueryStyle,
  type SetFields,
} from "../api/evaluations";
import { describeFailure, type RequestFailure } from "../api/failure";
import { tagsIn } from "./evaluations";

export const SET_NAME_RULE = "이름은 1자 이상 100자 이하로 적습니다. 줄 바꿈은 쓸 수 없습니다.";
const SET_DESCRIPTION_RULE = "설명은 500자 이하로 적습니다.";
const QUERY_RULE = "질의는 1자 이상 1,000자 이하로 적습니다.";
const TAG_RULE = "꼬리표는 하나가 50자 이하이고 20개까지입니다.";
const FALLBACK = "입력한 값이 맞지 않습니다. 고쳐서 다시 하세요.";

/** 질의 하나에 기대 근거를 넣을 수 있는 수. */
export const MAX_EVIDENCE = 20;
// 서버의 도메인 규칙과 같은 상한이다. 글귀는 NFC 로 다듬고 앞뒤 빈칸을 뺀 글자(코드 포인트) 수다.
const PASSAGE_MAX_LENGTH = 2000;
const PAGE_MAX = 2_147_483_647;

/** 사람의 말을 보일 칸. `rest` 는 칸을 가리지 못한 실패이고 창 위쪽의 위험 알림에 보인다. */
export interface SetIssues {
  readonly name?: string;
  readonly description?: string;
  readonly rest?: string;
}

/** 이름 칸이 비었는가. 서버에 보내기 전에 화면이 먼저 알린다. */
export function setCheck(fields: SetFields): SetIssues | null {
  return fields.name.trim() === "" ? { name: SET_NAME_RULE } : null;
}

export function setIssuesOf(failure: RequestFailure): SetIssues {
  if (failure.issues.length > 0) {
    const loc = failure.issues[0]?.loc ?? [];
    if (loc.includes("name")) {
      return { name: SET_NAME_RULE };
    }
    return loc.includes("description") ? { description: SET_DESCRIPTION_RULE } : { rest: FALLBACK };
  }
  if (failure.problem?.code === "evaluation_set_name_taken") {
    return { name: describeFailure(failure).message };
  }
  return { rest: describeFailure(failure).message };
}

/** 기대 근거 한 덩어리의 칸. `id` 는 화면에서 덩어리를 가리는 번호다. */
export interface EvidenceForm {
  readonly id: number;
  readonly source: string;
  readonly key: string;
  readonly kind: EvidenceKind;
  readonly passage: string;
  readonly page: string;
}

export interface QueryForm {
  readonly query: string;
  /** 사람이 고른 문체. 고르지 않았으면 null 이고 서버가 추정한다. */
  readonly style: QueryStyle | null;
  /** 쉼표로 나눠 적은 꼬리표. */
  readonly tags: string;
  readonly evidence: readonly EvidenceForm[];
}

export function emptyEvidence(id: number): EvidenceForm {
  return { id, source: "", key: "", kind: "passage", passage: "", page: "" };
}

/** 저장된 질의를 칸의 값으로. 질의가 없으면(추가) 빈 근거 하나를 둔다. */
export function formOf(query: EvaluationQuery | null): QueryForm {
  if (query === null) {
    return { query: "", style: null, tags: "", evidence: [emptyEvidence(1)] };
  }
  return {
    query: query.query,
    // 추정한 값은 되돌려 보내지 않는다. 보내면 사람이 고른 값으로 굳는다.
    style: query.style_auto ? null : query.style,
    tags: query.tags.join(", "),
    evidence: query.evidence.map((line, index) => ({
      id: index + 1,
      source: line.source,
      key: line.key,
      kind: line.kind,
      passage: line.passage ?? "",
      page: line.page === null ? "" : String(line.page),
    })),
  };
}

/** 원천을 고르지 않은 덩어리는 첫 원천이 고른 것으로 보인다. */
export function sourceOf(evidence: EvidenceForm, sources: readonly string[]): string {
  return evidence.source === "" ? (sources[0] ?? "") : evidence.source;
}

/** 기대 근거 한 덩어리의 칸마다의 말. */
export interface EvidenceIssues {
  readonly source?: string;
  readonly key?: string;
  readonly passage?: string;
  readonly page?: string;
}

export interface QueryIssues {
  readonly query?: string;
  readonly tags?: string;
  /** 덩어리의 `id` 마다의 말. */
  readonly evidence?: ReadonlyMap<number, EvidenceIssues>;
  readonly rest?: string;
}

const PAGE_PATTERN = /^[1-9][0-9]*$/u;

function passageIssue(passage: string): string | null {
  const length = Array.from(passage.normalize("NFC").trim()).length;
  if (length === 0) {
    return "글귀를 적으세요.";
  }
  return length > PASSAGE_MAX_LENGTH ? "글귀는 2,000자 이하로 적습니다." : null;
}

function pageIssue(page: string): string | null {
  if (!PAGE_PATTERN.test(page.trim())) {
    return "쪽은 1 이상의 정수로 적습니다.";
  }
  return Number(page.trim()) > PAGE_MAX ? "쪽은 1 이상 2147483647 이하의 정수로 적습니다." : null;
}

/** 보내기 전에 화면이 알릴 수 있는 잘못. 없으면 null 이다. */
export function queryCheck(form: QueryForm, sources: readonly string[]): QueryIssues | null {
  const evidence = new Map<number, EvidenceIssues>();
  for (const line of form.evidence) {
    const passage = line.kind === "passage" ? passageIssue(line.passage) : null;
    const page = line.kind === "page" ? pageIssue(line.page) : null;
    const issues: EvidenceIssues = {
      ...(sourceOf(line, sources) === "" ? { source: "원천을 고르세요." } : {}),
      ...(line.key.trim() === "" ? { key: "문서 키를 적으세요." } : {}),
      ...(passage === null ? {} : { passage }),
      ...(page === null ? {} : { page }),
    };
    if (Object.keys(issues).length > 0) {
      evidence.set(line.id, issues);
    }
  }
  const query = form.query.trim() === "" ? "질의를 적으세요." : null;
  if (query === null && evidence.size === 0) {
    return null;
  }
  return { ...(query === null ? {} : { query }), evidence };
}

function evidenceBody(line: EvidenceForm, sources: readonly string[]): EvidenceBody {
  const target = { source: sourceOf(line, sources), key: line.key };
  switch (line.kind) {
    case "passage":
      return { kind: "passage", ...target, passage: line.passage };
    case "page":
      return { kind: "page", ...target, page: Number(line.page.trim()) };
    case "document":
      return { kind: "document", ...target };
  }
}

export function bodyOf(form: QueryForm, sources: readonly string[]): QueryBody {
  return {
    query: form.query.trim(),
    style: form.style,
    tags: tagsIn(form.tags),
    evidence: form.evidence.map((line) => evidenceBody(line, sources)),
  };
}

/** 저장을 거절한 까닭을 그 기대 근거의 칸에 보일 말. */
function refusal(code: string): EvidenceIssues | null {
  switch (code) {
    case "passage_not_in_document":
      return {
        passage: "이 글귀가 문서에 없습니다. 문서의 문장을 그대로 옮겨 적거나 방식을 바꾸세요.",
      };
    case "page_not_in_document":
      return { page: "이 쪽이 문서에 없습니다. 문서의 쪽 번호를 확인하거나 방식을 바꾸세요." };
    case "evidence_document_not_found":
      return {
        key: "그 원천에 이 키의 문서가 없거나 삭제됐습니다. 원천과 문서 키를 확인하세요.",
      };
    default:
      return null;
  }
}

const EVIDENCE_FIELDS = ["source", "key", "passage", "page"] as const;

/** 422 의 칸 하나를 화면의 칸으로. */
function fieldIssue(form: QueryForm, loc: readonly (string | number)[]): QueryIssues {
  if (loc.includes("evidence")) {
    const at = loc.indexOf("evidence");
    const index = loc[at + 1];
    const line = typeof index === "number" ? form.evidence[index] : undefined;
    const field = EVIDENCE_FIELDS.find((name) => name === loc[at + 2]);
    if (line !== undefined && field !== undefined) {
      return { evidence: new Map([[line.id, { [field]: FALLBACK }]]) };
    }
  }
  if (loc.includes("query")) {
    return { query: QUERY_RULE };
  }
  return loc.includes("tags") ? { tags: TAG_RULE } : { rest: FALLBACK };
}

export function queryIssuesOf(form: QueryForm, failure: RequestFailure): QueryIssues {
  if (failure instanceof EvidenceRefusedFailure) {
    const line = form.evidence[failure.evidenceIndex];
    const issues = refusal(failure.problem?.code ?? "");
    if (line !== undefined && issues !== null) {
      return { evidence: new Map([[line.id, issues]]) };
    }
  }
  const first = failure.issues[0];
  if (first !== undefined) {
    return fieldIssue(form, first.loc);
  }
  return { rest: describeFailure(failure).message };
}
