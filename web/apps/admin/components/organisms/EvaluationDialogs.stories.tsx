// 검색 평가의 창 견본(보드 set-query, set-delete). 질의 수정 창(글귀가 문서에 없을 때), 질의 추가 창(처음, 빈 칸), 평가 세트의
// 생성 창과 삭제 창, 질의의 삭제 창이다. 창은 값을 props 로만 받으므로 견본은 값을 고정해 그린다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, within } from "storybook/test";
import { failureOf } from "../../api/failure";
import { formOf, type QueryForm } from "../../format/evaluationForms";
import { EvaluationQueryDialog } from "./EvaluationQueryDialog";
import {
  EvaluationQueryDeleteDialog,
  EvaluationSetDeleteDialog,
  EvaluationSetFormDialog,
} from "./EvaluationSetDialogs";

const meta = {
  title: "organisms/EvaluationDialogs",
  parameters: { layout: "fullscreen" },
} satisfies Meta;

export default meta;
type Story = StoryObj<typeof meta>;

const SOURCES = ["nas-policies", "nas-sales", "upload"];

const REFUSED = failureOf(422, {
  type: "about:blank",
  title: "저장하지 않았습니다",
  status: 422,
  code: "passage_not_in_document",
  request_id: "0190f2c1-aaaa-7000-8000-00000000007a",
});

const EDITING: QueryForm = {
  query: "해외 출장 숙박비 상한은 직급마다 얼마인가요?",
  style: null,
  tags: "출장비, 표",
  evidence: [
    {
      id: 1,
      source: "nas-policies",
      key: "policies/출장/2026 출장 규정.docx",
      kind: "passage",
      passage: "해외 출장 숙박비는 별표 2의 직급별 상한 안에서 실비로 정산한다",
      page: "",
    },
    {
      id: 2,
      source: "nas-policies",
      key: "policies/출장/별표.pdf",
      kind: "page",
      passage: "",
      page: "3",
    },
  ],
};

/** 질의 수정 창. 첫 기대 근거의 글귀가 문서에 없어 저장이 거절됐다. */
export const QueryPassageRefused: Story = {
  render: () => (
    <EvaluationQueryDialog
      mode="edit"
      value={EDITING}
      onChange={fn()}
      sources={SOURCES}
      estimate="sentence"
      issues={{
        evidence: new Map([
          [
            1,
            {
              passage:
                "이 글귀가 문서에 없습니다. 문서의 문장을 그대로 옮겨 적거나 방식을 바꾸세요.",
            },
          ],
        ]),
      }}
      pending={false}
      failure={REFUSED}
      onSubmit={fn()}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    const dialog = within(within(canvasElement).getByRole("dialog", { name: "질의 수정" }));
    await expect(dialog.getByText("자동")).toBeTruthy();
    await expect(dialog.getByText(/이 글귀가 문서에 없습니다/u)).toBeTruthy();
    await expect(dialog.getByRole("group", { name: "기대 근거 2" })).toBeTruthy();
  },
};

/** 질의 추가 창의 처음 모습. 저장을 눌러 빈 칸을 알린 채다. */
export const QueryCreateBlank: Story = {
  render: () => (
    <EvaluationQueryDialog
      mode="create"
      value={formOf(null)}
      onChange={fn()}
      sources={SOURCES}
      estimate={null}
      issues={{
        query: "질의를 적으세요.",
        evidence: new Map([[1, { key: "문서 키를 적으세요.", passage: "글귀를 적으세요." }]]),
      }}
      pending={false}
      failure={null}
      onSubmit={fn()}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("질의를 적으세요.")).toBeTruthy();
  },
};

/** 평가 세트 생성 창. */
export const SetCreate: Story = {
  render: () => (
    <EvaluationSetFormDialog
      mode="create"
      value={{ name: "", description: "" }}
      onChange={fn()}
      issues={{}}
      pending={false}
      failure={null}
      onSubmit={fn()}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("dialog", { name: "평가 세트 생성" }),
    ).toBeTruthy();
  },
};

const RUNS = {
  count: 5,
  baseline_count: 1,
  baseline_started_at: new Date(2026, 11, 2, 14, 10).toISOString(),
};

/** 평가 세트 삭제 창(그려 둔 보드 set-delete). 함께 삭제되는 평가 실행의 수를 보인다. */
export const SetDelete: Story = {
  render: () => (
    <EvaluationSetDeleteDialog
      id="0190f2c1-0000-7000-8000-000000000001"
      name="사내 규정 질의"
      queryCount={310}
      runs={RUNS}
      schedules={{ count: 1, schedule: "0 3 * * 1" }}
      blocked={null}
      readFailure={null}
      pending={false}
      failure={null}
      onConfirm={fn()}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("310건")).toBeTruthy();
  },
};

/** 도는 평가가 있어 삭제할 수 없다(그려 둔 보드 set-delete-busy). */
export const SetDeleteBusy: Story = {
  render: () => (
    <EvaluationSetDeleteDialog
      id="0190f2c1-0000-7000-8000-000000000001"
      name="사내 규정 질의"
      queryCount={310}
      runs={{ ...RUNS, count: 6 }}
      schedules={{ count: 1, schedule: "0 3 * * 1" }}
      blocked={{
        title: "도는 평가가 있어 삭제할 수 없습니다",
        body: "12-23 09:52에 시작한 평가가 310건 중 124건까지 돌았습니다. 먼저 취소한 뒤 삭제하세요.",
        action: "평가 취소",
        onCancel: fn(),
      }}
      readFailure={null}
      pending={false}
      failure={null}
      onConfirm={fn()}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    const dialog = within(canvasElement);
    await expect(dialog.getByRole("button", { name: "평가 취소" })).toBeTruthy();
    await expect(
      dialog.getByRole("button", { name: "평가 세트 삭제" }).hasAttribute("disabled"),
    ).toBe(true);
  },
};

/** 질의 삭제 창. */
export const QueryDelete: Story = {
  render: () => (
    <EvaluationQueryDeleteDialog
      query="해외 출장 숙박비 상한은 직급마다 얼마인가요?"
      pending={false}
      failure={null}
      onConfirm={fn()}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByText(
        "이 질의를 삭제합니다. 지난 평가 실행에는 그때의 사본이 남습니다.",
      ),
    ).toBeTruthy();
  },
};
