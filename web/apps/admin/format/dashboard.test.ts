// 확인 필요 상자의 문장 규칙(티켓 02 "재색인 알림"). 서버가 주는 까닭 코드와 만드는 중인 버전의 진행을 화면의 말로 바꾼다.

import { describe, expect, test } from "vitest";
import {
  aBackupStatus,
  aBackupWarning,
  aDashboard,
  aKnowledgeBase,
  aSearchCopy,
  someFailedDocuments,
  somePreparingKnowledgeBases,
} from "../testing/dashboard";
import { anInstallation } from "../testing/knowledgeBases";
import { aLastReindex, anIndexVersion } from "../testing/reindexHistory";
import {
  attentionItems,
  attentionRows,
  backupWarningRows,
  BLOCKED_TEXT,
  blockedTitle,
  reindexReasonText,
  reindexScopeText,
  reindexSearchText,
  rebuildingText,
} from "./dashboard";
import { EMBEDDING_CHANGED_TEXT } from "./knowledgeBases";

const BUILDING = {
  index_version_id: "0190f2c1-0000-7000-8000-0000000000d4",
  number: 4,
  total: 18902,
  pending: 6492,
  indexed: 12400,
  failed: 10,
};

describe("까닭 문장", () => {
  test.each([
    ["embedding_changed", EMBEDDING_CHANGED_TEXT],
    ["chunking_settings_changed", "조각 나누기 설정이 바뀌었습니다."],
    ["chunker_changed", "새 릴리스가 조각 나누기를 바꿨습니다."],
    ["tokenizer_changed", "새 릴리스가 낱말 분석기를 바꿨습니다."],
    ["schema_changed", "새 릴리스가 색인 형식을 바꿨습니다."],
    ["no_current_version", "아직 색인 버전이 없습니다."],
  ] as const)("%s 는 한 문장이다", (reason, text) => {
    expect(reindexReasonText([reason])).toBe(text);
  });

  test("까닭이 여럿이면 정해진 차례로 이어 쓴다", () => {
    expect(reindexReasonText(["tokenizer_changed", "embedding_changed"])).toBe(
      `${EMBEDDING_CHANGED_TEXT} 새 릴리스가 낱말 분석기를 바꿨습니다.`,
    );
  });
});

describe("범위 문장", () => {
  test("낱말 분석기만 바뀌었으면 키워드 토큰만 다시 만든다고 쓴다", () => {
    expect(reindexScopeText(["tokenizer_changed"])).toBe("조각의 키워드 토큰만 다시 만듭니다.");
  });

  test("그 밖의 까닭이면 문서를 처음부터 다시 색인한다고 쓴다", () => {
    const text = "문서를 처음부터 다시 색인합니다. 문서가 많으면 오래 걸립니다.";
    expect(reindexScopeText(["chunker_changed"])).toBe(text);
    expect(reindexScopeText(["tokenizer_changed", "chunker_changed"])).toBe(text);
    expect(reindexScopeText(["no_current_version"])).toBe(text);
  });
});

describe("검색 문장", () => {
  test("현재 색인 버전이 있으면 그 번호로 답한다고 쓴다", () => {
    expect(reindexSearchText(aKnowledgeBase())).toBe(
      "재색인하는 동안 검색은 지금의 색인 버전 3으로 답합니다.",
    );
  });

  test("현재 색인 버전이 없으면 쓰지 않는다", () => {
    expect(reindexSearchText(aKnowledgeBase({ current_index_version: null }))).toBeNull();
  });

  test("임베딩 모델이 바뀐 까닭의 문장이 검색을 말하므로 쓰지 않는다", () => {
    const changed = aKnowledgeBase({ reindex_reasons: ["embedding_changed"] });

    expect(reindexSearchText(changed)).toBeNull();
  });

  test("검색이 멈춘 지식베이스는 지금의 색인 버전으로 답한다고 쓰지 않는다", () => {
    expect(reindexSearchText(aKnowledgeBase({ search_blocked: true }))).toBeNull();
  });
});

describe("만드는 중인 줄의 문장", () => {
  test("처리한 수와 전체를 천 단위로 끊고 만드는 버전 번호와 검색 안내를 쓴다", () => {
    const row = rebuildingText(aKnowledgeBase({ building: BUILDING }));
    expect(row?.counts).toBe("12,410 / 18,902 문서");
    expect(row?.note).toBe(
      "색인 버전 4를 만듭니다. 그동안 검색은 색인 버전 3으로 답합니다. 끝나면 이 표시가 사라집니다.",
    );
    expect(row?.ratio).toBeCloseTo(12410 / 18902);
  });

  test("현재 색인 버전이 없으면 검색 안내를 뺀다", () => {
    const row = rebuildingText(
      aKnowledgeBase({ current_index_version: null, building: { ...BUILDING, number: 1 } }),
    );
    expect(row?.note).toBe("색인 버전 1을 만듭니다. 끝나면 이 표시가 사라집니다.");
  });

  test("검색이 멈춘 지식베이스는 그동안 검색이 답한다는 안내를 뺀다", () => {
    const row = rebuildingText(aKnowledgeBase({ building: BUILDING, search_blocked: true }));
    expect(row?.note).toBe("색인 버전 4를 만듭니다. 끝나면 이 표시가 사라집니다.");
  });

  test("문서가 없으면 비율은 0이다", () => {
    const row = rebuildingText(
      aKnowledgeBase({ building: { ...BUILDING, total: 0, indexed: 0, failed: 0, pending: 0 } }),
    );
    expect(row?.ratio).toBe(0);
  });

  test("만드는 중인 버전이 없으면 null 이다", () => {
    expect(rebuildingText(aKnowledgeBase())).toBeNull();
  });
});

describe("확인 필요 줄", () => {
  test("까닭이 없고 만드는 중도 아니면 줄이 없다", () => {
    expect(attentionRows([aKnowledgeBase()])).toEqual([]);
  });

  test("까닭이 있으면 재색인 필요 줄이다", () => {
    const rows = attentionRows([
      aKnowledgeBase({ reindex_needed: true, reindex_reasons: ["chunker_changed"] }),
    ]);
    expect(rows.map((row) => [row.kind, row.knowledgeBase.name])).toEqual([["needed", "default"]]);
  });

  test("만드는 중이면 까닭이 남아 있어도 진행 줄 하나만 선다", () => {
    const rows = attentionRows([
      aKnowledgeBase({
        reindex_needed: true,
        reindex_reasons: ["chunker_changed"],
        building: BUILDING,
      }),
    ]);
    expect(rows.map((row) => row.kind)).toEqual(["building"]);
  });

  test("지식베이스마다 따로 센다", () => {
    const rows = attentionRows([
      aKnowledgeBase({ name: "a", reindex_needed: true, reindex_reasons: ["schema_changed"] }),
      aKnowledgeBase({ name: "b" }),
      aKnowledgeBase({ name: "c", building: BUILDING }),
    ]);
    expect(rows.map((row) => row.knowledgeBase.name)).toEqual(["a", "c"]);
  });

  test("검색이 멈춘 지식베이스는 재색인과 상관없이 멈춤 줄이 선다", () => {
    const rows = attentionRows([aKnowledgeBase({ name: "sales", search_blocked: true })]);
    expect(rows.map((row) => [row.kind, row.knowledgeBase.name])).toEqual([["blocked", "sales"]]);
  });

  test("재색인이 필요하면서 검색도 멈췄으면 재색인 줄 다음에 멈춤 줄이 선다", () => {
    const rows = attentionRows([
      aKnowledgeBase({
        reindex_needed: true,
        reindex_reasons: ["chunker_changed"],
        search_blocked: true,
      }),
    ]);
    expect(rows.map((row) => row.kind)).toEqual(["needed", "blocked"]);
  });

  test("재색인이 돌면서 검색도 멈췄으면 진행 줄 다음에 멈춤 줄이 선다", () => {
    const rows = attentionRows([aKnowledgeBase({ building: BUILDING, search_blocked: true })]);
    expect(rows.map((row) => row.kind)).toEqual(["building", "blocked"]);
  });

  test("멈춤 줄의 제목은 지식베이스 이름을 쓰고 까닭과 되돌리는 길을 말한다", () => {
    expect(blockedTitle({ name: "sales" })).toBe("sales 지식베이스의 검색이 멈췄습니다");
    expect(BLOCKED_TEXT).toBe(
      "최소 점수 기본값이 남아 있는데 설치에 리랭커가 없습니다. 지식베이스 설정에서 최소 점수를 비우면 검색이 돌아옵니다.",
    );
  });
});

describe("백업 경고 줄", () => {
  test("마지막 백업 실패는 시각과 예약 이름과 까닭을 한 줄로 쓰고 위험이다", () => {
    const [row] = backupWarningRows(aBackupStatus([aBackupWarning()]));
    expect(row).toEqual({
      key: "latest_failed-0",
      severity: "danger",
      title: "가장 최근 예약 백업이 실패했습니다",
      body:
        "12-07 02:00의 daily 예약: 백업 볼륨에 남은 자리가 모자랍니다. " +
        "다음 예약 백업이 성공하면 이 경고가 사라집니다.",
    });
  });

  test.each([
    ["database_unreachable", "데이터베이스에 연결하지 못했습니다."],
    ["dump_failed", "데이터베이스를 떠내지 못했습니다."],
    ["blob_copy_failed", "원본 파일을 읽지 못했습니다."],
    ["no_space", "백업 볼륨에 남은 자리가 모자랍니다."],
    ["write_failed", "백업 볼륨에 쓰지 못했습니다."],
    ["interrupted", "백업이 끝나기 전에 끊겼습니다."],
    ["internal_error", "백업을 만들지 못했습니다."],
  ] as const)("실패 코드 %s 는 까닭 한 문장이다", (code, text) => {
    const [row] = backupWarningRows(aBackupStatus([aBackupWarning({ code })]));
    expect(row?.body).toContain(`daily 예약: ${text} 다음 예약 백업이`);
  });

  test("제때 시작되지 않음은 위험이고 밀린 예약이 더 있으면 그 수를 덧붙인다", () => {
    const missed = aBackupWarning({ kind: "missed", code: null, more: 0 });
    const [single] = backupWarningRows(aBackupStatus([missed]));
    expect(single).toEqual({
      key: "missed-0",
      severity: "danger",
      title: "예약 백업이 제때 생성되지 않았습니다",
      body: "12-07 02:00의 daily 예약: 백업이 시작되지 않았습니다. 작업자가 떠 있는지 확인하세요.",
    });
    const [several] = backupWarningRows(aBackupStatus([{ ...missed, more: 2 }]));
    expect(several?.body).toMatch(/확인하세요\. 밀린 예약이 2개 더 있습니다\.$/);
  });

  test("켜진 예약 없음은 경고이고 시각과 이름을 쓰지 않는다", () => {
    const warning = aBackupWarning({
      kind: "none_enabled",
      schedule_name: null,
      at: null,
      code: null,
    });
    const [row] = backupWarningRows(aBackupStatus([warning]));
    expect(row).toEqual({
      key: "none_enabled-0",
      severity: "warning",
      title: "켜진 백업 예약이 없습니다",
      body: "예약이 없거나 모두 꺼져 있어 백업이 저절로 생성되지 않습니다.",
    });
  });

  test("서버가 준 차례와 수를 그대로 따른다", () => {
    const rows = backupWarningRows(
      aBackupStatus([
        aBackupWarning({ schedule_name: "daily" }),
        aBackupWarning({ schedule_name: "weekly" }),
        aBackupWarning({ kind: "missed", schedule_name: "hourly", code: null, more: 0 }),
      ]),
    );
    expect(rows.map((row) => row.key)).toEqual(["latest_failed-0", "latest_failed-1", "missed-2"]);
    expect(rows[1]?.body).toContain("weekly 예약");
  });

  test("경고가 없으면 줄도 없다", () => {
    expect(backupWarningRows(aBackupStatus())).toEqual([]);
  });
});

const CURRENT = anIndexVersion(2, { status: "current" });
const KEPT = aLastReindex({ outcome: "kept", failed_searchable: 5 });

const NONE_ENABLED = aBackupWarning({
  kind: "none_enabled",
  schedule_name: null,
  at: null,
  code: null,
});

/** 재색인이 실패해 옛 색인을 그대로 둔 지식베이스. `model` 은 지금 버전이 쓰는 임베딩 모델이다. */
const keptKnowledgeBase = (
  name: string,
  reasons: ("chunker_changed" | "embedding_changed")[],
  model: string,
) =>
  aKnowledgeBase({
    name,
    current_index_version: { ...CURRENT, embedding_model: model },
    reindex_reasons: reasons,
    last_reindex: KEPT,
  });

/** 상자의 줄을 "갈래 이름" 으로 적는다. */
const linesOf = (items: ReturnType<typeof attentionItems>) =>
  items.map((item) =>
    item.kind === "qdrant"
      ? `qdrant ${item.status}`
      : item.kind === "preparing"
        ? "preparing"
        : item.kind === "backup"
          ? `backup ${item.row.severity}`
          : item.kind === "failed"
            ? "failed"
            : item.kind === "kept"
              ? `kept ${item.kept.severity} ${item.knowledgeBase.name}`
              : `${item.kind} ${item.knowledgeBase.name}`,
  );

const NO_FAILED = aDashboard().failed_documents;

describe("확인 필요 상자의 차례", () => {
  test("급한 정도가 먼저고, 같으면 재색인의 실패, 백업, 지식베이스의 줄 차례다", () => {
    const items = attentionItems(
      [
        aKnowledgeBase({ name: "a", reindex_reasons: ["chunker_changed"] }),
        aKnowledgeBase({ name: "b", building: BUILDING }),
        keptKnowledgeBase("c", ["chunker_changed"], "BAAI/bge-m3"),
        keptKnowledgeBase("d", ["embedding_changed"], "other/model"),
        aKnowledgeBase({ name: "e", search_blocked: true }),
      ],
      anInstallation(),
      aBackupStatus([aBackupWarning(), NONE_ENABLED]),
      NO_FAILED,
      aSearchCopy(),
    );
    expect(linesOf(items)).toEqual([
      "kept danger d",
      "backup danger",
      "kept warning c",
      "backup warning",
      "needed a",
      "blocked e",
      "building b",
    ]);
  });

  test("실패한 문서의 줄은 위험 줄 아래, 다른 경고 줄 위에 선다", () => {
    const items = attentionItems(
      [
        aKnowledgeBase({ name: "a", reindex_reasons: ["chunker_changed"] }),
        keptKnowledgeBase("c", ["chunker_changed"], "BAAI/bge-m3"),
        keptKnowledgeBase("d", ["embedding_changed"], "other/model"),
      ],
      anInstallation(),
      aBackupStatus([aBackupWarning(), NONE_ENABLED]),
      someFailedDocuments(),
      aSearchCopy(),
    );
    expect(linesOf(items)).toEqual([
      "kept danger d",
      "backup danger",
      "failed",
      "kept warning c",
      "backup warning",
      "needed a",
    ]);
  });

  test("실패한 문서가 없으면 그 줄이 없다", () => {
    const items = attentionItems([], anInstallation(), aBackupStatus(), NO_FAILED, aSearchCopy());
    expect(linesOf(items)).toEqual([]);
  });

  test("옛 색인을 그대로 쓰는 지식베이스는 필요 줄 대신 서고 멈춤 줄은 따로 선다", () => {
    const items = attentionItems(
      [{ ...keptKnowledgeBase("c", ["chunker_changed"], "BAAI/bge-m3"), search_blocked: true }],
      anInstallation(),
      aBackupStatus(),
      NO_FAILED,
      aSearchCopy(),
    );
    expect(linesOf(items)).toEqual(["kept warning c", "blocked c"]);
  });

  test("줄마다 열쇠가 다르다", () => {
    const items = attentionItems(
      [aKnowledgeBase({ name: "c", building: BUILDING, search_blocked: true })],
      anInstallation(),
      aBackupStatus([aBackupWarning(), aBackupWarning()]),
      NO_FAILED,
      aSearchCopy(),
    );
    expect(new Set(items.map((item) => item.key)).size).toBe(4);
  });
});

describe("Qdrant의 줄", () => {
  const PREPARING = somePreparingKnowledgeBases();
  const everything = (searchCopy: ReturnType<typeof aSearchCopy>) =>
    attentionItems(
      [
        aKnowledgeBase({ name: "a", reindex_reasons: ["chunker_changed"] }),
        aKnowledgeBase({ name: "b", building: BUILDING }),
        keptKnowledgeBase("c", ["chunker_changed"], "BAAI/bge-m3"),
        keptKnowledgeBase("d", ["embedding_changed"], "other/model"),
        aKnowledgeBase({ name: "e", search_blocked: true }),
      ],
      anInstallation(),
      aBackupStatus([aBackupWarning(), NONE_ENABLED]),
      someFailedDocuments(),
      searchCopy,
    );

  test("모든 줄이 겹치면 Qdrant의 줄이 맨 위에 서고 검색을 준비하는 줄은 숨는다", () => {
    const items = everything(aSearchCopy({ status: "unreachable", knowledge_bases: PREPARING }));
    expect(linesOf(items)).toEqual([
      "qdrant unreachable",
      "kept danger d",
      "backup danger",
      "failed",
      "kept warning c",
      "backup warning",
      "needed a",
      "blocked e",
      "building b",
    ]);
  });

  test("Qdrant가 정상이면 검색을 준비하는 줄이 지식베이스의 줄 아래 재색인의 진행 위에 선다", () => {
    const items = everything(aSearchCopy({ knowledge_bases: PREPARING }));
    expect(linesOf(items)).toEqual([
      "kept danger d",
      "backup danger",
      "failed",
      "kept warning c",
      "backup warning",
      "needed a",
      "blocked e",
      "preparing",
      "building b",
    ]);
  });

  test.each([
    [
      "unreachable",
      "Qdrant에 닿지 못해 검색이 멈췄습니다",
      "Qdrant는 검색 사본을 담아 두는 데이터베이스입니다. 모든 지식베이스의 검색이 오류로 답합니다. 그동안 넣은 문서는 '수집 중'으로 남았다가 Qdrant가 돌아오면 저절로 마칩니다. Qdrant 컨테이너가 돌고 있는지 확인하세요.",
    ],
    [
      "bad_key",
      "Qdrant가 비밀 키를 받지 않아 검색이 멈췄습니다",
      "모든 지식베이스의 검색이 오류로 답합니다. 그동안 넣은 문서는 '수집 중'으로 남습니다. Qdrant와 서버, 작업자에 적은 비밀 키가 같은지 확인한 뒤 다시 띄우세요.",
    ],
    [
      "worker_bad_key",
      "Qdrant가 작업자의 비밀 키를 받지 않아 새 문서가 검색에 반영되지 않습니다",
      "이미 준비를 마친 지식베이스는 검색됩니다. 아직 준비 중인 지식베이스의 검색은 오류로 답합니다. 새로 넣은 문서는 '수집 중'으로 남고, 고친 문서는 반영될 때까지 검색에 나오지 않습니다. 작업자에 적은 비밀 키가 Qdrant와 같은지 확인한 뒤 작업자를 다시 띄우세요.",
    ],
    [
      "no_space",
      "Qdrant가 새 조각을 받지 못하고 있습니다",
      "Qdrant의 디스크에 남은 자리가 없습니다. 그동안 넣은 문서는 '수집 중'으로 남습니다. 자리를 늘리면 저절로 이어서 마칩니다.",
    ],
    [
      "rejected",
      "Qdrant가 새 조각을 받지 못하고 있습니다",
      "Qdrant가 요청을 거절했습니다. 그동안 넣은 문서는 '수집 중'으로 남습니다. Qdrant 컨테이너의 로그에서 까닭을 확인하세요.",
    ],
  ] as const)("상태 %s 의 글은 보드와 명세의 글자 그대로다", (status, title, body) => {
    const items = attentionItems(
      [],
      anInstallation(),
      aBackupStatus(),
      NO_FAILED,
      aSearchCopy({ status }),
    );
    expect(items).toEqual([{ kind: "qdrant", key: "qdrant", status, title, body }]);
  });

  test("작업자의 키만 틀린 줄이 서면 검색을 준비하는 줄은 숨는다", () => {
    const items = attentionItems(
      [],
      anInstallation(),
      aBackupStatus(),
      NO_FAILED,
      aSearchCopy({ status: "worker_bad_key", knowledge_bases: PREPARING }),
    );
    expect(linesOf(items)).toEqual(["qdrant worker_bad_key"]);
  });

  test("채우는 것이 없으면 검색을 준비하는 줄이 없다", () => {
    const items = attentionItems([], anInstallation(), aBackupStatus(), NO_FAILED, aSearchCopy());
    expect(items).toEqual([]);
  });
});
