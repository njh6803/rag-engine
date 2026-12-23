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
  locationLine,
  sizeOf,
} from "./documents";

function indexRow(overrides: Partial<DocumentIndex> = {}): DocumentIndex {
  return {
    knowledge_base_id: "0190f2c1-0000-7000-8000-0000000000a1",
    knowledge_base: "설비",
    index_version: "current",
    status: "indexed",
    chunk_count: 12,
    error_code: null,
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

  test("색인에 실패했으면 실패했다고 쓴다", () => {
    expect(indexStatusText(indexRow({ status: "failed", chunk_count: 0 }), 3)).toBe(
      "색인 버전 3 색인에 실패했습니다",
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
        },
        {
          knowledge_base_id: A,
          knowledge_base: "설비",
          index_version: "building",
          status: "pending",
          chunk_count: 0,
          error_code: null,
        },
        {
          knowledge_base_id: B,
          knowledge_base: "전사",
          index_version: "current",
          status: "indexed",
          chunk_count: 41,
          error_code: null,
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
