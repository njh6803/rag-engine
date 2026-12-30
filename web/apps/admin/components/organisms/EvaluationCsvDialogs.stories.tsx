// 평가 세트 CSV 창의 견본(보드 set-csv, set-csv-again, set-csv-done, set-csv-bad). 새 세트의 올리는 창, 있는 세트에 다시
// 올리는 창, 올린 뒤의 창, 틀린 줄의 창, 질의 수의 상한을 넘긴 창이다. 창은 값을 props 로만 받으므로 견본은 값을 고정해 그린다.
// 파일 이름과 크기, 틀린 줄의 값은 그림의 것이다. 크기를 적으려고 같은 크기의 빈 내용을 담는다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, within } from "storybook/test";
import type { ImportResult } from "../../api/evaluations";
import { aSetDetail } from "../../testing/evaluations";
import {
  CsvDoneDialog,
  CsvRejectedDialog,
  CsvUploadDialog,
  type CsvTarget,
} from "./EvaluationCsvDialogs";

const meta = {
  title: "organisms/EvaluationCsvDialogs",
  parameters: { layout: "fullscreen" },
} satisfies Meta;

export default meta;
type Story = StoryObj<typeof meta>;

const FILE = new File([new Uint8Array(86 * 1024)], "사내-규정-질의.csv", { type: "text/csv" });
const AGAIN_FILE = new File([new Uint8Array(91 * 1024)], "사내-규정-질의-12월.csv", {
  type: "text/csv",
});

const NEW: CsvTarget = {
  kind: "new",
  value: { name: "사내 규정 질의", description: "인사팀이 모은 규정 질의" },
  issues: {},
  onChange: fn(),
};

const AGAIN: CsvTarget = {
  kind: "again",
  setName: "사내 규정 질의",
  queryCount: 310,
  mode: "replace",
  onMode: fn(),
};

const RESULT: ImportResult = {
  evaluation_set: aSetDetail("사내 규정 질의"),
  received_line_count: 356,
  query_count: 324,
  evidence_count: 356,
  document_only_evidence_count: 21,
  estimated_style_count: 118,
  needs_check: {
    query_count: 3,
    problems: [{ problem: "document_not_found", query_count: 3 }],
    knowledge_base: null,
  },
};

/** 새 세트의 올리는 창. */
export const NewSet: Story = {
  render: () => (
    <CsvUploadDialog
      target={NEW}
      file={FILE}
      fileIssue={null}
      maxQueries={1000}
      pending={false}
      failure={null}
      onFile={fn()}
      onSubmit={fn()}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    const dialog = within(
      within(canvasElement).getByRole("dialog", { name: "CSV로 평가 세트 생성" }),
    );
    await expect(dialog.getByRole("table", { name: "CSV의 칸" })).toBeTruthy();
    await expect(dialog.getByRole("link", { name: "양식 내려받기" })).toBeTruthy();
  },
};

/** 있는 세트에 다시 올리는 창. 처음 고른 값은 모두 바꾸기다. */
export const Again: Story = {
  render: () => (
    <CsvUploadDialog
      target={AGAIN}
      file={AGAIN_FILE}
      fileIssue={null}
      maxQueries={1000}
      pending={false}
      failure={null}
      onFile={fn()}
      onSubmit={fn()}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole("radio", { name: "모두 바꾸기" })).toHaveProperty(
      "checked",
      true,
    );
  },
};

/** 올린 뒤. */
export const Done: Story = {
  render: () => <CsvDoneDialog result={RESULT} mode="new" onShowNeedsCheck={fn()} onClose={fn()} />,
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("button", { name: "확인 필요 3건 보기" }),
    ).toBeTruthy();
  },
};

/** 틀린 줄이 있어 저장하지 않았다. */
export const BadLines: Story = {
  render: () => (
    <CsvRejectedDialog
      target={AGAIN}
      rejection={{
        kind: "lines",
        lines: [
          { line: 14, column: "source", reason: "required", value: null, cells: null },
          { line: 52, column: "style", reason: "style_unknown", value: "문장", cells: null },
          { line: 52, column: "page", reason: "page_not_a_number", value: "십이", cells: null },
          { line: 118, column: "passage", reason: "passage_and_page", value: null, cells: null },
          { line: 207, column: null, reason: "cell_count_mismatch", value: null, cells: 9 },
        ],
        errorCount: 5,
        badLineCount: 4,
      }}
      file={AGAIN_FILE}
      pending={false}
      onFile={fn()}
      onSubmit={fn()}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole("table", { name: "틀린 줄" })).toBeTruthy();
  },
};

/** 올리면 질의가 상한을 넘어 저장하지 않았다. */
export const TooManyQueries: Story = {
  render: () => (
    <CsvRejectedDialog
      target={AGAIN}
      rejection={{ kind: "too-many", maxQueries: 1000, excess: 240 }}
      file={AGAIN_FILE}
      pending={false}
      onFile={fn()}
      onSubmit={fn()}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByText("평가 세트 하나에 1,000건까지 넣을 수 있습니다."),
    ).toBeTruthy();
  },
};
