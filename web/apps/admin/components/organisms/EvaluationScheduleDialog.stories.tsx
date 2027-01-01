// 평가 일정 창 셋의 견본(보드 sched-new, sched, sched-delete).
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, within } from "storybook/test";
import type { SchedulePreview } from "../../api/evaluations/schedules";
import { aFinishedRun, atLocal } from "../../testing/evaluationRuns";
import { aSchedule } from "../../testing/evaluationSchedules";
import { aKnowledgeBaseId } from "../../testing/ids";
import { EvaluationScheduleDeleteDialog } from "./EvaluationScheduleDeleteDialog";
import { EvaluationScheduleDialog } from "./EvaluationScheduleDialog";

/** 매주 월요일 03:00 의 다음 실행 세 번을 돌려주는 가짜 미리 보기. */
const previewWeekly: () => Promise<SchedulePreview> = fn(() =>
  Promise.resolve({
    next_runs: [atLocal(12, 28, 3, 0), atLocal(13, 4, 3, 0), atLocal(13, 11, 3, 0)],
    timezone: "Asia/Seoul",
  }),
);

const meta = {
  title: "organisms/EvaluationScheduleDialog",
  component: EvaluationScheduleDialog,
  parameters: { layout: "fullscreen" },
  args: {
    setName: "사내 규정 질의",
    queryCount: 310,
    knowledgeBaseId: aKnowledgeBaseId("전사 지식"),
    knowledgeBaseName: "전사 지식",
    judgeLock: null,
    schedule: aSchedule(),
    baseline: aFinishedRun(),
    rerankerInstalled: true,
    rerankerEnabled: true,
    preview: previewWeekly,
    onSave: fn(() => Promise.resolve()),
    onDelete: fn(),
    onClose: fn(),
  },
} satisfies Meta<typeof EvaluationScheduleDialog>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 보드 sched. 매주 월요일 03:00 의 일정을 고친다. */
export const Edit: Story = {
  play: async ({ canvasElement }) => {
    const body = within(canvasElement.ownerDocument.body);
    await expect(await body.findByText("매주 월요일 03:00에 평가합니다.")).toBeVisible();
    await expect(body.getByRole("switch", { name: "일정 켜기" })).toBeChecked();
  },
};

/** 보드 sched-new. 기준 실행이 없는 짝에 직접 쓰기로 일정을 만든다. */
export const Create: Story = {
  args: {
    setName: "개발 문서 질의",
    queryCount: 120,
    knowledgeBaseName: "개발 문서",
    knowledgeBaseId: aKnowledgeBaseId("개발 문서"),
    judgeLock: "not_allowed",
    schedule: null,
    baseline: null,
  },
  play: async ({ canvasElement }) => {
    const body = within(canvasElement.ownerDocument.body);
    await expect(body.getByText("기준 실행이 없습니다")).toBeVisible();
    await expect(await body.findByRole("list", { name: "다음 실행" })).toBeVisible();
  },
};

/** 화면이 고르기로 풀 수 없는 표현식을 가진 일정은 직접 쓰기로 열린다. */
export const EditCron: Story = {
  args: { schedule: aSchedule({ schedule: "*/7 1-5 * * *" }) },
  play: async ({ canvasElement }) => {
    const body = within(canvasElement.ownerDocument.body);
    await expect(body.getByRole("radio", { name: "직접 쓰기(cron 표현식)" })).toBeChecked();
  },
};

/** 보드 sched-delete. */
export const Delete: Story = {
  render: () => (
    <EvaluationScheduleDeleteDialog
      setName="사내 규정 질의"
      knowledgeBaseName="전사 지식"
      expression="0 3 * * 1"
      pending={false}
      failure={null}
      onConfirm={fn()}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement.ownerDocument.body).getByRole("button", { name: "일정 삭제" }),
    ).toBeVisible();
  },
};
