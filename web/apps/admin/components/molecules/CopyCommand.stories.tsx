// 복사할 수 있는 명령 견본. 고정폭 글자의 명령과 "명령 복사" 단추다. 긴 명령은 폭에 맞춰 줄이 바뀐다. 복사하면 클립보드에 들어가는
// 일은 화면 시험(`pages/BackupsPage.test`)이 본다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, within } from "storybook/test";
import { CopyCommand } from "./CopyCommand";

const meta = {
  title: "molecules/CopyCommand",
  component: CopyCommand,
  decorators: [
    (Story) => (
      <div className="max-w-form-max p-4">
        <Story />
      </div>
    ),
  ],
} satisfies Meta<typeof CopyCommand>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 한 줄에 들어가는 짧은 명령. */
export const Short: Story = {
  args: { command: "docker compose up -d --wait" },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("docker compose up -d --wait")).toBeVisible();
    await expect(canvas.getByRole("button", { name: "명령 복사" })).toBeVisible();
  },
};

/** 좁은 폭에서 여러 줄로 바뀌는 긴 명령. */
export const Long: Story = {
  args: {
    command:
      "docker compose run --rm --no-deps server rag-engine backup restore rag-engine-20261206T170000Z-daily.backup",
  },
};
