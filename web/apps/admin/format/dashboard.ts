// 대시보드가 서버의 값을 화면의 말로 가르는 규칙(admin 명세 "화면", 그려 둔 보드 dash). 서버는 칸을 주고 이 파일이 어느 글자로
// 보일지 정한다.

import type {
  BackupStatus,
  BackupWarning,
  Dashboard,
  FailedDocuments,
  FailedReingestion,
  KnowledgeBase,
  PreparingKnowledgeBase,
  QdrantStatus,
  SearchCopy,
} from "../api/dashboard";
import { messageOfCode } from "../api/failure/messages";
import type { Installation } from "../api/knowledgeBases";
import type { Source } from "../api/sources";
import { backupFailureBase } from "./backups";
import { EMBEDDING_CHANGED_TEXT } from "./knowledgeBases";
import { withInstrumentParticle, withObjectParticle } from "./korean";
import { type KeptReindex, keptReindexOf } from "./reindexNotice";
import { count, monthDayTimeIn } from "./time";

/** "수집 대기" 숫자. 받았지만 작업이 돌지 않는 문서와 작업이 돌고 있는 문서의 합이다. */
export function waitingCount(documents: Dashboard["documents"]): number {
  return documents.waiting + documents.ingesting;
}

/** 첫 설치처럼 문서가 하나도 없는가. 이때는 숫자와 표 대신 시작 안내를 보인다. */
export function hasNoDocuments(dashboard: Dashboard): boolean {
  return dashboard.documents.total === 0;
}

/** 검색 시간(ms)을 `182ms` 꼴로 쓴다. 밀리초 아래는 반올림하고, 천 단위는 쉼표로 끊는다. */
export function milliseconds(value: number): string {
  return `${count(Math.round(value))}ms`;
}

/** 대시보드에 보일 원천들. 지운 원천은 뺀다. 복구하는 중인 원천은 지운 표시가 걷혀 있어 든다. */
export function shownSources(sources: readonly Source[]): readonly Source[] {
  return sources.filter((source) => source.deleted_at === null);
}

export type ReindexReason = KnowledgeBase["reindex_reasons"][number];

// 까닭 문장과 그 차례. 서버가 주는 차례와 같지만 화면이 차례를 스스로 지켜, 서버가 차례를 바꿔도 문장이 흔들리지 않게 한다.
const REASON_TEXT = {
  embedding_changed: EMBEDDING_CHANGED_TEXT,
  chunking_settings_changed: "조각 나누기 설정이 바뀌었습니다.",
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

/** 다시 색인해야 하는 까닭을 정해진 차례의 문장으로 잇는다. */
export function reindexReasonText(reasons: readonly ReindexReason[]): string {
  return REASON_ORDER.filter((reason) => reasons.includes(reason))
    .map((reason) => REASON_TEXT[reason])
    .join(" ");
}

/** 다시 색인하면 무엇을 다시 하는지. 낱말 분석기만 바뀌었으면 키워드 토큰만, 그 밖에는 문서 전체다. */
export function reindexScopeText(reasons: readonly ReindexReason[]): string {
  const tokensOnly = reasons.length === 1 && reasons[0] === "tokenizer_changed";
  return tokensOnly
    ? "조각의 키워드 토큰만 다시 만듭니다."
    : "문서를 처음부터 다시 색인합니다. 문서가 많으면 오래 걸립니다.";
}

/**
 * 재색인하는 동안 검색이 어느 색인 버전으로 답하는지. 현재 색인 버전이 없으면 null 이다. 임베딩 모델이 바뀐 까닭의
 * 문장이 검색이 어떻게 되는지까지 말하므로 그 까닭이 든 지식베이스에는 붙이지 않는다(null).
 */
export function reindexSearchText(knowledgeBase: KnowledgeBase): string | null {
  const version = knowledgeBase.current_index_version;
  // 검색이 멈춘 지식베이스는 지금의 색인 버전으로도 답하지 못하므로 답한다는 말을 하지 않는다.
  return version === null ||
    knowledgeBase.search_blocked ||
    knowledgeBase.reindex_reasons.includes("embedding_changed")
    ? null
    : `재색인하는 동안 검색은 지금의 ${withInstrumentParticle(`색인 버전 ${String(version.number)}`)} 답합니다.`;
}

/** 만드는 중인 버전이 처리한 문서의 수. 색인해 검색 사본까지 반영했거나 실패한 문서다. */
function processedDocuments(building: NonNullable<KnowledgeBase["building"]>): number {
  return building.indexed + building.failed;
}

/** 재색인 중인 줄의 진행. 처리한 문서는 색인해 검색 사본까지 반영했거나 실패한 문서다. 만드는 중인 버전이 없으면 null 이다. */
export function rebuildingText(
  knowledgeBase: KnowledgeBase,
): { readonly counts: string; readonly note: string; readonly ratio: number } | null {
  const building = knowledgeBase.building;
  if (building === null) {
    return null;
  }
  const processed = processedDocuments(building);
  const current = knowledgeBase.current_index_version;
  const making = `${withObjectParticle(`색인 버전 ${String(building.number)}`)} 만듭니다.`;
  const ending = "끝나면 이 표시가 사라집니다.";
  const note =
    current === null || knowledgeBase.search_blocked
      ? `${making} ${ending}`
      : `${making} 그동안 검색은 ${withInstrumentParticle(`색인 버전 ${String(current.number)}`)} 답합니다. ${ending}`;
  return {
    counts: `${count(processed)} / ${count(building.total)} 문서`,
    note,
    ratio: building.total === 0 ? 0 : processed / building.total,
  };
}

/**
 * 확인 필요 상자의 줄 하나. 재색인이 돌면 그 지식베이스는 진행 줄 하나만 서고, 아니면 까닭이 있을 때 필요 줄이 선다. 검색이 멈춘
 * 지식베이스(`blocked`)는 그 줄 아래에 따로 선다. 재색인과 상관없는 일이라 같은 지식베이스에 두 줄이 설 수 있다.
 */
export interface AttentionRow {
  readonly kind: "needed" | "building" | "blocked";
  readonly knowledgeBase: KnowledgeBase;
}

export function attentionRows(knowledgeBases: readonly KnowledgeBase[]): readonly AttentionRow[] {
  return knowledgeBases.flatMap((knowledgeBase): readonly AttentionRow[] => {
    const reindex: readonly AttentionRow[] =
      knowledgeBase.building !== null
        ? [{ kind: "building", knowledgeBase }]
        : knowledgeBase.reindex_reasons.length > 0
          ? [{ kind: "needed", knowledgeBase }]
          : [];
    return knowledgeBase.search_blocked
      ? [...reindex, { kind: "blocked", knowledgeBase }]
      : reindex;
  });
}

/** 실패한 문서의 수. 검색되는 것과 검색되지 않는 것을 더한 값이고, 문서 상태의 '실패' 수와 같다. */
export function failedCount(failed: FailedDocuments): number {
  return failed.searchable + failed.not_searchable;
}

/** 실패한 까닭 하나의 말. 모르는 코드이면 코드를 그대로 보인다. */
export function failureReasonText(code: string): string {
  return messageOfCode(code) ?? `실패했습니다. 오류 코드: ${code}`;
}

/** "모두 다시 수집"이 끝난 뒤에 알리는 글. 남은 문서가 있으면 한 번 더 누르라고 말한다. 화면이 스스로 다시 보내지는 않는다. */
export function reingestedText({ reingested, remaining }: FailedReingestion): string {
  const requeued = `실패한 문서 ${count(reingested)}건을 다시 수집합니다.`;
  if (remaining > 0) {
    return `${requeued} ${count(remaining)}건이 남았습니다. 한 번 더 누르세요.`;
  }
  return reingested === 0 ? "다시 수집할 문서가 없습니다." : requeued;
}

/**
 * Qdrant가 멈췄거나 거절할 때의 위험 줄의 글(qdrant-search 명세 "Qdrant가 멈추거나 거절할 때", 보드 dash, dash-refused).
 * 상태마다 하나이고 `ok` 에는 줄이 없다.
 */
const QDRANT_LINES = {
  unreachable: {
    title: "Qdrant에 닿지 못해 검색이 멈췄습니다",
    body: "Qdrant는 검색 사본을 담아 두는 데이터베이스입니다. 모든 지식베이스의 검색이 오류로 답합니다. 그동안 넣은 문서는 '수집 중'으로 남았다가 Qdrant가 돌아오면 저절로 마칩니다. Qdrant 컨테이너가 돌고 있는지 확인하세요.",
  },
  bad_key: {
    title: "Qdrant가 비밀 키를 받지 않아 검색이 멈췄습니다",
    body: "모든 지식베이스의 검색이 오류로 답합니다. 그동안 넣은 문서는 '수집 중'으로 남습니다. Qdrant와 서버, 작업자에 적은 비밀 키가 같은지 확인한 뒤 다시 띄우세요.",
  },
  worker_bad_key: {
    title: "Qdrant가 작업자의 비밀 키를 받지 않아 새 문서가 검색에 반영되지 않습니다",
    body: "이미 준비를 마친 지식베이스는 검색됩니다. 아직 준비 중인 지식베이스의 검색은 오류로 답합니다. 새로 넣은 문서는 '수집 중'으로 남고, 고친 문서는 반영될 때까지 검색에 나오지 않습니다. 작업자에 적은 비밀 키가 Qdrant와 같은지 확인한 뒤 작업자를 다시 띄우세요.",
  },
  no_space: {
    title: "Qdrant가 새 조각을 받지 못하고 있습니다",
    body: "Qdrant의 디스크에 남은 자리가 없습니다. 그동안 넣은 문서는 '수집 중'으로 남습니다. 자리를 늘리면 저절로 이어서 마칩니다.",
  },
  rejected: {
    title: "Qdrant가 새 조각을 받지 못하고 있습니다",
    body: "Qdrant가 요청을 거절했습니다. 그동안 넣은 문서는 '수집 중'으로 남습니다. Qdrant 컨테이너의 로그에서 까닭을 확인하세요.",
  },
} as const satisfies Record<
  Exclude<QdrantStatus, "ok">,
  { readonly title: string; readonly body: string }
>;

/**
 * 확인 필요 상자에 실제로 서는 줄 하나. 재색인이 실패해 옛 색인을 그대로 둔 지식베이스는 필요 줄(`needed`) 대신 `kept` 줄이 서고,
 * "재색인 시작" 단추를 그 줄이 가진다. `key` 는 줄마다 다르다.
 */
export type AttentionItem =
  | {
      readonly kind: "qdrant";
      readonly key: string;
      readonly status: Exclude<QdrantStatus, "ok">;
      readonly title: string;
      readonly body: string;
    }
  | {
      readonly kind: "preparing";
      readonly key: string;
      readonly knowledgeBases: readonly PreparingKnowledgeBase[];
    }
  | { readonly kind: "backup"; readonly key: string; readonly row: BackupWarningRow }
  | { readonly kind: "failed"; readonly key: string; readonly failed: FailedDocuments }
  | {
      readonly kind: "kept";
      readonly key: string;
      readonly knowledgeBase: KnowledgeBase;
      readonly kept: KeptReindex;
    }
  | (AttentionRow & { readonly key: string });

/**
 * 확인 필요 상자의 줄들. 급한 정도(위험, 경고, 알림)가 먼저이고, 같은 정도에서는 Qdrant, 실패한 문서, 재색인의 실패, 백업, 지식베이스의
 * 줄, 검색을 준비하는 중, 재색인의 진행 차례다(qdrant-search 명세 "화면: 대시보드"). 차례까지 같으면 받은 차례를 지킨다. 설치의 값을
 * 아직 읽지 못했으면 지식베이스 목록도 없어 옛 색인의 줄을 만들지 않는다. 실패한 문서의 줄은 실패한 문서가 있을 때만 선다. Qdrant의
 * 줄이 서면 검색을 준비하는 줄은 숨는다. 채우기가 나아가지 못하는데 저절로 끝난다고 말하게 되기 때문이다.
 */
export function attentionItems(
  knowledgeBases: readonly KnowledgeBase[],
  installation: Installation | null,
  backup: BackupStatus,
  failedDocuments: FailedDocuments,
  searchCopy: SearchCopy,
): readonly AttentionItem[] {
  const qdrant: readonly AttentionItem[] =
    searchCopy.status === "ok"
      ? []
      : [
          {
            kind: "qdrant",
            key: "qdrant",
            status: searchCopy.status,
            ...QDRANT_LINES[searchCopy.status],
          },
        ];
  const preparing: readonly AttentionItem[] =
    qdrant.length > 0 || searchCopy.knowledge_bases.length === 0
      ? []
      : [{ kind: "preparing", key: "preparing", knowledgeBases: searchCopy.knowledge_bases }];
  const failed: readonly AttentionItem[] =
    failedCount(failedDocuments) === 0
      ? []
      : [{ kind: "failed", key: "failed-documents", failed: failedDocuments }];
  const backups = backupWarningRows(backup).map((row): AttentionItem => ({
    kind: "backup",
    key: row.key,
    row,
  }));
  const rows = attentionRows(knowledgeBases).map((row): AttentionItem => {
    const key = `${row.kind}-${row.knowledgeBase.id}`;
    const kept =
      row.kind === "needed" && installation !== null
        ? keptReindexOf(row.knowledgeBase, installation)
        : null;
    return kept === null
      ? { ...row, key }
      : { kind: "kept", key, knowledgeBase: row.knowledgeBase, kept };
  });
  // 정렬은 안정적이라, 급한 정도와 갈래가 같은 줄은 여기 놓인 차례(서버가 준 차례)가 남는다.
  return [...qdrant, ...failed, ...backups, ...rows, ...preparing].sort(
    (a, b) => urgencyOf(a) - urgencyOf(b),
  );
}

/** 줄의 앞뒤를 정하는 수. 작을수록 위에 선다. 십의 자리가 급한 정도이고 일의 자리가 같은 정도 안의 갈래다. */
function urgencyOf(item: AttentionItem): number {
  switch (item.kind) {
    case "qdrant":
      return 0;
    case "failed":
      return 10;
    case "kept":
      return item.kept.severity === "danger" ? 1 : 11;
    case "backup":
      return item.row.severity === "danger" ? 2 : 12;
    case "needed":
    case "blocked":
      return 13;
    case "preparing":
      return 20;
    case "building":
      return 21;
  }
}

/** 검색이 멈춘 지식베이스의 줄 제목. 최소 점수 기본값이 남아 있는데 설치에 리랭커가 없는 때다. */
export function blockedTitle(knowledgeBase: Pick<KnowledgeBase, "name">): string {
  return `${knowledgeBase.name} 지식베이스의 검색이 멈췄습니다`;
}

/** 검색이 멈춘 까닭과 되돌리는 길. 최소 점수 기본값의 값은 목록 응답에 없어 싣지 않는다. */
export const BLOCKED_TEXT =
  "최소 점수 기본값이 남아 있는데 설치에 리랭커가 없습니다. 지식베이스 설정에서 최소 점수를 비우면 검색이 돌아옵니다.";

/**
 * 확인 필요 상자의 백업 경고 줄 하나(보드 dash-a, dash-admin, dash-first, dash-m). `danger` 는 빨간 표시와 읽기 머리말 "위험: ",
 * `warning` 은 노란 표시와 "경고: " 다.
 */
export interface BackupWarningRow {
  readonly key: string;
  readonly severity: "danger" | "warning";
  readonly title: string;
  readonly body: string;
}

/** 경고 하나를 상자의 줄로 푼다. 시각은 서버의 일정 시간대로 적는다. */
function backupWarningRow(
  warning: BackupWarning,
  index: number,
  timezone: string,
): BackupWarningRow {
  const key = `${warning.kind}-${String(index)}`;
  const when = warning.at === null ? "" : monthDayTimeIn(warning.at, timezone);
  const subject = `${when}의 ${warning.schedule_name ?? ""} 예약:`;
  switch (warning.kind) {
    case "latest_failed": {
      // 대시보드는 필요한 자리와 남은 자리를 싣지 않으므로 괄호 없는 첫 문장만 쓴다(그 두 값은 백업 화면이 보인다).
      const reason = backupFailureBase(warning.code);
      return {
        key,
        severity: "danger",
        title: "가장 최근 예약 백업이 실패했습니다",
        body: `${subject} ${reason} 다음 예약 백업이 성공하면 이 경고가 사라집니다.`,
      };
    }
    case "missed": {
      const more =
        warning.more !== null && warning.more > 0
          ? ` 밀린 예약이 ${String(warning.more)}개 더 있습니다.`
          : "";
      return {
        key,
        severity: "danger",
        title: "예약 백업이 제때 생성되지 않았습니다",
        body: `${subject} 백업이 시작되지 않았습니다. 작업자가 떠 있는지 확인하세요.${more}`,
      };
    }
    case "none_enabled":
      return {
        key,
        severity: "warning",
        title: "켜진 백업 예약이 없습니다",
        body: "예약이 없거나 모두 꺼져 있어 백업이 저절로 생성되지 않습니다.",
      };
  }
}

/** 백업 경고의 줄들. 서버가 준 차례(마지막 백업 실패, 제때 시작되지 않음, 켜진 예약 없음)를 그대로 따른다. */
export function backupWarningRows(backup: BackupStatus): readonly BackupWarningRow[] {
  return backup.warnings.map((warning, index) => backupWarningRow(warning, index, backup.timezone));
}

/** 색인 칸의 만드는 중 문구. 만드는 중인 버전이 없으면 null 이다. 처리한 문서는 색인해 검색 사본까지 반영했거나 실패한 문서다. */
export function buildingText(knowledgeBase: KnowledgeBase): string | null {
  const building = knowledgeBase.building;
  if (building === null) {
    return null;
  }
  const processed = processedDocuments(building);
  return `새 색인 버전을 만드는 중입니다. 문서 ${count(building.total)}건 가운데 ${count(processed)}건을 처리했습니다.`;
}
