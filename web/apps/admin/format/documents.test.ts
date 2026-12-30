// 문서 하나의 화면이 쓰는 글자(admin 16). 형식 이름, 크기, 조각의 근거 위치와 차례를 본다.

import { describe, expect, test } from "vitest";
import type { ChunkRow } from "../api/documents/view";
import { documentRow } from "../testing/documents";
import {
  chunkNumber,
  chunkPickerLabel,
  type DocumentIndex,
  fileTypeOf,
  indexedKnowledgeBases,
  indexStatusText,
  modelChangedWarning,
  locationLine,
  searchSentences,
  sizeOf,
  waitingAlert,
} from "./documents";

function indexRow(overrides: Partial<DocumentIndex> = {}): DocumentIndex {
  return {
    knowledge_base_id: "0190f2c1-0000-7000-8000-0000000000a1",
    knowledge_base: "설비",
    index_version: "current",
    status: "indexed",
    chunk_count: 12,
    error_code: null,
    old_settings: false,
    missing_by_model: false,
    model_changed: false,
    copy_waiting: null,
    ...overrides,
  };
}

describe("지식베이스마다의 색인 상태 줄", () => {
  test("현재 버전에 조각이 있으면 그 버전에서 검색된다고 쓴다", () => {
    expect(indexStatusText(indexRow(), 3)).toBe("색인 버전 3에서 검색됩니다");
  });

  test("색인했는데 조각이 없으면 검색되지 않는다고 쓴다", () => {
    expect(indexStatusText(indexRow({ chunk_count: 0 }), 3)).toBe(
      "색인 버전 3에 없어 검색되지 않습니다",
    );
  });

  test("아직 반영 중이거나 색인 상태 행이 없으면 반영하는 중이라고 쓴다", () => {
    expect(indexStatusText(indexRow({ status: "pending", chunk_count: 0 }), 3)).toBe(
      "색인 버전 3에 반영하는 중입니다",
    );
    expect(indexStatusText(indexRow({ status: null, chunk_count: 0 }), 3)).toBe(
      "색인 버전 3에 반영하는 중입니다",
    );
  });

  test("색인에 실패한 현재 버전은 남은 조각이 있는지로 검색되는지를 쓴다", () => {
    expect(indexStatusText(indexRow({ status: "failed", chunk_count: 0 }), 3)).toBe(
      "색인 버전 3에 없어 검색되지 않습니다",
    );
    expect(indexStatusText(indexRow({ status: "failed" }), 3)).toBe("색인 버전 3에서 검색됩니다");
  });

  test("옛 설정의 조각이 있으면 색인 상태와 상관없이 옛 설정으로 검색된다고 쓴다", () => {
    for (const status of ["indexed", "failed", "pending", null] as const) {
      expect(indexStatusText(indexRow({ status, old_settings: true }), 3)).toBe(
        "색인 버전 3에서 옛 설정으로 검색됩니다",
      );
    }
  });

  test("파일을 읽지 못한 문서는 색인 상태 행이 없어도 남은 조각으로 가른다", () => {
    expect(indexStatusText(indexRow({ status: null }), 3, "failed")).toBe(
      "색인 버전 3에서 검색됩니다",
    );
    expect(indexStatusText(indexRow({ status: null, chunk_count: 0 }), 3, "failed")).toBe(
      "색인 버전 3에 없어 검색되지 않습니다",
    );
  });

  test("만드는 중인 버전의 실패는 색인에 실패했다고 쓴다", () => {
    expect(indexStatusText(indexRow({ index_version: "building", status: "failed" }), 4)).toBe(
      "새 색인 버전 색인에 실패했습니다",
    );
  });

  test("만드는 중인 버전은 새 색인 버전이라 부른다", () => {
    expect(indexStatusText(indexRow({ index_version: "building", status: "pending" }), 4)).toBe(
      "새 색인 버전에 반영하는 중입니다",
    );
    expect(indexStatusText(indexRow({ index_version: "building" }), 4)).toBe(
      "새 색인 버전에 반영했습니다",
    );
  });

  test("버전 번호를 모르면 번호 없이 현재 색인 버전이라 쓴다", () => {
    expect(indexStatusText(indexRow(), null)).toBe("현재 색인 버전에서 검색됩니다");
  });
});

describe("문서가 든 지식베이스", () => {
  const A = "0190f2c1-0000-7000-8000-0000000000a1";
  const B = "0190f2c1-0000-7000-8000-0000000000a2";

  test("같은 지식베이스의 두 버전은 한 번만 세고 서버가 준 차례를 지킨다", () => {
    const { indexes } = documentRow({
      indexes: [
        {
          knowledge_base_id: A,
          knowledge_base: "설비",
          index_version: "current",
          status: "indexed",
          chunk_count: 86,
          error_code: null,
          old_settings: false,
          missing_by_model: false,
          model_changed: false,
          copy_waiting: null,
        },
        {
          knowledge_base_id: A,
          knowledge_base: "설비",
          index_version: "building",
          status: "pending",
          chunk_count: 0,
          error_code: null,
          old_settings: false,
          missing_by_model: false,
          model_changed: false,
          copy_waiting: null,
        },
        {
          knowledge_base_id: B,
          knowledge_base: "전사",
          index_version: "current",
          status: "indexed",
          chunk_count: 41,
          error_code: null,
          old_settings: false,
          missing_by_model: false,
          model_changed: false,
          copy_waiting: null,
        },
      ],
    });
    expect(indexedKnowledgeBases(indexes)).toEqual([
      { id: A, name: "설비", chunkCount: 86 },
      { id: B, name: "전사", chunkCount: 41 },
    ]);
  });

  test("현재 버전이 없는 지식베이스의 조각 수는 0이다", () => {
    const { indexes } = documentRow({
      indexes: [
        {
          knowledge_base_id: A,
          knowledge_base: "설비",
          index_version: "building",
          status: "pending",
          chunk_count: 7,
          error_code: null,
          old_settings: false,
          missing_by_model: false,
          model_changed: false,
          copy_waiting: null,
        },
      ],
    });
    expect(indexedKnowledgeBases(indexes)).toEqual([{ id: A, name: "설비", chunkCount: 0 }]);
  });

  test("지식베이스에 들지 않은 문서는 빈 목록이다", () => {
    expect(indexedKnowledgeBases([])).toEqual([]);
  });

  test("고르는 칸의 글은 이름 뒤에 조각 수를 붙인다", () => {
    expect(chunkPickerLabel({ id: A, name: "설비", chunkCount: 86 })).toBe("설비 (조각 86)");
  });
});

describe("형식 이름", () => {
  test("아는 형식은 짧은 이름이고 모르는 형식은 서버가 준 글자 그대로다", () => {
    expect(fileTypeOf("application/pdf")).toBe("PDF");
    expect(
      fileTypeOf("application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    ).toBe("DOCX");
    // 서버가 HWPX 문서에 적는 형식 글자다(`domain/media_types.py` 의 `HWPX_MIME`).
    expect(fileTypeOf("application/hwp+zip")).toBe("HWPX");
    expect(fileTypeOf("text/plain")).toBe("text/plain");
  });
});

describe("크기", () => {
  test("1MB 이상은 MB, 1KB 이상은 KB, 그보다 작으면 바이트다", () => {
    expect(sizeOf(2_516_582)).toBe("2.4MB");
    expect(sizeOf(1_048_576)).toBe("1.0MB");
    // 소수 첫째 자리로 올리면 1024.0KB 가 되는 값은 MB 로 쓴다.
    expect(sizeOf(1_048_575)).toBe("1.0MB");
    expect(sizeOf(1_048_000)).toBe("1023.4KB");
    expect(sizeOf(2_048)).toBe("2.0KB");
    expect(sizeOf(1_023)).toBe("1023B");
    expect(sizeOf(0)).toBe("0B");
  });
});

describe("조각의 차례", () => {
  test("서버의 0부터 센 번호를 1부터 센다", () => {
    expect(chunkNumber({ ordinal: 0 })).toBe(1);
    expect(chunkNumber({ ordinal: 40 })).toBe(41);
  });
});

describe("근거 위치 한 줄", () => {
  const base: Omit<ChunkRow["location"], "block_kind"> = {
    page: 12,
    section: ["3. 점검 주기", "3.2 월간 점검"],
    block_range: [3, 5],
  };

  test("쪽, 절 경로, 첫 블록이 표이면 표를 차례로 쓴다", () => {
    expect(locationLine({ ...base, block_kind: "table" })).toBe(
      "12쪽, 3. 점검 주기 > 3.2 월간 점검, 표",
    );
  });

  test("문단이나 제목으로 시작하면 종류를 붙이지 않고, 목록 항목이면 목록을 붙인다", () => {
    expect(locationLine({ ...base, block_kind: "paragraph" })).toBe(
      "12쪽, 3. 점검 주기 > 3.2 월간 점검",
    );
    expect(locationLine({ ...base, block_kind: "heading" })).toBe(
      "12쪽, 3. 점검 주기 > 3.2 월간 점검",
    );
    expect(locationLine({ ...base, block_kind: "list_item" })).toBe(
      "12쪽, 3. 점검 주기 > 3.2 월간 점검, 목록",
    );
  });

  test("쪽이 없는 형식은 쪽을 빼고 절이 없으면 절을 뺀다", () => {
    expect(locationLine({ ...base, page: null, block_kind: "paragraph" })).toBe(
      "3. 점검 주기 > 3.2 월간 점검",
    );
    expect(locationLine({ ...base, section: [], block_kind: "paragraph" })).toBe("12쪽");
    expect(
      locationLine({ page: null, section: [], block_kind: "paragraph", block_range: [0, 0] }),
    ).toBe("");
  });
});

describe("문서 화면의 알림에 적는 검색 여부", () => {
  const failed = { overall_status: "failed", overall_error_code: "embedding_unavailable" } as const;

  test("한 줄이 없으면 아무 글도 없다", () => {
    expect(searchSentences(documentRow())).toEqual([]);
  });

  test("실패했고 옛 설정의 조각이 남았으면 다시 수집이 성공하면 바뀐다고 쓴다", () => {
    expect(searchSentences(documentRow({ ...failed, notice: "old_settings" }))).toEqual([
      "옛 설정으로 만든 조각으로 계속 검색됩니다. 다시 수집이 성공하면 새 설정으로 만든 조각으로 바뀝니다.",
    ]);
  });

  test("다시 수집하는 동안 옛 설정의 조각으로 검색되면 새 설정으로 만들면 바뀐다고 쓴다", () => {
    for (const overall_status of ["waiting", "ingesting", "indexed"] as const) {
      expect(searchSentences(documentRow({ overall_status, notice: "old_settings" }))).toEqual([
        "옛 설정으로 만든 조각으로 계속 검색됩니다. 새 설정으로 조각을 만들면 바뀝니다.",
      ]);
    }
  });

  test("지금 설정의 조각이 남은 실패는 검색은 그대로라고 쓴다", () => {
    expect(searchSentences(documentRow({ ...failed, notice: "still_searchable" }))).toEqual([
      "앞서 만든 조각이 지금 내용에 맞아 검색은 그대로 됩니다.",
    ]);
  });

  test("빠진 지식베이스는 모델을 바꾼 재색인 때문인지에 따라 다른 글로 쓴다", () => {
    const document = documentRow({
      ...failed,
      notice: "not_searchable",
      indexes: [
        indexRow({ knowledge_base_id: "a", knowledge_base: "법무", chunk_count: 0 }),
        indexRow({
          knowledge_base_id: "b",
          knowledge_base: "영업 지원",
          chunk_count: 0,
          missing_by_model: true,
          model_changed: false,
          copy_waiting: null,
        }),
        indexRow({ knowledge_base_id: "c", knowledge_base: "전사 지식" }),
      ],
    });

    expect(searchSentences(document)).toEqual([
      "임베딩 모델을 바꾼 재색인이라 옛 조각을 쓸 수 없어 영업 지원에서는 검색되지 않습니다. 다시 수집이 성공하면 다시 검색됩니다.",
      "지금 내용으로 만든 조각이 없어 법무에서는 검색되지 않습니다. 다시 수집이 성공하면 검색됩니다.",
    ]);
  });

  test("같은 까닭으로 빠진 지식베이스는 이름을 이어 한 번 쓴다", () => {
    const document = documentRow({
      ...failed,
      notice: "not_searchable",
      indexes: [
        indexRow({ knowledge_base_id: "a", knowledge_base: "법무", chunk_count: 0 }),
        indexRow({ knowledge_base_id: "b", knowledge_base: "영업 지원", chunk_count: 0 }),
      ],
    });

    expect(searchSentences(document)).toEqual([
      "지금 내용으로 만든 조각이 없어 법무, 영업 지원에서는 검색되지 않습니다. 다시 수집이 성공하면 검색됩니다.",
    ]);
  });

  test("만드는 중인 버전에만 조각이 없는 지식베이스는 적지 않는다", () => {
    const document = documentRow({
      ...failed,
      notice: "not_searchable",
      indexes: [
        indexRow({ knowledge_base_id: "a", knowledge_base: "법무" }),
        indexRow({
          knowledge_base_id: "a",
          knowledge_base: "법무",
          index_version: "building",
          chunk_count: 0,
        }),
        indexRow({ knowledge_base_id: "b", knowledge_base: "영업 지원", chunk_count: 0 }),
      ],
    });

    expect(searchSentences(document)).toEqual([
      "지금 내용으로 만든 조각이 없어 영업 지원에서는 검색되지 않습니다. 다시 수집이 성공하면 검색됩니다.",
    ]);
  });

  test("어느 지식베이스에도 들지 않은 실패한 문서에는 더 적지 않는다", () => {
    const document = documentRow({ ...failed, notice: "not_searchable", indexes: [] });

    expect(searchSentences(document)).toEqual([]);
  });
});

describe("임베딩 모델이 바뀐 지식베이스", () => {
  const failed = { overall_status: "failed", overall_error_code: "embedding_unavailable" } as const;
  const title = "설치의 임베딩 모델이 바뀌었습니다";

  test("현재 버전에 조각이 있으면 검색된다고 하지 않고 안 될 수 있다고 쓴다", () => {
    for (const old_settings of [false, true]) {
      expect(indexStatusText(indexRow({ model_changed: true, old_settings }), 3)).toBe(
        "색인 버전 3에서 검색이 안 될 수 있습니다",
      );
    }
  });

  test("조각이 없으면 검색되지 않는다고 그대로 쓴다", () => {
    expect(indexStatusText(indexRow({ model_changed: true, chunk_count: 0 }), 3)).toBe(
      "색인 버전 3에 없어 검색되지 않습니다",
    );
  });

  test("지식베이스가 하나면 이 지식베이스라고 알린다", () => {
    const document = documentRow({ indexes: [indexRow({ model_changed: true })] });

    expect(modelChangedWarning(document)).toEqual({
      title,
      body: "재색인이 끝날 때까지 이 지식베이스의 검색이 오류로 답할 수 있습니다.",
    });
  });

  test("지식베이스가 둘 이상이면 바뀐 곳의 이름을 쓴다", () => {
    const document = documentRow({
      indexes: [
        indexRow({ knowledge_base_id: "a", knowledge_base: "법무", model_changed: true }),
        indexRow({ knowledge_base_id: "b", knowledge_base: "영업 지원" }),
      ],
    });

    expect(modelChangedWarning(document)?.body).toBe(
      "재색인이 끝날 때까지 지식베이스 법무의 검색이 오류로 답할 수 있습니다.",
    );
  });

  test("바뀐 곳이 없으면 알리지 않는다", () => {
    expect(modelChangedWarning(documentRow())).toBeNull();
    expect(modelChangedWarning(documentRow({ indexes: [] }))).toBeNull();
  });

  test("빠진 곳이 바뀐 지식베이스면 다시 수집하면 된다고 약속하지 않는다", () => {
    const document = documentRow({
      ...failed,
      notice: "not_searchable",
      indexes: [
        indexRow({
          knowledge_base_id: "a",
          knowledge_base: "법무",
          chunk_count: 0,
          model_changed: true,
          copy_waiting: null,
        }),
        indexRow({
          knowledge_base_id: "b",
          knowledge_base: "영업 지원",
          chunk_count: 0,
          missing_by_model: true,
          model_changed: true,
          copy_waiting: null,
        }),
        indexRow({ knowledge_base_id: "c", knowledge_base: "전사 지식", chunk_count: 0 }),
      ],
    });

    expect(searchSentences(document)).toEqual([
      "지금 내용으로 만든 조각이 없어 법무, 영업 지원에서는 검색되지 않습니다.",
      "지금 내용으로 만든 조각이 없어 전사 지식에서는 검색되지 않습니다. 다시 수집이 성공하면 검색됩니다.",
    ]);
  });

  test("바뀐 곳과 옛 설정인 곳이 함께면 계속 검색되는 곳의 이름을 쓴다", () => {
    const indexes = [
      indexRow({ knowledge_base_id: "a", knowledge_base: "법무", model_changed: true }),
      indexRow({ knowledge_base_id: "b", knowledge_base: "영업 지원", old_settings: true }),
      indexRow({ knowledge_base_id: "c", knowledge_base: "전사 지식" }),
    ];

    expect(searchSentences(documentRow({ ...failed, notice: "old_settings", indexes }))).toEqual([
      "영업 지원에서는 옛 설정으로 만든 조각으로 계속 검색됩니다. 다시 수집이 성공하면 새 설정으로 만든 조각으로 바뀝니다.",
    ]);
    expect(searchSentences(documentRow({ notice: "old_settings", indexes }))).toEqual([
      "영업 지원에서는 옛 설정으로 만든 조각으로 계속 검색됩니다. 새 설정으로 조각을 만들면 바뀝니다.",
    ]);
  });
});

describe("검색 사본에 반영되기를 기다리는 문서", () => {
  test.each([
    ["waiting_unreachable", "Qdrant가 돌아오기를 기다립니다", "그때까지 이 문서는 검색에 나오지"],
    ["waiting_no_space", "Qdrant에 자리가 나기를 기다립니다", "자리를 늘리면 저절로 마칩니다."],
    ["waiting_refused", "Qdrant가 다시 받기를 기다립니다", "대시보드의 알림을 확인하세요."],
  ] as const)("%s 는 까닭마다 제목과 글이 다르다", (notice, title, part) => {
    const alert = waitingAlert(notice);

    expect(alert?.title).toBe(title);
    expect(alert?.body).toContain(part);
  });

  test("기다리지 않는 문서에는 알림이 없고, 기다리는 문서에는 검색 여부의 글을 따로 적지 않는다", () => {
    expect(waitingAlert(null)).toBeNull();
    expect(waitingAlert("old_settings")).toBeNull();
    expect(searchSentences(documentRow({ notice: "waiting_unreachable" }))).toEqual([]);
  });

  test("사본에 반영되기를 기다리는 버전은 조각이 있어도 반영하는 중이라고 쓴다", () => {
    expect(indexStatusText(indexRow({ copy_waiting: "queued" }), 3)).toBe(
      "색인 버전 3에 반영하는 중입니다",
    );
    expect(indexStatusText(indexRow({ copy_waiting: "unreachable", old_settings: true }), 3)).toBe(
      "색인 버전 3에 반영하는 중입니다",
    );
  });

  test("조각을 지운 것이 사본에 반영되기를 기다려도 실패한 버전은 반영하는 중이라고 쓰지 않는다", () => {
    expect(
      indexStatusText(indexRow({ status: "failed", chunk_count: 0, copy_waiting: "queued" }), 3),
    ).toBe(indexStatusText(indexRow({ status: "failed", chunk_count: 0 }), 3));
  });
});
