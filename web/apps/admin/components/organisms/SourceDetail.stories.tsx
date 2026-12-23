// 원천 하나의 화면 견본(보드 src-detail, src-running, src-paused, src-deleted). 틀(AdminFrame) 안에서 그린다. 마지막 동기화가 실패한
// 기본 모양, 도는 동기화의 진행 막대 넷(처리한 수 나누기 목록, 목록을 받는 중, 파일이 없음, 처리한 수가 없는 옛 기록), 취소하는 중,
// 일시 중지, 지운 원천, 지우는 중과 복구하는 중, 밀어 넣는 원천, 설정 탭(`Settings`)과 설정을 고칠 수 없는 원천의 설정 주소(`SettingsLocked`)다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, within } from "storybook/test";
import { settingsOf } from "../../format/sourceSettings";
import { aPushSource, aRecord, aSource, at } from "../../testing/sources";
import { AdminFrame } from "../templates/AdminFrame";
import { AccountMenu } from "./AccountMenu";
import { AdminNav } from "./AdminNav";
import { SourceDetail } from "./SourceDetail";
import { SourceSettingsForm } from "./SourceSettingsForm";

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
  trigger: "manual",
  started_at: at(11, 26, 19, 26),
  finished_at: null,
  added: 2,
  updated: 5,
} as const;

const HISTORY = [
  aRecord({
    id: "0190f2c1-0000-7000-8000-0000000000a2",
    trigger: "schedule",
    started_at: at(11, 26, 2, 0),
    finished_at: at(11, 26, 2, 3),
  }),
  aRecord({
    id: "0190f2c1-0000-7000-8000-0000000000a3",
    trigger: "manual",
    status: "failed",
    failure_code: "sync_cancelled",
    started_at: at(11, 23, 9, 12),
    finished_at: at(11, 23, 9, 19),
    added: 210,
    updated: 0,
    deleted: 0,
    skipped: { unsupported_format: 3 },
    failed: {},
  }),
];

const RUN_RECORD = aRecord({
  id: "0190f2c1-0000-7000-8000-0000000000a9",
  ...RUNNING,
  listed: 152,
  processed: 96,
});

const HANDLERS = {
  onSync: fn(),
  onCancel: fn(),
  onPause: fn(),
  onResume: fn(),
  onDelete: fn(),
  onRestore: fn(),
};

const CHANGE = {
  job_id: "0190f2c1-0000-7000-8000-0000000000c1",
  status: "running",
  remaining_documents: 412,
} as const;

const meta = {
  title: "organisms/SourceDetail",
  component: SourceDetail,
  parameters: { layout: "fullscreen" },
  decorators: [
    (Story) => (
      <AdminFrame nav={<AdminNav current="sources" />} account={account}>
        <Story />
      </AdminFrame>
    ),
  ],
  args: {
    source: aSource({
      last_sync: aRecord({
        status: "failed",
        failure_code: "source_unreadable",
        trigger: "manual",
      }),
    }),
    records: [
      aRecord({ status: "failed", failure_code: "source_unreadable", trigger: "manual" }),
      ...HISTORY,
    ],
    now: NOW,
    pending: false,
    handlers: HANDLERS,
  },
} satisfies Meta<typeof SourceDetail>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 마지막 동기화가 실패했다. 실패한 줄 아래에 까닭이 선다. */
export const Failed: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("heading", { level: 1, name: "nas-manuals" })).toBeTruthy();
    await expect(canvas.getByText(/원천의 폴더를 읽을 수 없습니다/)).toBeTruthy();
    await expect(canvas.getByText("취소됨")).toBeTruthy();
  },
};

/** 동기화가 돌고 있다. 처리한 수 나누기 목록의 막대, 지금 동기화는 막히고 취소가 선다. */
export const Running: Story = {
  args: { source: aSource({ last_sync: RUN_RECORD }), records: [RUN_RECORD, ...HISTORY] },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("progressbar").getAttribute("aria-valuenow")).toBe("96");
    await expect(canvas.getByRole("button", { name: "동기화 취소" })).toBeTruthy();
  },
};

/** 목록을 받는 중이다. */
export const Listing: Story = {
  args: (() => {
    const record = aRecord({ ...RUNNING, listed: null, processed: null });
    return { source: aSource({ last_sync: record }), records: [record] };
  })(),
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("목록을 받는 중")).toBeTruthy();
  },
};

/** 폴더에 파일이 없다. 다 찬 막대다. */
export const NoFiles: Story = {
  args: (() => {
    const record = aRecord({ ...RUNNING, listed: 0, processed: 0 });
    return { source: aSource({ last_sync: record }), records: [record] };
  })(),
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("읽을 파일이 없습니다")).toBeTruthy();
  },
};

/** 처리한 수가 없는 옛 기록. 막대를 그리지 않는다. */
export const OldRecord: Story = {
  args: (() => {
    const record = aRecord({ ...RUNNING, listed: 152, processed: null });
    return { source: aSource({ last_sync: record }), records: [record] };
  })(),
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).queryByRole("progressbar")).toBeNull();
  },
};

/** 취소를 요청해 끝나기를 기다린다. 취소 단추는 막힌다. */
export const Cancelling: Story = {
  args: (() => {
    const record = aRecord({
      ...RUNNING,
      listed: 152,
      processed: 96,
      cancel_requested_at: at(11, 26, 19, 30),
    });
    return { source: aSource({ last_sync: record }), records: [record] };
  })(),
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("취소하는 중입니다")).toBeTruthy();
    await expect(canvas.getByRole("button", { name: "동기화 취소" }).hasAttribute("disabled")).toBe(
      true,
    );
  },
};

/** 일시 중지한 원천. 알림과 다시 시작이 선다. */
export const Paused: Story = {
  args: { source: aSource({ paused: true, next_run_at: null }), records: HISTORY },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("일시 중지된 원천입니다")).toBeTruthy();
    await expect(canvas.getByRole("button", { name: "다시 시작" })).toBeTruthy();
  },
};

/** 지운 원천. 복구 단추가 선다. */
export const Deleted: Story = {
  args: { source: aSource({ deleted_at: at(11, 12, 9, 0), next_run_at: null }), records: HISTORY },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole("button", { name: "복구" })).toBeTruthy();
  },
};

/** 지우는 중. 지우기를 요청하면 지운 표시가 붙고 문서는 뒤에서 옮긴다. 남은 문서 수가 서고 복구 단추가 막힌다. */
export const Deleting: Story = {
  args: {
    source: aSource({ deleted_at: at(11, 26, 9, 0), change: { kind: "delete", ...CHANGE } }),
    records: HISTORY,
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("nas-manuals: 지우는 중, 남은 문서 412건")).toBeTruthy();
    await expect(canvas.getByRole("button", { name: "복구" }).hasAttribute("disabled")).toBe(true);
  },
};

/** 복구하는 중. 복구를 요청하면 지운 표시가 걷힌다. 남은 문서 수가 서고 지우기만 막힌다. */
export const Restoring: Story = {
  args: {
    source: aSource({ change: { kind: "restore", ...CHANGE, remaining_documents: 87 } }),
    records: HISTORY,
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("nas-manuals: 복구하는 중, 남은 문서 87건")).toBeTruthy();
    await expect(canvas.getByRole("button", { name: "지금 동기화" }).hasAttribute("disabled")).toBe(
      false,
    );
  },
};

/** 그룹을 옮기는 중. 진행 줄에 새 그룹과 남은 문서 수가 서고, 동기화는 막히지 않는다. */
export const MovingGroup: Story = {
  args: {
    source: aSource({ change: { kind: "move_group", ...CHANGE } }),
    records: HISTORY,
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(
      canvas.getByText("nas-manuals: 문서를 engineering 그룹으로 옮기는 중입니다. 남은 문서 412건"),
    ).toBeTruthy();
    await expect(canvas.getByRole("button", { name: "지금 동기화" }).hasAttribute("disabled")).toBe(
      false,
    );
  },
};

/** 밀어 넣는 원천. 동기화 단추도 기록 표도 없다. */
export const Push: Story = {
  args: { source: aPushSource("groupware-push"), records: [] },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).queryByRole("button", { name: "지금 동기화" })).toBeNull();
  },
};

/** 설정 탭. 요약과 알림 대신 설정 양식이 서고, 지금 탭이 표시된다(보드 src-settings). */
export const Settings: Story = {
  args: {
    tab: "settings",
    settings: (
      <SourceSettingsForm
        source={aSource()}
        value={settingsOf(aSource())}
        groups={null}
        onChange={fn()}
        issues={{}}
        pending={false}
        changed={false}
        saved={false}
        picker={null}
        check={{ pending: false, outcome: null }}
        onCheck={fn()}
        onSubmit={fn()}
        onReset={fn()}
      />
    ),
  },
  play: async ({ canvasElement }) => {
    const tabs = within(canvasElement).getByRole("navigation", { name: "원천 보기" });
    await expect(
      within(tabs).getByRole("link", { name: "설정" }).getAttribute("aria-current"),
    ).toBe("page");
  },
};

/** 설정 주소를 열었지만 밀어 넣는 원천이라 고칠 수 없다. */
export const SettingsLocked: Story = {
  args: { source: aPushSource("groupware-push"), records: [], tab: "settings" },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText(/설정을 고칠 수 없습니다/)).toBeTruthy();
  },
};
