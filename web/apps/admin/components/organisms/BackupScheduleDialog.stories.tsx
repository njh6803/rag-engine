// 백업 예약 생성·수정 창 견본(보드 bk-create, bk-edit, bk-create-m). 생성 창은 이름, 일정 고르기(일정 없음 없이), 풀이 한 줄과
// 다음 실행 세 번, 보관 개수, 생성한 뒤 바로 켜기, 취소와 생성이다. 수정 창은 이름을 글자로만 보이고 저장한다. 창은 화면 위에
// 뜨므로 데코레이터가 이름만 든 본문을 뒤에 둔다. 요청이 가는 일과 응답 뒤 다시 읽기, 칸마다 서버가 거절한 값이 보이는 일은 화면
// 시험(`pages/BackupSchedules.test`)이 서버 응답으로 본다. 여기서는 모양과, 입력이 멈춘 뒤 풀이와 다음 실행이 서는 것을 본다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, screen, userEvent, within } from "storybook/test";
import { RequestFailure } from "../../api/failure";
import { NAME_INVALID } from "../../format/backupSchedule";
import { aBackupSchedule } from "../../testing/backups";
import { BackupScheduleDialog } from "./BackupScheduleDialog";

const meta = {
  title: "organisms/BackupScheduleDialog",
  component: BackupScheduleDialog,
  parameters: { layout: "fullscreen" },
  decorators: [
    (Story) => (
      <>
        <main className="p-4">
          <h1 className="text-title">백업</h1>
        </main>
        <Story />
      </>
    ),
  ],
  args: {
    schedule: null,
    actions: {
      createSchedule: fn(async () => {}),
      updateSchedule: fn(async () => {}),
      previewSchedule: fn(() =>
        Promise.resolve({
          next_runs: ["2026-12-07T17:00:00Z", "2026-12-08T17:00:00Z", "2026-12-09T17:00:00Z"],
          timezone: "Asia/Seoul",
        }),
      ),
    },
    onClose: fn(),
  },
} satisfies Meta<typeof BackupScheduleDialog>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 예약을 생성하는 창. 일정은 매일 02:00으로 시작하고 일정 없음은 없다. 풀이 한 줄과 다음 실행 세 번이 일정 아래에 선다. */
export const Create: Story = {
  play: async () => {
    const dialog = within(screen.getByRole("dialog", { name: "백업 예약 생성" }));
    await expect(dialog.getByRole("textbox", { name: "이름" })).toBeVisible();
    await expect(dialog.getByRole("textbox", { name: "보관 개수" })).toHaveValue("7");
    await expect(dialog.getByRole("switch", { name: "생성한 뒤 바로 켜기" })).toBeChecked();
    await expect(dialog.queryByRole("radio", { name: "일정 없음" })).toBeNull();
    await expect(dialog.getByText("매일 02:00에 백업합니다.")).toBeVisible();
    const next = await dialog.findByRole("list", { name: "다음 실행" });
    await expect(
      within(next)
        .getAllByRole("listitem")
        .map((item) => item.textContent),
    ).toEqual(["12-08 02:00", "12-09 02:00", "12-10 02:00"]);
    await expect(dialog.getByRole("button", { name: "생성" })).toBeVisible();
    await expect(dialog.getByRole("button", { name: "취소" })).toBeVisible();
  },
};

/** 예약의 일정과 보관 개수를 고치는 창. 이름은 글자로만 보이고 고칠 수 없다고 적혀 있다. */
export const Edit: Story = {
  args: {
    schedule: aBackupSchedule({
      name: "weekly",
      schedule: "0 3 * * 0",
      retention: 4,
      enabled: false,
      next_run_at: null,
    }),
  },
  play: async () => {
    const dialog = within(screen.getByRole("dialog", { name: "weekly 예약 수정" }));
    await expect(dialog.queryByRole("textbox", { name: "이름" })).toBeNull();
    await expect(dialog.getByText("이름은 수정할 수 없습니다.")).toBeVisible();
    await expect(dialog.getByRole("radio", { name: "매주" })).toBeChecked();
    await expect(dialog.getByRole("textbox", { name: "보관 개수" })).toHaveValue("4");
    await expect(dialog.getByText("매주 일요일 03:00에 백업합니다.")).toBeVisible();
    await expect(dialog.getByRole("button", { name: "저장" })).toBeVisible();
  },
};

/** 풀이가 없는 표현식을 고치는 창. 직접 쓰기가 골라져 있고 풀이 줄은 비며 다음 실행만 보인다. */
export const EditRaw: Story = {
  args: {
    schedule: aBackupSchedule({ name: "hourly-check", schedule: "15 */6 * * 1-5", retention: 12 }),
  },
  play: async () => {
    const dialog = within(screen.getByRole("dialog", { name: "hourly-check 예약 수정" }));
    await expect(dialog.getByRole("radio", { name: "직접 쓰기(cron 표현식)" })).toBeChecked();
    await expect(dialog.getByRole("textbox", { name: "cron 표현식" })).toHaveValue(
      "15 */6 * * 1-5",
    );
    await dialog.findByRole("list", { name: "다음 실행" });
    await expect(dialog.queryByText(/에 백업합니다\./)).toBeNull();
  },
};

/** 다섯 칸이 아닌 표현식은 서버에 묻기 전에 칸 수를 알린다. */
export const FieldCount: Story = {
  play: async () => {
    const dialog = within(screen.getByRole("dialog", { name: "백업 예약 생성" }));
    await userEvent.click(dialog.getByRole("radio", { name: "직접 쓰기(cron 표현식)" }));
    await userEvent.type(dialog.getByRole("textbox", { name: "cron 표현식" }), "0 4 1 *");
    await expect(
      await dialog.findByText("다섯 칸이어야 합니다. 지금은 네 칸입니다."),
    ).toBeVisible();
  },
};

/** 이름 꼴이 맞지 않으면 서버에 보내지 않고 이름 칸에 규칙을 알린다. */
export const NameInvalid: Story = {
  play: async ({ args }) => {
    const dialog = within(screen.getByRole("dialog", { name: "백업 예약 생성" }));
    await userEvent.type(dialog.getByRole("textbox", { name: "이름" }), "Bad Name");
    await userEvent.click(dialog.getByRole("button", { name: "생성" }));
    await expect(await dialog.findByText(NAME_INVALID)).toBeVisible();
    await expect(args.actions.createSchedule).not.toHaveBeenCalled();
  },
};

/** 서버가 이름이 겹친다고 거절했다. 그 칸 아래에 알리고 창은 그대로다. */
export const NameTaken: Story = {
  args: {
    actions: {
      // 실제 서버처럼 잠깐 걸린 뒤 거절해, 요청 중 모습이 한 번 그려진 다음에 거절 문구가 선다.
      createSchedule: fn(
        () =>
          new Promise<void>((_resolve, reject) => {
            setTimeout(() => {
              reject(
                new RequestFailure(409, {
                  type: "about:blank",
                  title: "이미 있는 이름입니다",
                  status: 409,
                  code: "backup_schedule_name_taken",
                  request_id: "0190f2c1-0000-7000-8000-000000000001",
                }),
              );
            }, 200);
          }),
      ),
      updateSchedule: fn(async () => {}),
      previewSchedule: fn(() =>
        Promise.resolve({ next_runs: ["2026-12-07T17:00:00Z"], timezone: "Asia/Seoul" }),
      ),
    },
  },
  play: async () => {
    const panel = screen.getByRole("dialog", { name: "백업 예약 생성" });
    const dialog = within(panel);
    await userEvent.type(dialog.getByRole("textbox", { name: "이름" }), "daily");
    await userEvent.click(dialog.getByRole("button", { name: "생성" }));
    await expect(
      await dialog.findByText("같은 이름의 예약이 이미 있습니다. 다른 이름으로 생성하세요."),
    ).toBeVisible();
    // 좁은 폭에서는 창이 스크롤된다. "생성"을 누르면 아래로 스크롤되고 거절 문구가 늘리는 높이에 따라 위치가 실행마다 달라져
    // 사진이 한 줄씩 밀렸고, 정작 보여야 할 거절 문구는 화면 위로 가려졌다. 맨 위로 고정해 문구가 보이는 한 모습만 찍는다.
    panel.scrollTop = 0;
  },
};

/** Esc 는 창을 닫는다. */
export const CloseWithEscape: Story = {
  play: async ({ args }) => {
    await userEvent.keyboard("{Escape}");
    await expect(args.onClose).toHaveBeenCalledTimes(1);
  },
};
