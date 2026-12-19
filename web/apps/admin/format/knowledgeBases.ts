// 지식베이스 화면이 서버의 값을 화면의 말로 가르는 규칙(group-kb 명세 "화면"의 오류 문장 표와 "리랭커와 최소 점수", 티켓 06, 그려 둔
// 보드 kb-list, kb-page, kb-create, kb-reindex). 서버의 422 는 칸의 위치(`loc`)를 싣고, 서버가 준 `msg` 는 영어일 수 있어 화면에
// 그대로 보이지 않는다. 문장은 명세가 정한 것이다.

import { describeFailure, type RequestFailure } from "../api/failure";
import type {
  CreateKnowledgeBaseBody,
  Installation,
  KnowledgeBaseDetail,
  KnowledgeBaseGroup,
  KnowledgeBaseSummary,
  ReindexReason,
} from "../api/knowledgeBases";
import { DESCRIPTION_RULE, GROUP_DELETED, NAME_RULE } from "./groups";
import { withInstrumentParticle } from "./korean";

export { isUuidShape } from "./groups";

/** 사람의 말을 보일 칸. `rest` 는 칸을 가리지 못한 실패이고 창 위쪽의 위험 알림에 보인다. */
export interface KnowledgeBaseIssues {
  readonly name?: string;
  readonly description?: string;
  readonly groups?: string;
  readonly maxTokens?: string;
  readonly overlapTokens?: string;
  readonly minScore?: string;
  /** 리랭커 사용 스위치 아래에 보인다. 최소 점수 칸에도 위험 테두리가 선다. */
  readonly reranker?: string;
  readonly rest?: string;
}

export const NAME_TAKEN = "같은 이름의 지식베이스가 이미 있습니다.";
export const MAX_TOKENS_RULE = "64 이상 8192 이하의 숫자로 적습니다.";
export const OVERLAP_RULE = "0 이상이고 조각 최대 크기의 절반 이하인 숫자로 적습니다.";
export const MIN_SCORE_RULE = "0 이상 1 이하의 숫자로 적거나 비워 둡니다.";
export const MIN_SCORE_NEEDS_RERANKER =
  "최소 점수 기본값이 있는 지식베이스는 리랭커를 끌 수 없습니다. 최소 점수 기본값을 비우거나 리랭커를 켜 두세요.";
export const RERANKER_NOT_INSTALLED = "설치에 리랭커 서버가 없습니다.";
/** 창이나 화면을 연 사이 지식베이스가 삭제됐을 때(서버는 404 `knowledge_base_not_found`). */
export const KNOWLEDGE_BASE_DELETED = "이 지식베이스가 삭제되었습니다. 목록을 다시 확인하세요.";

/** 조각 최대 크기의 허용 범위. 서버가 422 로 막는 범위와 같다. */
export const MAX_TOKENS_LIMITS = { min: 64, max: 8192 } as const;

const FALLBACK = "입력한 값이 맞지 않습니다. 고쳐서 다시 하세요.";

/** 422 의 칸 하나. `loc` 에서 이 화면이 아는 칸 이름을 찾아 그 칸의 말을 정한다. */
function fieldIssue(loc: readonly (string | number)[]): KnowledgeBaseIssues {
  if (loc.includes("name")) {
    return { name: NAME_RULE };
  }
  if (loc.includes("description")) {
    return { description: DESCRIPTION_RULE };
  }
  if (loc.includes("max_tokens")) {
    return { maxTokens: MAX_TOKENS_RULE };
  }
  if (loc.includes("overlap_tokens")) {
    return { overlapTokens: OVERLAP_RULE };
  }
  if (loc.includes("min_score")) {
    return { minScore: MIN_SCORE_RULE };
  }
  return { rest: FALLBACK };
}

/** 실패를 칸마다의 말로 나눈다. 같은 칸의 말이 여럿이면 처음 것만 쓴다. */
export function issuesOf(failure: RequestFailure): KnowledgeBaseIssues {
  if (failure.issues.length > 0) {
    let found: KnowledgeBaseIssues = {};
    for (const issue of failure.issues) {
      found = { ...fieldIssue(issue.loc), ...found };
    }
    return found;
  }
  switch (failure.problem?.code) {
    case "knowledge_base_name_taken":
      return { name: NAME_TAKEN };
    case "min_score_requires_reranker":
      return { reranker: MIN_SCORE_NEEDS_RERANKER };
    case "reranker_not_installed":
      return { reranker: RERANKER_NOT_INSTALLED };
    case "group_not_found":
      return { groups: GROUP_DELETED };
    case "knowledge_base_not_found":
      return { rest: KNOWLEDGE_BASE_DELETED };
    default:
      return { rest: describeFailure(failure).message };
  }
}

/** 읽다가 없는 지식베이스로 알게 된 것인가(처음 읽을 때 없던 것도, 화면을 연 사이 삭제된 것도 같다). */
export function isGone(failure: RequestFailure | null): boolean {
  return failure?.problem?.code === "knowledge_base_not_found";
}

/** 지식베이스 하나 화면의 주소. */
export function knowledgeBaseHref(id: string): string {
  return `/knowledge-bases/${id}`;
}

// ---- 생성 창의 칸 ----

/** 생성 창이 다루는 칸의 값. 숫자 칸은 사람이 적는 글 그대로 든다. */
export interface KnowledgeBaseForm {
  readonly name: string;
  readonly description: string;
  /** 넣을 그룹의 UUID 들. */
  readonly groups: readonly string[];
  readonly strategy: string;
  readonly maxTokens: string;
  readonly overlapTokens: string;
  readonly rerankerEnabled: boolean;
  /** 비워 두면 최소 점수 기본값이 없다. */
  readonly minScore: string;
}

/** 생성 창의 처음 값. 청킹은 설치가 정한 처음 값이고, 리랭커 사용은 설치에 리랭커 서버가 있을 때 켜 둔다. */
export function initialForm(installation: Installation): KnowledgeBaseForm {
  return {
    name: "",
    description: "",
    groups: [],
    strategy: installation.default_chunking.strategy,
    maxTokens: String(installation.default_chunking.max_tokens),
    overlapTokens: String(installation.default_chunking.overlap_tokens),
    rerankerEnabled: installation.reranker_installed,
    minScore: "",
  };
}

/** 글이 0 이상의 정수 하나인가. 그렇다면 그 수를 돌려준다. */
function wholeNumber(text: string): number | null {
  return /^\d+$/u.test(text.trim()) ? Number(text.trim()) : null;
}

/** 최소 점수 칸의 글. 비어 있으면 null(값 없음), 0 이상 1 이하의 수이면 그 수, 아니면 undefined(맞지 않음)다. */
export function minScoreOf(text: string): number | null | undefined {
  const trimmed = text.trim();
  if (trimmed === "") {
    return null;
  }
  if (!/^\d*\.?\d+$/u.test(trimmed)) {
    return undefined;
  }
  const value = Number(trimmed);
  return value >= 0 && value <= 1 ? value : undefined;
}

/** 칸을 서버에 보내기 전에 화면이 먼저 본다(서버도 같은 범위로 422 를 낸다). 맞으면 요청 본문, 아니면 칸마다의 말이다. */
export function requestOf(
  form: KnowledgeBaseForm,
): { readonly body: CreateKnowledgeBaseBody } | { readonly issues: KnowledgeBaseIssues } {
  const name = form.name.trim();
  const maxTokens = wholeNumber(form.maxTokens);
  const overlapTokens = wholeNumber(form.overlapTokens);
  const minScore = minScoreOf(form.minScore);
  const maxOk =
    maxTokens !== null && maxTokens >= MAX_TOKENS_LIMITS.min && maxTokens <= MAX_TOKENS_LIMITS.max;
  // 조각 최대 크기가 맞지 않으면 그 절반을 알 수 없으므로 겹침은 0 이상의 정수인지만 본다.
  const overlapOk =
    overlapTokens !== null && (!maxOk || overlapTokens <= Math.floor(maxTokens / 2));
  const issues: KnowledgeBaseIssues = {
    ...(name === "" ? { name: NAME_RULE } : {}),
    ...(maxOk ? {} : { maxTokens: MAX_TOKENS_RULE }),
    ...(overlapOk ? {} : { overlapTokens: OVERLAP_RULE }),
    ...(minScore === undefined ? { minScore: MIN_SCORE_RULE } : {}),
  };
  if (
    Object.keys(issues).length > 0 ||
    maxTokens === null ||
    overlapTokens === null ||
    minScore === undefined
  ) {
    return { issues };
  }
  return {
    body: {
      name,
      description: form.description,
      groups: [...form.groups],
      chunking: {
        strategy: form.strategy,
        max_tokens: maxTokens,
        overlap_tokens: overlapTokens,
      },
      reranker_enabled: form.rerankerEnabled,
      min_score: minScore,
    },
  };
}

// ---- 목록과 하나 화면의 글 ----

const STRATEGY_LABELS: Readonly<Record<string, string>> = {
  structure_first: "구조 우선",
};

const STRATEGY_HELP: Readonly<Record<string, string>> = {
  structure_first: "제목·문단·표의 경계를 먼저 따라 자릅니다.",
};

/** 청킹 전략의 이름. 모르는 전략이면 서버가 준 이름 그대로다. */
export function strategyLabel(strategy: string): string {
  return STRATEGY_LABELS[strategy] ?? strategy;
}

/** 청킹 전략의 한 줄 풀이. 모르는 전략이면 null 이다. */
export function strategyHelp(strategy: string): string | null {
  return STRATEGY_HELP[strategy] ?? null;
}

/** 지식베이스 목록의 "든 그룹" 칸 글. 둘까지는 이름을 쉼표로 잇고 그 넘는 것은 "외 N" 으로 줄인다. 그룹이 없으면 빈 글이다. */
export function groupsText(groups: readonly Pick<KnowledgeBaseGroup, "name">[]): string {
  const names = groups.map((group) => group.name);
  const shown = names.slice(0, 2).join(", ");
  return names.length > 2 ? `${shown} 외 ${String(names.length - 2)}` : shown;
}

/** 최소 점수 기본값을 글로 쓴다. 비어 있으면 거르지 않는다는 뜻이다. */
export function minScoreText(minScore: number | null): string {
  return minScore === null ? "비어 있음" : String(minScore);
}

/** 임베딩 모델이 바뀐 까닭의 문장. 지식베이스 화면의 경고와 대시보드의 확인 필요가 같은 글을 쓴다. */
export const EMBEDDING_CHANGED_TEXT =
  "설치의 임베딩 모델이 바뀌었습니다. 재색인이 끝날 때까지 이 지식베이스의 검색이 실패하거나 맞지 않는 결과를 낼 수 있습니다.";

const REINDEX_REASON_TEXT = {
  embedding_changed: EMBEDDING_CHANGED_TEXT,
  chunking_settings_changed: "청킹 설정을 바꿨습니다.",
  chunker_changed: "새 릴리스가 조각 나누기를 바꿨습니다.",
  tokenizer_changed: "새 릴리스가 낱말 분석기를 바꿨습니다.",
  schema_changed: "새 릴리스가 색인 형식을 바꿨습니다.",
  no_current_version: "아직 색인 버전이 없습니다.",
} as const satisfies Record<ReindexReason, string>;

const REASON_ORDER: readonly ReindexReason[] = [
  "embedding_changed",
  "chunking_settings_changed",
  "chunker_changed",
  "tokenizer_changed",
  "schema_changed",
  "no_current_version",
];

/** 바뀐 청킹 값 하나("조각 최대 크기 512 → 768"). */
function changedValue(label: string, before: string | number, after: string | number): string {
  return `${label} ${String(before)} → ${String(after)}`;
}

/**
 * 지금 설정과 현재 판의 청킹을 견줘 바뀐 값을 적는다(`조각 최대 크기 512 → 768, 겹침 64 → 96`). 현재 판이 없거나 바뀐 값이 없으면
 * 빈 글이다(재색인 필요의 까닭이 청킹 설정이어도 서버가 계산하는 판 요소는 해시라 값이 같을 수 있다).
 */
export function chunkingChanges(
  knowledgeBase: Pick<KnowledgeBaseDetail, "settings" | "current_index_version">,
): string {
  const version = knowledgeBase.current_index_version;
  if (version === null) {
    return "";
  }
  const now = knowledgeBase.settings.chunking;
  const before = version.chunking;
  const changes = [
    now.strategy === before.strategy
      ? null
      : changedValue("청킹 전략", strategyLabel(before.strategy), strategyLabel(now.strategy)),
    now.max_tokens === before.max_tokens
      ? null
      : changedValue("조각 최대 크기", before.max_tokens, now.max_tokens),
    now.overlap_tokens === before.overlap_tokens
      ? null
      : changedValue("겹침", before.overlap_tokens, now.overlap_tokens),
  ].filter((change) => change !== null);
  return changes.join(", ");
}

/**
 * 지식베이스 하나 화면의 재색인 경고(화면 16)의 둘째 줄. 까닭마다 정해진 차례의 문장을 잇고, 청킹 설정이 바뀐 까닭에는 바뀐
 * 값을 괄호로 붙인다. 임베딩 모델이 바뀌었으면 그 문장이 검색이 어떻게 되는지까지 말하므로 "지금의 색인 버전으로 답합니다" 문장은
 * 붙이지 않는다. 검색이 멈춘 지식베이스(`search_blocked`)는 지금의 색인 버전으로도 답하지 못하므로 그 문장을 붙이지 않는다.
 * 재색인이 필요 없으면 null 이다.
 */
export function reindexWarningText(
  knowledgeBase: Pick<
    KnowledgeBaseDetail,
    "reindex_reasons" | "settings" | "current_index_version" | "search_blocked"
  >,
): string | null {
  const reasons = knowledgeBase.reindex_reasons;
  if (reasons.length === 0) {
    return null;
  }
  const changes = chunkingChanges(knowledgeBase);
  const sentences = REASON_ORDER.filter((reason) => reasons.includes(reason)).map((reason) =>
    reason === "chunking_settings_changed" && changes !== ""
      ? `청킹 설정을 바꿨습니다(${changes}).`
      : REINDEX_REASON_TEXT[reason],
  );
  const version = knowledgeBase.current_index_version;
  if (version !== null && !knowledgeBase.search_blocked && !reasons.includes("embedding_changed")) {
    sentences.push(
      `재색인하는 동안 검색은 지금의 ${withInstrumentParticle(`색인 버전 ${String(version.number)}`)} 답합니다.`,
    );
  }
  return sentences.join(" ");
}

/** 지식베이스 하나 화면의 현재 색인 버전 칸. 현재 판이 없으면 "아직 없음"이다. */
export function currentVersionText(
  knowledgeBase: Pick<KnowledgeBaseSummary, "current_index_version">,
): string {
  const version = knowledgeBase.current_index_version;
  return version === null ? "아직 없음" : String(version.number);
}

/** 이 지식베이스의 검색이 멈췄는가(최소 점수 기본값이 남았는데 설치에 리랭커가 없다). */
export function isSearchBlocked(
  knowledgeBase: Pick<KnowledgeBaseSummary, "search_blocked">,
): boolean {
  return knowledgeBase.search_blocked;
}

/** 재색인이 필요한 까닭에 임베딩 모델이나 차원이 든 지식베이스인가. 대시보드가 이 지식베이스를 지식베이스 화면으로 잇는다. */
export function isEmbeddingChanged(
  knowledgeBase: Pick<KnowledgeBaseSummary, "reindex_reasons">,
): boolean {
  return knowledgeBase.reindex_reasons.includes("embedding_changed");
}
