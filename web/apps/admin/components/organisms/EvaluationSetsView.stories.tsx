// 검색 평가 첫 화면의 견본(보드 eval-sets, eval-empty). 틀(AdminFrame) 안에서 제목, 탭, 표를 그린다. 기본 목록(첫 줄의 메뉴를
// 연 채), 세트가 없을 때, 50건 더 보기가 있는 목록, 읽는 중이다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, within } from "storybook/test";
import { Button } from "@rag-engine/ui";
import type { EvaluationSetRow } from "../../api/evaluations";
import { aSetDetail } from "../../testing/evaluations";
import { aKnowledgeBaseId } from "../../testing/ids";
import { ScreenHeader } from "../molecules/ScreenHeader";
import { Tabs } from "../molecules/Tabs";
import { AdminFrame } from "../templates/AdminFrame";
import { AccountMenu } from "./AccountMenu";
import { AdminNav } from "./AdminNav";
import { EvaluationSetsView } from "./EvaluationSetsView";

const account = (
  <AccountMenu
    name="ops-lead"
    tier="system_admin"
    pending={false}
    failed={false}
    onLogOut={fn(() => Promise.resolve())}
  />
);

function row(
  name: string,
  description: string,
  queryCount: number,
  needsCheck: number,
  knowledgeBase: string,
  modified: Date,
): EvaluationSetRow {
  const detail = aSetDetail(name);
  return {
    id: detail.id,
    name,
    description,
    created_at: detail.created_at,
    modified_at: modified.toISOString(),
    query_count: queryCount,
    needs_check_count: needsCheck,
    evaluated_knowledge_bases: [{ id: aKnowledgeBaseId(knowledgeBase), name: knowledgeBase }],
  };
}

const SCENE = [
  row(
    "사내 규정 질의",
    "인사팀이 모은 규정 질의",
    310,
    4,
    "전사 지식",
    new Date(2026, 11, 9, 17, 32),
  ),
  row(
    "영업 문의 질의",
    "영업 담당이 자주 받는 문의",
    84,
    2,
    "영업 지원",
    new Date(2026, 11, 10, 11, 5),
  ),
  row(
    "개발 문서 질의",
    "설계서와 매뉴얼을 찾는 질의",
    120,
    0,
    "개발 문서",
    new Date(2026, 11, 15, 15, 48),
  ),
];

const meta = {
  title: "organisms/EvaluationSetsView",
  component: EvaluationSetsView,
  parameters: { layout: "fullscreen" },
  args: {
    sets: SCENE,
    reading: false,
    hasMore: false,
    loadingMore: false,
    moreFailure: null,
    onMore: fn(),
    onCreate: fn(),
    onUpload: fn(),
    onUploadAgain: fn(),
    onDelete: fn(),
    onStart: fn(),
  },
  decorators: [
    (Story, context) => (
      <AdminFrame nav={<AdminNav current="evaluations" />} account={account}>
        <ScreenHeader
          title="검색 평가"
          description="평가 세트의 질의로 지식베이스를 검색해, 찾아야 할 문서를 얼마나 잘 찾는지 잽니다."
          action={
            context.args.sets?.length === 0 ? undefined : (
              <div className="flex flex-wrap items-center gap-2">
                <Button variant="secondary">CSV 올리기</Button>
                <Button variant="primary">평가 세트 생성</Button>
              </div>
            )
          }
        />
        {context.args.sets?.length === 0 ? null : (
          <Tabs
            label="검색 평가"
            tabs={[
              { id: "results", label: "평가 결과" },
              { id: "sets", label: "평가 세트", count: "3" },
            ]}
            current="sets"
            onSelect={fn()}
          />
        )}
        <Story />
      </AdminFrame>
    ),
  ],
} satisfies Meta<typeof EvaluationSetsView>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 기본 목록. 첫 줄의 메뉴를 연 채다. */
export const Default: Story = {
  args: { openMenuOf: "사내 규정 질의" },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("table", { name: "평가 세트" })).toBeTruthy();
    await expect(canvas.getByRole("menuitem", { name: "평가 세트 삭제" })).toBeTruthy();
    await expect(canvas.getByText("4건")).toBeTruthy();
  },
};

/** 세트가 하나도 없다. */
export const Empty: Story = {
  args: { sets: [] },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("button", { name: "CSV 올리기" })).toBeTruthy();
    await expect(canvas.getByRole("link", { name: "CSV 양식 내려받기" })).toBeTruthy();
  },
};

/** 읽지 않은 세트가 더 있다. */
export const HasMore: Story = {
  args: { hasMore: true },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole("button", { name: "50건 더 보기" })).toBeTruthy();
  },
};

/** 아직 읽는 중이다. */
export const Loading: Story = {
  args: { sets: null, reading: true },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("progressbar", { name: "평가 세트를 읽는 중" }),
    ).toBeTruthy();
  },
};
