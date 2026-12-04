// 원천 목록 화면의 견본(보드 src-list, src-m). 틀(AdminFrame) 안에서 그린다. 기본 목록, 지운 원천까지 본 목록, 지우거나 복구하는
// 중, 취소하는 중과 취소됨, 화면의 상태 셋(읽는 중, 빈 목록, 읽지 못함)이다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, within } from "storybook/test";
import { RequestFailure } from "../../api/failure";
import { aPushSource, aRecord, aSource, at } from "../../testing/sources";
import { ReadFailureAlert } from "../molecules/ReadFailureAlert";
import { ScreenHeader } from "../molecules/ScreenHeader";
import { AdminFrame } from "../templates/AdminFrame";
import { AccountMenu } from "./AccountMenu";
import { AdminNav } from "./AdminNav";
import { SourcesView } from "./SourcesView";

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

const SCENE = [
  aSource({
    name: "nas-manuals",
    last_sync: aRecord({ status: "failed", failure_code: "source_unreadable" }),
  }),
  aSource({
    name: "nas-handbook",
    schedule: "0 */6 * * *",
    next_run_at: at(11, 27, 0, 0),
    documents: { total: 146, failed: 0, skipped: 0 },
    last_sync: aRecord(RUNNING),
  }),
  aSource({
    name: "nas-policies",
    schedule: "0 3 * * 1",
    next_run_at: null,
    paused: true,
    documents: { total: 14, failed: 0, skipped: 0 },
    last_sync: aRecord({ started_at: at(11, 23, 3, 0), finished_at: at(11, 23, 3, 1) }),
  }),
  aPushSource("groupware-push"),
  aPushSource("upload", 12),
];

const DELETED = aSource({
  name: "nas-archive",
  deleted_at: at(11, 12, 9, 0),
  documents: { total: 87, failed: 0, skipped: 0 },
});

const NO_FILTER = { name: "", kind: "all", status: "all", showDeleted: false } as const;

const meta = {
  title: "organisms/SourcesView",
  component: SourcesView,
  parameters: { layout: "fullscreen" },
  decorators: [
    (Story) => (
      <AdminFrame nav={<AdminNav current="sources" />} account={account}>
        <ScreenHeader
          title="원천"
          description="문서를 가져오는 곳입니다. 서버 폴더는 정해 둔 일정에 서버가 읽어 오고, 수집 API와 파일 올리기는 다른 시스템이나 사람이 보내 줍니다."
        />
        <Story />
      </AdminFrame>
    ),
  ],
  args: {
    sources: SCENE,
    reading: false,
    filter: NO_FILTER,
    onFilter: fn(),
    now: NOW,
    restoring: false,
    onRestore: fn(),
  },
} satisfies Meta<typeof SourcesView>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 가져오는 원천과 밀어 넣는 원천이 섞인 기본 목록. */
export const Default: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getAllByText("서버 폴더", { selector: "td" }).length).toBe(3);
    await expect(canvas.getByText("수집 API", { selector: "td" })).toBeTruthy();
    await expect(canvas.getByText("파일 올리기", { selector: "td" })).toBeTruthy();
    await expect(canvas.getByText("12분째 동기화 중")).toBeTruthy();
  },
};

/** 지운 원천도 본다. 일정부터 다음 실행까지가 합쳐져 지운 날과 복구 단추가 선다. */
export const WithDeleted: Story = {
  args: { sources: [...SCENE, DELETED], filter: { ...NO_FILTER, showDeleted: true } },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("button", { name: "nas-archive 복구" }),
    ).toBeTruthy();
  },
};

/** 지우는 중과 복구하는 중. 남은 문서 수를 알린다. */
export const Changing: Story = {
  args: {
    sources: [
      aSource({
        name: "nas-manuals",
        deleted_at: at(11, 26, 9, 0),
        change: {
          kind: "delete",
          job_id: "0190f2c1-0000-7000-8000-0000000000c1",
          status: "running",
          remaining_documents: 412,
        },
      }),
      {
        ...DELETED,
        deleted_at: null,
        change: {
          kind: "restore",
          job_id: "0190f2c1-0000-7000-8000-0000000000c2",
          status: "queued",
          remaining_documents: 87,
        },
      },
    ],
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("지우는 중")).toBeTruthy();
    await expect(canvas.getByText("복구하는 중")).toBeTruthy();
    await expect(canvas.getByText("남은 문서 412건")).toBeTruthy();
  },
};

/** 취소하는 중(도는 기록에 취소 표시)과 취소됨(`sync_cancelled`). */
export const CancelStates: Story = {
  args: {
    sources: [
      aSource({
        name: "nas-handbook",
        last_sync: aRecord({ ...RUNNING, cancel_requested_at: at(11, 26, 19, 30) }),
      }),
      aSource({
        name: "nas-wiki",
        last_sync: aRecord({ status: "failed", failure_code: "sync_cancelled" }),
      }),
    ],
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("취소하는 중")).toBeTruthy();
    await expect(canvas.getByText("취소됨")).toBeTruthy();
  },
};

/** 아직 읽는 중이다. */
export const Loading: Story = {
  args: { sources: null, reading: true },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("progressbar", { name: "원천을 읽는 중" }),
    ).toBeTruthy();
  },
};

/** 원천이 하나도 없다. */
export const Empty: Story = {
  args: { sources: [] },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("아직 원천이 없습니다.")).toBeTruthy();
  },
};

/** 한 번도 읽지 못한 채 서버에 닿지 못했다. 알림만 선다. */
export const ReadFailed: Story = {
  args: { sources: null, reading: false },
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
