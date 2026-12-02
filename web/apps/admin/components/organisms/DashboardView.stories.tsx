// 대시보드 본문의 견본(보드 dash, dash-empty, dash-error, dash-m). 틀(AdminFrame) 안에서 그린다. 기본 화면, 검색이 없는 화면, 색인
// 버전을 만드는 중, 첫 설치, 읽지 못한 채 값이 남은 화면과 값이 없는 화면, 읽는 중이다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, within } from "storybook/test";
import { RequestFailure } from "../../api/failure";
import { aDashboard, aKnowledgeBase, anEmptyDashboard } from "../../testing/dashboard";
import { aPushSource, aRecord, aSource, at } from "../../testing/sources";
import { Button } from "@rag-engine/ui";
import { ReadFailureAlert } from "../molecules/ReadFailureAlert";
import { ScreenHeader } from "../molecules/ScreenHeader";
import { AdminFrame } from "../templates/AdminFrame";
import { AccountMenu } from "./AccountMenu";
import { AdminNav } from "./AdminNav";
import { DashboardView } from "./DashboardView";

const account = (
  <AccountMenu
    name="ops-lead"
    tier="system_admin"
    pending={false}
    failed={false}
    onLogOut={fn(() => Promise.resolve())}
  />
);

const NOW = new Date(2026, 10, 26, 19, 38, 30);
const RUNNING = {
  status: "running",
  started_at: at(11, 26, 19, 26),
  finished_at: null,
} as const;

const SOURCES = [
  aSource({
    name: "nas-manuals",
    last_sync: aRecord({ status: "failed", failure_code: "source_unreadable" }),
  }),
  aSource({
    name: "nas-handbook",
    schedule: "0 */6 * * *",
    next_run_at: at(11, 27, 0, 0),
    last_sync: aRecord(RUNNING),
  }),
  aSource({
    name: "nas-policies",
    schedule: "0 3 * * 1",
    next_run_at: null,
    paused: true,
    last_sync: aRecord({ started_at: at(11, 23, 3, 0), finished_at: at(11, 23, 3, 1) }),
  }),
  aPushSource("groupware-push"),
  aPushSource("upload", 12),
];

function header(readAt: string | null) {
  return (
    <ScreenHeader
      title="대시보드"
      description={
        readAt === null
          ? "30초마다 새로 읽습니다."
          : `30초마다 새로 읽습니다. ${readAt}에 읽었습니다.`
      }
      action={<Button variant="secondary">새로 고침</Button>}
    />
  );
}

const meta = {
  title: "organisms/DashboardView",
  component: DashboardView,
  parameters: { layout: "fullscreen" },
  decorators: [
    (Story) => (
      <AdminFrame nav={<AdminNav current="dashboard" />} account={account}>
        {header("19:38")}
        <Story />
      </AdminFrame>
    ),
  ],
  args: {
    dashboard: aDashboard(),
    sources: SOURCES,
    knowledgeBases: [aKnowledgeBase()],
    reading: false,
    now: NOW,
  },
} satisfies Meta<typeof DashboardView>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 숫자 카드, 원천 표, 색인 칸이 선 기본 화면. */
export const Default: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("link", { name: "수집 대기 문서 3 건 보기" })).toBeTruthy();
    await expect(canvas.getByRole("link", { name: "실패한 문서 2 건 보기" })).toBeTruthy();
    await expect(canvas.getByText("182ms")).toBeTruthy();
    await expect(canvas.getByText("12분째")).toBeTruthy();
    await expect(canvas.getByText("만드는 중인 색인 버전이 없습니다.")).toBeTruthy();
  },
};

/** 최근 24시간에 검색이 한 건도 없다. */
export const NoSearches: Story = {
  args: {
    dashboard: aDashboard({
      search_latency: { window_hours: 24, count: 0, p50_ms: null, p95_ms: null },
    }),
  },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("최근 24시간 검색 없음")).toBeTruthy();
  },
};

/** 새 색인 버전을 만드는 중이다. 설정이 바뀌어 다시 색인할 때가 되었다는 말도 함께 선다. */
export const Building: Story = {
  args: {
    knowledgeBases: [
      aKnowledgeBase({
        reindex_needed: true,
        building: {
          index_version_id: "0190f2c1-0000-7000-8000-0000000000d4",
          total: 1284,
          pending: 1000,
          indexed: 280,
          failed: 4,
        },
      }),
    ],
  },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByText(
        "새 색인 버전을 만드는 중입니다. 문서 1,284건 가운데 284건을 처리했습니다.",
      ),
    ).toBeTruthy();
  },
};

/** 문서가 하나도 없는 첫 설치. 숫자와 표 대신 시작 안내만 선다. */
export const FirstRun: Story = {
  args: { dashboard: anEmptyDashboard(), sources: [], knowledgeBases: [] },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("link", { name: "파일 올리기" })).toBeTruthy();
    await expect(canvas.queryByRole("table", { name: "원천" })).toBeNull();
  },
};

/** 값을 새로 읽지 못했다. 마지막으로 읽은 값은 그대로 두고 위에 알림이 선다. */
export const ReadFailedWithValues: Story = {
  decorators: [
    (Story) => (
      <>
        <ReadFailureAlert
          since={new Date(2026, 10, 26, 19, 39)}
          readAt={new Date(2026, 10, 26, 19, 38)}
          error={new RequestFailure(null, null)}
        />
        <Story />
      </>
    ),
  ],
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("status").textContent).toContain("아래는 19:38에 읽은 값입니다.");
    await expect(canvas.getByRole("link", { name: "실패한 문서 2 건 보기" })).toBeTruthy();
  },
};

/** 한 번도 읽지 못한 채 서버에 닿지 못했다. 알림만 선다. */
export const ReadFailed: Story = {
  args: { dashboard: null, sources: null, knowledgeBases: null },
  decorators: [
    (Story) => (
      <>
        <ReadFailureAlert
          since={new Date(2026, 10, 26, 19, 38)}
          readAt={null}
          error={new RequestFailure(null, null)}
        />
        <Story />
      </>
    ),
  ],
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole("status").textContent).toContain(
      "서버에 닿지 않습니다",
    );
  },
};

/** 아직 읽는 중이다. */
export const Loading: Story = {
  args: { dashboard: null, sources: null, knowledgeBases: null, reading: true },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("progressbar", { name: "대시보드를 읽는 중" }),
    ).toBeTruthy();
  },
};
