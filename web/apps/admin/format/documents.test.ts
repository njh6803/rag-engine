// 문서 하나의 화면이 쓰는 글자(admin 16). 형식 이름, 크기, 조각의 근거 위치와 차례를 본다.

import { describe, expect, test } from "vitest";
import type { ChunkRow } from "../api/documents/view";
import { chunkNumber, fileTypeOf, locationLine, sizeOf } from "./documents";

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
