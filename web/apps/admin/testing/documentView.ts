// 문서 하나의 화면의 견본이 쓰는 값. 그려 둔 보드 doc-view 의 장면이다. 블록 열둘(쪽 11에서 13)과 그 위의 조각 다섯(39에서 43번)이다.
// 조각의 블록 범위는 블록의 순번과 맞는다. msw 를 들이지 않아 견본(Storybook)도 가져다 쓴다.

import type { BlockRow, ChunkRow } from "../api/documents/view";
import { blockRow, chunkRow } from "./documents";

export const BOARD_BLOCKS: readonly BlockRow[] = [
  blockRow(0, { kind: "heading", level: 2, page: 11, text: "2.4 보호구" }),
  blockRow(1, {
    page: 11,
    text: "점검자는 절연 장갑과 보안경을 착용한다. 보호구는 점검 전에 손상 여부를 확인하고, 손상된 보호구는 즉시 교체한다.",
  }),
  blockRow(2, { kind: "heading", level: 1, page: 12, text: "3. 점검 주기" }),
  blockRow(3, { kind: "heading", level: 2, page: 12, text: "3.1 일일 점검" }),
  blockRow(4, {
    page: 12,
    text: "일일 점검은 매일 작업 시작 전에 실시한다. 점검 항목은 전원부 이상음, 냉각팬 작동, 표시등 상태 세 가지다. 이상이 있으면 장비를 멈추고 관리자에게 알린다.",
  }),
  blockRow(5, { kind: "heading", level: 2, page: 12, text: "3.2 월간 점검" }),
  blockRow(6, {
    page: 12,
    text: "월간 점검에서는 배전반 온도, 비상 발전기 시동, 소화 설비 압력을 확인한다.",
  }),
  blockRow(7, {
    kind: "table",
    page: 12,
    text: [
      "항목 | 기준 | 조치",
      "배전반 온도 | 60℃ 이하 | 넘으면 부하를 줄이고 보고",
      "비상 발전기 시동 | 10초 안에 시동 | 늦으면 정비 요청",
      "소화 설비 압력 | 0.7MPa 이상 | 낮으면 충전 요청",
    ].join("\n"),
  }),
  blockRow(8, { kind: "heading", level: 2, page: 13, text: "3.3 연간 점검" }),
  blockRow(9, {
    page: 13,
    text: "연간 점검은 외부 공인 기관에 맡긴다. 점검 결과서는 5년 동안 보관한다.",
  }),
  blockRow(10, { kind: "heading", level: 1, page: 13, text: "4. 기록" }),
  blockRow(11, {
    page: 13,
    text: "점검자는 점검을 마친 날 점검 일지에 결과를 적고 서명한다.",
  }),
];

/** 보드의 조각 39에서 43. 차례(0부터)는 38에서 42다. 41번이 월간 점검의 문단과 표(블록 6과 7)를 덮는다. */
export const BOARD_CHUNKS: readonly ChunkRow[] = [
  chunkRow(38, {
    text: "점검자는 절연 장갑과 보안경을 착용한다. 보호구는 점검 전에 손상 여부를 확인하고, 손상된 보호구는 즉시 교체한다.",
    location: {
      page: 11,
      section: ["2. 안전 수칙", "2.4 보호구"],
      block_kind: "heading",
      block_range: [0, 1],
    },
  }),
  chunkRow(39, {
    text: "일일 점검은 매일 작업 시작 전에 실시한다. 점검 항목은 전원부 이상음, 냉각팬 작동, 표시등 상태 세 가지다.",
    location: {
      page: 12,
      section: ["3. 점검 주기", "3.1 일일 점검"],
      block_kind: "heading",
      block_range: [2, 4],
    },
  }),
  chunkRow(40, {
    text: "월간 점검에서는 배전반 온도, 비상 발전기 시동, 소화 설비 압력을 확인한다. | 항목 | 기준 | 조치 | 배전반 온도 | 60℃ 이하 |",
    location: {
      page: 12,
      section: ["3. 점검 주기", "3.2 월간 점검"],
      block_kind: "paragraph",
      block_range: [6, 7],
    },
  }),
  chunkRow(41, {
    text: "연간 점검은 외부 공인 기관에 맡긴다. 점검 결과서는 5년 동안 보관한다.",
    location: {
      page: 13,
      section: ["3. 점검 주기", "3.3 연간 점검"],
      block_kind: "heading",
      block_range: [8, 9],
    },
  }),
  chunkRow(42, {
    text: "점검자는 점검을 마친 날 점검 일지에 결과를 적고 서명한다.",
    location: { page: 13, section: ["4. 기록"], block_kind: "heading", block_range: [10, 11] },
  }),
];
