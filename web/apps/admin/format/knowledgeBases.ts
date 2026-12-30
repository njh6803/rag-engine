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
  UpdateKnowledgeBaseBody,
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
/** 리랭커 서버가 없는 설치에서 리랭커 사용이 켜진 채 기억된 지식베이스의 스위치 아래 글(명세 "리랭커와 최소 점수"). */
export const RERANKER_ON_BUT_NOT_INSTALLED =
  "설치에 리랭커 서버가 없어 지금은 리랭커 없이 검색합니다. 리랭커 서버를 다시 띄우면 이 설정대로 쓰입니다.";
/** 리랭커 서버가 없는 설치에 최소 점수 기본값이 남았을 때 그 칸 아래의 위험색 글. */
export const MIN_SCORE_BLOCKS_SEARCH =
  "설치에 리랭커 서버가 없어 이 값 때문에 검색이 멈춰 있습니다. 비우면 검색이 돌아옵니다.";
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

/** 그룹 넣기 창이 이미 든 그룹의 항목 옆에 보이는 글. */
export const ALREADY_IN = "이미 들어 있음";

/** 그룹 넣기 요청 하나의 실패. 실패한 그룹의 UUID 와 이름, 창에 보일 말이다. */
export interface AddGroupFailure {
  readonly groupId: string;
  readonly name: string;
  readonly message: string;
}

/**
 * 그룹 하나를 넣다 실패한 까닭의 말. 그 사이 그룹이나 지식베이스가 삭제됐으면 정해 둔 문장이고, 그 밖의 실패는 `describeFailure`
 * 의 말이다(오류 코드마다 정해 둔 문장, 화면이 모르는 코드는 서버가 준 제목과 문구, 응답이 없었으면 "서버에 닿지 못했습니다").
 */
export function addGroupMessage(failure: RequestFailure): string {
  switch (failure.problem?.code) {
    case "group_not_found":
      return GROUP_DELETED;
    case "knowledge_base_not_found":
      return KNOWLEDGE_BASE_DELETED;
    default:
      return describeFailure(failure).message;
  }
}

/**
 * 그룹을 빼다 실패한 까닭의 말. 그 사이 지식베이스가 삭제됐으면 정해 둔 문장이고, 그 밖의 실패는 `describeFailure` 의 말이다
 * (오류 코드마다 정해 둔 문장, 화면이 모르는 코드는 서버가 준 제목과 문구, 응답이 없었으면 "서버에 닿지 못했습니다").
 */
export function removeGroupMessage(failure: RequestFailure): string {
  return failure.problem?.code === "knowledge_base_not_found"
    ? KNOWLEDGE_BASE_DELETED
    : describeFailure(failure).message;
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

/**
 * 서버가 준 최소 점수를 칸의 글로 쓴다. 아주 작은 값(1e-7)을 `String`이 지수 꼴로 쓰면 `minScoreOf`가 맞지 않는 글로
 * 읽으므로 지수 없는 소수로 쓴다.
 */
export function minScoreFieldText(value: number): string {
  const plain = String(value);
  return plain.includes("e") ? value.toFixed(20).replace(/0+$/u, "") : plain;
}

/** 최소 점수를 읽는 자리의 글. 소수 둘째 자리로 맞추되, 저장된 값이 더 세밀하면 잘라 내지 않는다. */
export function minScoreText(value: number): string {
  const rounded = value.toFixed(2);
  return Number(rounded) === value ? rounded : minScoreFieldText(value);
}

/** 청킹 세 값의 요청 본문. */
type ChunkingBody = NonNullable<UpdateKnowledgeBaseBody["chunking"]>;

/** 청킹 세 칸을 서버에 보내기 전에 본다. 맞으면 세 값 묶음, 아니면 맞지 않는 칸의 말이다. */
function chunkingOf(
  strategy: string,
  maxText: string,
  overlapText: string,
): { readonly chunking: ChunkingBody } | { readonly issues: KnowledgeBaseIssues } {
  const maxTokens = wholeNumber(maxText);
  const overlapTokens = wholeNumber(overlapText);
  const maxOk =
    maxTokens !== null && maxTokens >= MAX_TOKENS_LIMITS.min && maxTokens <= MAX_TOKENS_LIMITS.max;
  // 조각 최대 크기가 맞지 않으면 그 절반을 알 수 없으므로 겹침은 0 이상의 정수인지만 본다.
  const overlapOk =
    overlapTokens !== null && (!maxOk || overlapTokens <= Math.floor(maxTokens / 2));
  if (!maxOk || !overlapOk) {
    return {
      issues: {
        ...(maxOk ? {} : { maxTokens: MAX_TOKENS_RULE }),
        ...(overlapOk ? {} : { overlapTokens: OVERLAP_RULE }),
      },
    };
  }
  return { chunking: { strategy, max_tokens: maxTokens, overlap_tokens: overlapTokens } };
}

/** 칸을 서버에 보내기 전에 화면이 먼저 본다(서버도 같은 범위로 422 를 낸다). 맞으면 요청 본문, 아니면 칸마다의 말이다. */
export function requestOf(
  form: KnowledgeBaseForm,
): { readonly body: CreateKnowledgeBaseBody } | { readonly issues: KnowledgeBaseIssues } {
  const name = form.name.trim();
  const minScore = minScoreOf(form.minScore);
  const chunking = chunkingOf(form.strategy, form.maxTokens, form.overlapTokens);
  const issues: KnowledgeBaseIssues = {
    ...(name === "" ? { name: NAME_RULE } : {}),
    ...("issues" in chunking ? chunking.issues : {}),
    ...(minScore === undefined ? { minScore: MIN_SCORE_RULE } : {}),
  };
  if (Object.keys(issues).length > 0 || "issues" in chunking || minScore === undefined) {
    return { issues };
  }
  return {
    body: {
      name,
      description: form.description,
      groups: [...form.groups],
      chunking: chunking.chunking,
      reranker_enabled: form.rerankerEnabled,
      min_score: minScore,
    },
  };
}

// ---- 설정 절의 칸(화면 20, 21) ----

/** 설정 절이 다루는 칸의 값. 숫자 칸은 사람이 적는 글 그대로 든다. 처음 값은 서버에서 마지막으로 읽은 값이다. */
export interface SettingsForm {
  readonly name: string;
  readonly description: string;
  readonly strategy: string;
  readonly maxTokens: string;
  readonly overlapTokens: string;
  readonly rerankerEnabled: boolean;
  /** 비어 있으면 최소 점수 기본값이 없다. */
  readonly minScore: string;
  /** 검색 평가의 LLM 판정이 이 지식베이스의 글을 설치 밖의 LLM 으로 보내도 되는가. */
  readonly llmExportAllowed: boolean;
}

/** 운영자가 고친 칸만 든다. 고치지 않은 칸은 서버에서 마지막으로 읽은 값이 그대로 보인다. */
export type SettingsEdits = Partial<SettingsForm>;

/** 서버에서 읽은 지식베이스의 칸 값. */
export function settingsFormOf(
  knowledgeBase: Pick<
    KnowledgeBaseDetail,
    "name" | "description" | "settings" | "llm_export_allowed"
  >,
): SettingsForm {
  const { settings } = knowledgeBase;
  return {
    name: knowledgeBase.name,
    description: knowledgeBase.description,
    strategy: settings.chunking.strategy,
    maxTokens: String(settings.chunking.max_tokens),
    overlapTokens: String(settings.chunking.overlap_tokens),
    rerankerEnabled: settings.reranker_enabled,
    minScore: settings.min_score === null ? "" : minScoreFieldText(settings.min_score),
    llmExportAllowed: knowledgeBase.llm_export_allowed,
  };
}

/** 화면에 보일 칸 값. 고친 칸은 고친 값이고, 나머지는 마지막으로 읽은 값이다. */
export function shownForm(baseline: SettingsForm, edits: SettingsEdits): SettingsForm {
  return { ...baseline, ...edits };
}

/**
 * 칸을 고친 뒤의 값에서 읽은 값과 다른 칸만 골라 담는다. 고치지 않은 칸을 담지 않으므로, 그사이 다른 운영자가 그 칸을 고쳐
 * 다음 읽기가 새 값을 가져오면 그 칸은 새 값으로 보이고 저장에도 실리지 않는다.
 */
export function editsOf(baseline: SettingsForm, form: SettingsForm): SettingsEdits {
  return {
    ...(form.name === baseline.name ? {} : { name: form.name }),
    ...(form.description === baseline.description ? {} : { description: form.description }),
    ...(form.strategy === baseline.strategy ? {} : { strategy: form.strategy }),
    ...(form.maxTokens === baseline.maxTokens ? {} : { maxTokens: form.maxTokens }),
    ...(form.overlapTokens === baseline.overlapTokens ? {} : { overlapTokens: form.overlapTokens }),
    ...(form.rerankerEnabled === baseline.rerankerEnabled
      ? {}
      : { rerankerEnabled: form.rerankerEnabled }),
    ...(form.minScore === baseline.minScore ? {} : { minScore: form.minScore }),
    ...(form.llmExportAllowed === baseline.llmExportAllowed
      ? {}
      : { llmExportAllowed: form.llmExportAllowed }),
  };
}

/** 고친 칸이 있는가. */
export function isEdited(edits: SettingsEdits): boolean {
  return Object.keys(edits).length > 0;
}

/**
 * 고친 칸을 요청 본문으로 만든다. 고친 칸만 싣고, 청킹은 세 값을 한 묶음으로 싣는다(하나만 고쳐도 셋을 함께 보낸다).
 * 최소 점수 기본값을 비웠으면 `min_score` 에 null 을 실어 값을 지우게 한다. 쓰기 전에 화면이 먼저 본 칸이 맞지 않으면
 * 요청 본문 대신 칸마다의 말을 돌려준다. 고친 값이 읽은 값과 같은 수이면(`0.30` 과 `0.3`) 싣지 않아, 본문이 빌 수 있다.
 */
export function updateRequestOf(
  baseline: SettingsForm,
  edits: SettingsEdits,
): { readonly body: UpdateKnowledgeBaseBody } | { readonly issues: KnowledgeBaseIssues } {
  const form = shownForm(baseline, edits);
  const name = form.name.trim();
  const minScore = minScoreOf(form.minScore);
  const chunkingEdited =
    edits.strategy !== undefined ||
    edits.maxTokens !== undefined ||
    edits.overlapTokens !== undefined;
  const chunking = chunkingEdited
    ? chunkingOf(form.strategy, form.maxTokens, form.overlapTokens)
    : null;
  const issues: KnowledgeBaseIssues = {
    ...(edits.name !== undefined && name === "" ? { name: NAME_RULE } : {}),
    ...(chunking !== null && "issues" in chunking ? chunking.issues : {}),
    ...(edits.minScore !== undefined && minScore === undefined ? { minScore: MIN_SCORE_RULE } : {}),
  };
  if (Object.keys(issues).length > 0) {
    return { issues };
  }
  const chunkingBody =
    chunking !== null && "chunking" in chunking && !sameChunking(baseline, chunking.chunking)
      ? chunking.chunking
      : null;
  const minScoreChanged =
    edits.minScore !== undefined && minScore !== minScoreOf(baseline.minScore);
  return {
    body: {
      ...(edits.name !== undefined && name !== baseline.name ? { name } : {}),
      ...(edits.description === undefined ? {} : { description: form.description }),
      ...(chunkingBody === null ? {} : { chunking: chunkingBody }),
      ...(edits.rerankerEnabled === undefined ? {} : { reranker_enabled: form.rerankerEnabled }),
      ...(minScoreChanged && minScore !== undefined ? { min_score: minScore } : {}),
      ...(edits.llmExportAllowed === undefined
        ? {}
        : { llm_export_allowed: form.llmExportAllowed }),
    },
  };
}

/** 주격 조사를 붙인 고칠 칸의 수. 다섯을 넘으면 숫자로 쓴다. */
const COUNT_SUBJECTS = ["", "하나가", "둘이", "셋이", "넷이", "다섯이"] as const;

/** 저장이 거절됐을 때 설정 절 위쪽 알림의 둘째 줄(화면 21). 고칠 칸이 몇인지 말한다. */
export function fixFieldsText(count: number): string {
  const subject = COUNT_SUBJECTS[count];
  return subject === undefined || subject === ""
    ? `고칠 칸이 ${String(count)}개 있습니다.`
    : `고칠 칸 ${subject} 있습니다.`;
}

/**
 * 리랭커 사용 스위치의 모양(명세 "리랭커와 최소 점수"). 설치에 리랭커 서버가 있으면 늘 누를 수 있다. 없으면 꺼진 지식베이스는
 * 꺼진 채 눌리지 않고, 켜진 채 기억된 지식베이스는 켜진 모양으로 두되 끌 수만 있다(끈 뒤에는 꺼진 채 눌리지 않는다).
 */
export function rerankerSwitchOf(
  installation: Pick<Installation, "reranker_installed">,
  enabled: boolean,
): { readonly disabled: boolean; readonly note: string | null } {
  if (installation.reranker_installed) {
    return { disabled: false, note: null };
  }
  return enabled
    ? { disabled: false, note: RERANKER_ON_BUT_NOT_INSTALLED }
    : { disabled: true, note: RERANKER_NOT_INSTALLED };
}

/**
 * 최소 점수 기본값 칸의 제한. 설치에 리랭커 서버가 없으면 값을 새로 적을 수 없다. 값이 남았으면 비울 수만 있고 그 아래에 검색이
 * 멈춰 있다는 위험색 글이 선다. 비운 뒤에는 칸을 쓸 수 없다.
 */
export function minScoreEntryOf(
  installation: Pick<Installation, "reranker_installed">,
  text: string,
): { readonly disabled: boolean; readonly clearOnly: boolean; readonly note: string | null } {
  if (installation.reranker_installed) {
    return { disabled: false, clearOnly: false, note: null };
  }
  return text.trim() === ""
    ? { disabled: true, clearOnly: false, note: null }
    : { disabled: false, clearOnly: true, note: MIN_SCORE_BLOCKS_SEARCH };
}

/**
 * 새 글이 옛 글에서 글자를 지우기만 해서 나온 것인가(글자 순서를 지키는 부분 글). 값이 남은 채 리랭커 서버가 없는 설치의
 * 최소 점수 칸은 이런 입력만 받는다. 전체를 선택해 더 짧은 다른 값을 쓰는 것은 지우기가 아니다.
 */
export function isDeletionOf(next: string, previous: string): boolean {
  let kept = 0;
  for (const char of previous) {
    if (kept < next.length && next[kept] === char) {
      kept += 1;
    }
  }
  return kept === next.length;
}

/** 고친 청킹이 읽은 값과 같은가(`0512` 와 `512` 처럼 글은 달라도 수가 같으면 같다). */
function sameChunking(baseline: SettingsForm, chunking: ChunkingBody): boolean {
  return (
    chunking.strategy === baseline.strategy &&
    chunking.max_tokens === wholeNumber(baseline.maxTokens) &&
    chunking.overlap_tokens === wholeNumber(baseline.overlapTokens)
  );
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

/** 임베딩 모델이 바뀐 까닭의 문장. 지식베이스 화면의 경고와 대시보드의 확인 필요가 같은 글을 쓴다. */
export const EMBEDDING_CHANGED_TEXT =
  "설치의 임베딩 모델이 바뀌었습니다. 재색인이 끝날 때까지 이 지식베이스의 검색이 오류로 답할 수 있습니다.";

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
 * 지금 설정과 현재 버전의 청킹을 견줘 바뀐 값을 적는다(`조각 최대 크기 512 → 768, 겹침 64 → 96`). 현재 버전이 없거나 바뀐 값이 없으면
 * 빈 글이다(재색인 필요의 까닭이 청킹 설정이어도 서버가 계산하는 버전 요소는 해시라 값이 같을 수 있다).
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

/** 지식베이스 하나 화면의 현재 색인 버전 칸. 현재 버전이 없으면 "아직 없음"이다. */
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
