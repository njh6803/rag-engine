// 대시보드가 서버의 값을 화면의 말로 가르는 규칙(admin 명세 "화면", 그려 둔 보드 dash). 서버는 칸을 주고 이 파일이 어느 글자로
// 보일지 정한다.

import type { BackupStatus, BackupWarning, Dashboard, KnowledgeBase } from "../api/dashboard";
import type { Source } from "../api/sources";
import { withInstrumentParticle, withObjectParticle } from "./korean";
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
  embedding_changed: "임베딩 모델 설정이 바뀌었습니다.",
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

/** 재색인하는 동안 검색이 어느 색인 버전으로 답하는지. 현재 색인 버전이 없으면 null 이다. */
export function reindexSearchText(knowledgeBase: KnowledgeBase): string | null {
  const version = knowledgeBase.current_index_version;
  return version === null
    ? null
    : `재색인하는 동안 검색은 지금의 ${withInstrumentParticle(`색인 버전 ${String(version.number)}`)} 답합니다.`;
}

/** 건설 중인 판이 처리한 문서의 수. 색인했거나 실패한 문서다. */
function processedDocuments(building: NonNullable<KnowledgeBase["building"]>): number {
  return building.indexed + building.failed;
}

/** 재색인 중인 줄의 진행. 처리한 문서는 색인했거나 실패한 문서다. 건설 중인 판이 없으면 null 이다. */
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
    current === null
      ? `${making} ${ending}`
      : `${making} 그동안 검색은 ${withInstrumentParticle(`색인 버전 ${String(current.number)}`)} 답합니다. ${ending}`;
  return {
    counts: `${count(processed)} / ${count(building.total)} 문서`,
    note,
    ratio: building.total === 0 ? 0 : processed / building.total,
  };
}

/** 확인 필요 상자의 줄 하나. 재색인이 돌면 그 지식베이스는 진행 줄 하나만 서고, 아니면 까닭이 있을 때 필요 줄이 선다. */
export interface AttentionRow {
  readonly kind: "needed" | "building";
  readonly knowledgeBase: KnowledgeBase;
}

export function attentionRows(knowledgeBases: readonly KnowledgeBase[]): readonly AttentionRow[] {
  return knowledgeBases.flatMap((knowledgeBase): readonly AttentionRow[] => {
    if (knowledgeBase.building !== null) {
      return [{ kind: "building", knowledgeBase }];
    }
    return knowledgeBase.reindex_reasons.length > 0 ? [{ kind: "needed", knowledgeBase }] : [];
  });
}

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

// 실패 까닭의 문장. 대시보드는 필요한 자리와 남은 자리를 싣지 않으므로 괄호 없는 첫 문장만 쓴다(필요한 자리와 남은 자리는 백업
// 화면이 보인다). 이 여섯 밖의 코드(기록을 쓰지 못한 작업 행의 `internal_error`나 `worker_lost` 같은 것)는 까닭을 모르는
// 문장으로 보인다.
const BACKUP_FAILURE_TEXT: Readonly<Record<string, string>> = {
  database_unreachable: "데이터베이스에 연결하지 못했습니다.",
  dump_failed: "데이터베이스를 떠내지 못했습니다.",
  blob_copy_failed: "원본 파일을 읽지 못했습니다.",
  no_space: "백업 볼륨에 남은 자리가 모자랍니다.",
  write_failed: "백업 볼륨에 쓰지 못했습니다.",
  interrupted: "백업이 끝나기 전에 끊겼습니다.",
};
const UNKNOWN_BACKUP_FAILURE = "백업을 만들지 못했습니다.";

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
      const reason =
        (warning.code === null ? undefined : BACKUP_FAILURE_TEXT[warning.code]) ??
        UNKNOWN_BACKUP_FAILURE;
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

/** 색인 칸의 건설 중 문구. 건설 중인 판이 없으면 null 이다. 처리한 문서는 색인했거나 실패한 문서다. */
export function buildingText(knowledgeBase: KnowledgeBase): string | null {
  const building = knowledgeBase.building;
  if (building === null) {
    return null;
  }
  const processed = processedDocuments(building);
  return `새 색인 버전을 만드는 중입니다. 문서 ${count(building.total)}건 가운데 ${count(processed)}건을 처리했습니다.`;
}
