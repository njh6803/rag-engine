// 백업 화면 본문의 견본(보드 bk, bk-failed, bk-running, bk-empty, bk-off, bk-restore, bk-m). 틀(AdminFrame) 안에서 그린다. 기본 목록,
// 마지막 백업이 실패한 화면, 도는 백업이 있는 화면, 첫 설치, 켜진 예약이 없는 화면, 복원 칸을 편 화면, 줄 끝 메뉴를 연 화면,
// 더 읽을 줄이 남은 화면, 읽는 중, 읽지 못한 화면이다. 예약 표(티켓 14)는 알림과 백업 목록 사이에 서고 화면마다 그 상태의 예약이
// 선다(보통, 마지막 백업 실패, 도는 중, 처음의 빈 상태, 모두 꺼짐). 시각 글자는 서버가 알려 준 시간대(Asia/Seoul)로 쓰므로 어느 곳에서 열어도 같다.
// 누르면 일어나는 일(백업 요청, 삭제, 더 보기)은 화면 시험(`pages/BackupsPage.test`)이 본다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, within } from "storybook/test";
import { RequestFailure } from "../../api/failure";
import {
  aBackup,
  aBackupList,
  aBackupSchedule,
  aBackupScheduleList,
  aManualBackup,
  aMixedBackups,
  aMixedSchedules,
  aRunningBackup,
} from "../../testing/backups";
import { aBackupStatus, aBackupWarning } from "../../testing/dashboard";
import { expectEveryRowMenuShown } from "../../testing/rowMenus";
import { ReadFailureAlert } from "../molecules/ReadFailureAlert";
import { AdminFrame } from "../templates/AdminFrame";
import { AccountMenu } from "./AccountMenu";
import { AdminNav } from "./AdminNav";
import { BackupsView } from "./BackupsView";

const GB = 1024 ** 3;

const account = (
  <AccountMenu
    name="ops-lead"
    tier="system_admin"
    pending={false}
    failed={false}
    onLogOut={fn(() => Promise.resolve())}
  />
);

const NO_SPACE = aBackupWarning({
  kind: "latest_failed",
  code: "no_space",
  required_bytes: Math.round(2.2 * GB),
  free_bytes: Math.round(1.1 * GB),
});

const NONE_ENABLED = aBackupWarning({
  kind: "none_enabled",
  schedule_name: null,
  at: null,
  code: null,
});

const MIXED = aMixedBackups();

const meta = {
  title: "organisms/BackupsView",
  component: BackupsView,
  parameters: { layout: "fullscreen" },
  decorators: [
    (Story) => (
      <AdminFrame nav={<AdminNav current="backups" showAccounts showBackups />} account={account}>
        <Story />
      </AdminFrame>
    ),
  ],
  args: {
    list: aBackupList(MIXED, { total_bytes: Math.round(44.2 * GB) }),
    rows: MIXED,
    reading: false,
    hasMore: false,
    loadingMore: false,
    moreFailure: null,
    status: aBackupStatus(),
    schedules: aBackupScheduleList(aMixedSchedules()),
    actions: {
      create: fn(() => Promise.resolve({ kind: "started" as const })),
      remove: fn(async () => {}),
      createSchedule: fn(async () => {}),
      updateSchedule: fn(async () => {}),
      setScheduleEnabled: fn(async () => {}),
      removeSchedule: fn(async () => {}),
      previewSchedule: fn(() =>
        Promise.resolve({
          next_runs: ["2026-12-07T17:00:00Z", "2026-12-08T17:00:00Z", "2026-12-09T17:00:00Z"],
          timezone: "Asia/Seoul",
        }),
      ),
    },
    onRefresh: fn(),
    onLoadMore: fn(),
  },
} satisfies Meta<typeof BackupsView>;

export default meta;
type Story = StoryObj<typeof meta>;

/**
 * 기본 화면(보드 bk). 머리 설명 끝에 시간대가 붙고, 목록 위에 개수와 요약이 서며, 줄마다 생성 시각, 생성 방법, 크기, 상태,
 * 파일이 있다. 실패 기록은 그 줄 아래에 까닭이 서고, 복원 칸은 접혀 있다.
 */
export const Default: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("heading", { level: 1, name: "백업" })).toBeVisible();
    await expect(canvas.getByText(/시각은 Asia\/Seoul입니다\.$/)).toBeVisible();
    await expect(canvas.getByRole("button", { name: "새로 고침" })).toBeVisible();
    await expect(canvas.getByRole("button", { name: "지금 백업" })).toBeEnabled();
    await expect(
      canvas.getByText(
        "모두 4개, 44.2 GB. 백업 볼륨이 든 디스크에 남은 자리 112 GB. 최근 것부터 보입니다.",
      ),
    ).toBeVisible();
    const table = canvas.getByRole("table", { name: "백업 목록, 최근 것부터" });
    // 좁은 폭에서는 열 머리가 화면에서 숨어(`hidden wide:table-header-group`) 접근성 트리에서 빠지므로 `hidden: true` 로 찾는다.
    await expect(
      within(table)
        .getAllByRole("columnheader", { hidden: true })
        .map((head) => head.textContent),
    ).toEqual(["생성 시각", "생성 방법", "크기", "상태", "파일", "동작"]);
    await expect(
      canvas.getByText("백업 볼륨에 남은 자리가 모자랍니다(필요 2.20 GB, 남은 자리 1.10 GB)."),
    ).toBeVisible();
    await expect(canvas.getByText("복원하는 법 보기")).toBeVisible();
    // 예약 표는 알림과 백업 목록 사이에 선다. 매일(켜짐), 매주(꺼짐), 풀이가 없는 표현식(마지막 백업 실패)이다.
    await expect(canvas.getByRole("heading", { level: 2, name: "백업 예약" })).toBeVisible();
    const schedules = canvas.getByRole("table", { name: "백업 예약 목록" });
    await expect(
      within(schedules)
        .getAllByRole("columnheader", { hidden: true })
        .map((head) => head.textContent),
    ).toEqual(["이름과 켜기", "일정", "보관 개수", "다음 실행", "마지막 백업", "동작"]);
    await expect(within(schedules).getAllByRole("switch")).toHaveLength(3);
    await expect(canvas.getByRole("button", { name: "예약 생성" })).toBeVisible();
  },
};

/** 마지막 예약 백업이 실패했다(보드 bk-failed). 빨간 알림이 서고 까닭과 할 일이 적히며, 예약 표의 마지막 백업 칸에 실패 배지가 선다. */
export const LatestFailed: Story = {
  args: {
    status: aBackupStatus([NO_SPACE]),
    schedules: aBackupScheduleList([
      aBackupSchedule({ last_backup: { started_at: "2026-12-06T17:00:00Z", status: "failed" } }),
      aBackupSchedule({
        name: "weekly",
        schedule: "0 3 * * 0",
        retention: 4,
        enabled: false,
        next_run_at: null,
      }),
    ]),
  },
  play: async ({ canvasElement }) => {
    const alert = within(canvasElement).getByRole("alert");
    await expect(alert).toHaveTextContent("가장 최근 예약 백업이 실패했습니다");
    await expect(alert).toHaveTextContent("(필요 2.20 GB, 남은 자리 1.10 GB)");
  },
};

/** 예약 백업이 제때 시작되지 않았다. 작업자를 확인하라고 알린다. */
export const Missed: Story = {
  args: { status: aBackupStatus([aBackupWarning({ kind: "missed", code: null, more: 1 })]) },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole("alert")).toHaveTextContent(
      "예약 백업이 제때 생성되지 않았습니다",
    );
  },
};

const RUNNING_ROWS = [aRunningBackup(), aManualBackup(), aBackup()];

/** 도는 백업이 있다(보드 bk-running). 지금 백업이 꺼지고 그 아래에 안내가 서며, 만드는 중인 줄에는 동작 메뉴가 없다. */
export const Running: Story = {
  args: { list: aBackupList(RUNNING_ROWS), rows: RUNNING_ROWS },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("button", { name: "지금 백업" })).toBeDisabled();
    await expect(canvas.getByText("백업하는 중입니다. 끝나면 새로 고치세요.")).toBeVisible();
    await expect(canvas.getByText("백업 중")).toBeVisible();
    await expect(canvas.getAllByRole("button", { name: /백업의 동작/ })).toHaveLength(2);
  },
};

/** 첫 설치(보드 bk-empty). 백업이 하나도 없고 켜진 예약도 없다. */
export const FirstTime: Story = {
  args: {
    list: aBackupList([], { total_count: 0, total_bytes: 0 }),
    rows: [],
    status: aBackupStatus([NONE_ENABLED]),
    schedules: aBackupScheduleList([]),
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("아직 백업이 없습니다.")).toBeVisible();
    await expect(canvas.queryByRole("table")).toBeNull();
    await expect(canvas.getByText("백업 예약이 없습니다")).toBeVisible();
    await expect(canvas.getAllByRole("button", { name: "예약 생성" })).toHaveLength(1);
    await expect(canvas.getByText("켜진 백업 예약이 없습니다")).toBeVisible();
    await expect(
      canvas.getByText("예약을 생성하기 전에는 백업이 저절로 생성되지 않습니다.", {
        exact: false,
      }),
    ).toBeVisible();
  },
};

/** 예약은 있지만 모두 꺼져 있다(보드 bk-off). 복원한 직후의 모양이다. */
export const AllOff: Story = {
  args: {
    status: aBackupStatus([NONE_ENABLED]),
    schedules: aBackupScheduleList([
      aBackupSchedule({ enabled: false, next_run_at: null }),
      aBackupSchedule({
        name: "weekly",
        schedule: "0 3 * * 0",
        retention: 4,
        enabled: false,
        next_run_at: null,
      }),
    ]),
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(
      canvas.getByText("꺼 둔 예약은 백업하지 않습니다.", { exact: false }),
    ).toBeVisible();
    // 모든 줄의 스위치가 꺼져 있고 다음 실행 칸은 꺼짐이다.
    for (const toggle of canvas.getAllByRole<HTMLInputElement>("switch")) {
      await expect(toggle).not.toBeChecked();
    }
  },
};

/** 예약 줄 끝 메뉴를 연 모양. 항목은 수정과 삭제이고 그 사이에 구분선이 선다. */
export const ScheduleMenuOpen: Story = {
  args: { preview: { scheduleMenuOf: "daily" } },
  play: async ({ canvasElement }) => {
    const menu = within(canvasElement).getByRole("menu");
    await expect(menu).toBeVisible();
    await expect(
      within(menu)
        .getAllByRole("menuitem")
        .map((item) => item.textContent),
    ).toEqual(["수정", "삭제"]);
  },
};

/** 복원 칸을 편 모양(보드 bk-restore). 차례마다 명령과 "명령 복사"가 있고 파일 이름에는 가장 최근 다 된 백업이 들어간다. */
export const RestoreOpen: Story = {
  args: { preview: { restoreOpen: true } },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getAllByRole("button", { name: "명령 복사" })).toHaveLength(5);
    await expect(
      canvas.getByText(
        "docker compose run --rm --no-deps server rag-engine backup restore rag-engine-20261207T033000Z-now.backup",
      ),
    ).toBeVisible();
    await expect(canvas.getByText("백업 파일은 비밀 파일입니다")).toBeVisible();
  },
};

/** 다 된 백업이 없어 복원 명령의 파일 이름 자리가 그대로 보인다. */
export const RestoreWithoutBackup: Story = {
  args: {
    list: aBackupList([], { total_count: 0, total_bytes: 0 }),
    rows: [],
    preview: { restoreOpen: true },
  },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByText("docker compose cp server:/backups/<파일 이름> ./"),
    ).toBeVisible();
  },
};

/** 줄 끝 메뉴를 연 모양. 항목은 삭제 하나다. */
export const MenuOpen: Story = {
  args: { preview: { openMenuOf: "rag-engine-20261206T170000Z-daily.backup" } },
  play: async ({ canvasElement }) => {
    const menu = within(canvasElement).getByRole("menu");
    await expect(menu).toBeVisible();
    await expect(
      within(menu)
        .getAllByRole("menuitem")
        .map((item) => item.textContent),
    ).toEqual(["삭제"]);
  },
};

/** 예약 표와 백업 표의 줄마다 메뉴를 연다. 어느 줄에서나 항목이 모두 보이고 표는 밀리지 않는다. */
export const EveryRowMenu: Story = {
  tags: ["judgment"],
  play: async ({ canvasElement }) => {
    await expectEveryRowMenuShown(canvasElement, "백업 예약 표", 3);
    await expectEveryRowMenuShown(canvasElement, "백업 표", 4);
  },
};

/** 예약과 백업이 저마다 하나뿐인 표에서 메뉴를 연다. 표가 메뉴보다 낮아도 잘리지 않는다. */
export const SingleRowMenu: Story = {
  tags: ["judgment"],
  args: {
    list: aBackupList([aBackup()]),
    rows: [aBackup()],
    schedules: aBackupScheduleList([aBackupSchedule()]),
  },
  play: async ({ canvasElement }) => {
    await expectEveryRowMenuShown(canvasElement, "백업 예약 표", 1);
    await expectEveryRowMenuShown(canvasElement, "백업 표", 1);
  },
};

/** 아직 읽지 않은 줄이 남았다. 목록 아래에 더 보기가 선다. */
export const MoreAvailable: Story = {
  args: { list: aBackupList(MIXED, { total_count: 14 }), hasMore: true },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("14개")).toBeVisible();
    await expect(canvas.getByRole("button", { name: "더 보기" })).toBeVisible();
  },
};

/** 첫 읽기가 가는 중. 머리와 단추는 이미 있고 목록 자리에 읽는 중 표시만 선다. */
export const Reading: Story = {
  args: { list: null, rows: [], status: null, schedules: null, reading: true },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("progressbar", { name: "백업 목록을 읽는 중" })).toBeVisible();
    await expect(canvas.queryByRole("table")).toBeNull();
  },
};

/** 목록을 읽지 못했다. 읽은 값이 없어 알림만 서고 지금 백업은 남는다. */
export const ReadFailed: Story = {
  args: {
    list: null,
    rows: [],
    status: null,
    schedules: null,
    reading: false,
    notice: (
      <ReadFailureAlert
        since={new Date("2026-12-07T04:00:00Z")}
        readAt={null}
        error={new RequestFailure(null, null)}
      />
    ),
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    // 읽기 실패 알림과 상태 알림(켜진 예약 없음 등)이 함께 서므로 문구로 집는다.
    await expect(canvas.getByText("값을 새로 읽지 못했습니다")).toBeVisible();
    await expect(canvas.queryByRole("table")).toBeNull();
    await expect(canvas.getByRole("button", { name: "지금 백업" })).toBeVisible();
  },
};
