// 재색인 뒤에 뜨는 알림 둘의 글(qdrant-search 명세 "재색인 기록과 새 조각을 만들지 못한 문서", 그려 둔 보드 4c, 4d, 9a, 9c, 9d, 9f).
// 옛 색인을 그대로 쓴다는 알림은 대시보드와 지식베이스 화면이 같이 쓰고, 남은 실패의 상자는 지식베이스 화면만 쓴다.

import { messageOfCode } from "../api/failure/messages";
import type {
  Installation,
  KnowledgeBaseDetail,
  KnowledgeBaseSummary,
} from "../api/knowledgeBases";
import { withInstrumentParticle } from "./korean";
import { count } from "./time";

/** 옛 색인을 그대로 쓴다는 알림. `danger` 는 옛 색인으로도 검색할 수 없는 때(4d, 9f)다. */
export interface KeptReindex {
  readonly severity: "danger" | "warning";
  /** 그 재색인이 끝난 때. */
  readonly finishedAt: string;
  readonly body: string;
}

/** 남은 실패의 상자(9a, 9c). `body` 는 "…에 끝났습니다." 뒤에 붙는 글이다. */
export interface RemainingMisses {
  readonly title: string;
  readonly finishedAt: string;
  readonly body: string;
}

type KeptSource = Pick<
  KnowledgeBaseSummary,
  "last_reindex" | "reindex_reasons" | "building" | "current_index_version" | "search_blocked"
>;

/** 가장 많았던 실패를 말하는 한 문장. 코드의 말에서 권하는 말은 빼고 첫 문장만 쓴다(알림이 권하는 말을 따로 한다). */
export function failureSentence(code: string): string {
  const message = messageOfCode(code);
  if (message === null) {
    return `가장 많은 실패의 오류 코드는 ${code}입니다.`;
  }
  const end = message.indexOf(". ");
  return end === -1 ? message : message.slice(0, end + 1);
}

/**
 * 모델을 바꾼 재색인이라 옛 색인으로는 검색할 수 없는가. 모델의 이름은 같고 차원만 다른데 가장 많은 실패가 차원이 맞지 않는 것이면,
 * 서버가 새 차원의 벡터를 내지 않는다는 뜻이라(대개 설정의 차원만 잘못 고친 것이다) 옛 색인으로 검색이 계속된다.
 */
function oldIndexUnusable(knowledgeBase: KeptSource, installation: Installation): boolean {
  if (!knowledgeBase.reindex_reasons.includes("embedding_changed")) {
    return false;
  }
  const current = knowledgeBase.current_index_version;
  const onlyDimensionsDiffer =
    current !== null &&
    current.embedding_model === installation.embedding_model &&
    current.embedding_dimensions !== installation.embedding_dimensions;
  return !(
    onlyDimensionsDiffer &&
    knowledgeBase.last_reindex?.top_failure_code === "embedding_dimension_mismatch"
  );
}

/**
 * 옛 색인을 그대로 쓴다는 알림. 가장 최근에 끝난 재색인이 "그대로 둠"이고, 다시 색인할 까닭이 아직 있고, 재색인이 돌고 있지 않을
 * 때만 선다. 아니면 null 이다.
 */
export function keptReindexOf(
  knowledgeBase: KeptSource,
  installation: Installation,
): KeptReindex | null {
  const last = knowledgeBase.last_reindex;
  if (
    last === null ||
    last.outcome !== "kept" ||
    last.finished_at === null ||
    knowledgeBase.reindex_reasons.length === 0 ||
    knowledgeBase.building !== null
  ) {
    return null;
  }
  const unusable = oldIndexUnusable(knowledgeBase, installation);
  const current = knowledgeBase.current_index_version;
  // 검색이 멈춘 지식베이스는 옛 색인 버전으로도 답하지 못하므로 답한다는 말을 하지 않는다.
  const answering =
    current === null || knowledgeBase.search_blocked
      ? null
      : `검색은 ${withInstrumentParticle(`색인 버전 ${String(current.number)}`)} 계속 답합니다.`;
  const sentences = [
    "새 조각을 만든 문서가 하나도 없습니다.",
    last.top_failure_code === null ? null : failureSentence(last.top_failure_code),
    unusable ? "임베딩 모델을 바꾼 재색인이라 옛 색인으로는 검색할 수 없습니다." : answering,
    "까닭을 고친 뒤 다시 시작하세요.",
  ].filter((sentence) => sentence !== null);
  return {
    severity: unusable ? "danger" : "warning",
    finishedAt: last.finished_at,
    body: sentences.join(" "),
  };
}

/** 지식베이스 화면의 옛 색인 알림의 제목(9d, 9f). */
export function keptTitle(kept: Pick<KeptReindex, "severity">): string {
  return kept.severity === "danger"
    ? "재색인이 실패해 이 지식베이스가 검색되지 않습니다"
    : "재색인이 실패해 옛 색인을 그대로 씁니다";
}

/** 대시보드의 옛 색인 줄의 제목(4c, 4d). */
export function keptDashboardTitle(name: string, kept: Pick<KeptReindex, "severity">): string {
  return kept.severity === "danger"
    ? `${name} 재색인이 실패해 검색되지 않습니다`
    : `${name} 재색인이 실패해 옛 색인을 그대로 씁니다`;
}

/**
 * 남은 실패의 상자. 지금 색인 버전을 만든 재색인에서 새 조각을 만들지 못해 지금도 실패인 문서가 있을 때 선다. 끝난 때는 그 버전의
 * 것이다. 뒤의 재색인이 실패해 옛 색인을 그대로 뒀어도 상자가 세는 것은 지금 버전의 문서이기 때문이다. 번호 1인 첫 색인은 재색인이
 * 아니다. 설 것이 없으면 null 이다.
 */
export function remainingMissesOf(
  knowledgeBase: Pick<KnowledgeBaseDetail, "reindex_misses" | "current_index_version">,
): RemainingMisses | null {
  const { searchable, missing, missing_by_model: byModel } = knowledgeBase.reindex_misses;
  const current = knowledgeBase.current_index_version;
  const total = searchable + missing;
  if (total === 0 || current === null || current.number <= 1 || current.finished_at === null) {
    return null;
  }
  const finishedAt = current.finished_at;
  if (missing === 0) {
    return {
      title: `재색인이 끝났지만 ${count(total)}건이 실패했습니다`,
      finishedAt,
      body: `실패한 ${count(total)}건은 옛 설정의 조각으로 계속 검색됩니다. 까닭을 고친 뒤 다시 수집하면 새 설정의 조각으로 바뀝니다.`,
    };
  }
  const title = `재색인이 끝났지만 ${count(missing)}건이 검색에서 빠졌습니다`;
  if (searchable > 0) {
    return {
      title,
      finishedAt,
      body: `실패한 ${count(total)}건 가운데 ${count(searchable)}건은 옛 설정의 조각으로 계속 검색되고, ${count(missing)}건은 검색되지 않습니다. 까닭을 고친 뒤 다시 수집하세요.`,
    };
  }
  const why =
    byModel === missing
      ? "임베딩 모델을 바꾼 재색인이라 실패한 문서의 옛 조각을 쓸 수 없습니다."
      : `실패한 ${count(missing)}건은 지금 내용으로 만든 조각이 없어 검색되지 않습니다.`;
  return {
    title,
    finishedAt,
    body: `${why} 까닭을 고친 뒤 다시 수집하면 다시 검색됩니다.`,
  };
}
