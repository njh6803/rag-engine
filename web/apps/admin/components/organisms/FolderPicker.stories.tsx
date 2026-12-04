// 폴더 고르기 견본(보드 src-create의 폴더 칸). 폴더 한 줄의 세 갈래(고를 수 있음, 다른 원천이 씀, 아래를 다른 원천이 씀), 고른
// 모양, 안쪽 폴더, 폴더가 1000개를 넘을 때, 비었을 때, 읽는 중, 읽지 못함이다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, within } from "storybook/test";
import { failureOf } from "../../api/failure";
import { aFolder, aFolderList } from "../../testing/folders";
import { FolderPicker } from "./FolderPicker";

const FOLDERS = [
  aFolder("manuals"),
  aFolder("contracts", { selectable: false, contains_used: true }),
  aFolder("handbook", { selectable: false, used_by: "nas-handbook" }),
  aFolder("faq"),
];

const meta = {
  title: "organisms/FolderPicker",
  component: FolderPicker,
  parameters: { layout: "padded" },
  decorators: [
    (Story) => (
      <div className="max-w-form-max">
        <Story />
      </div>
    ),
  ],
  args: {
    path: "",
    state: { status: "ready", list: aFolderList("", FOLDERS) },
    selected: "",
    disabled: false,
    onOpen: fn(),
    onSelect: fn(),
    onReload: fn(),
  },
} satisfies Meta<typeof FolderPicker>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 원천 폴더 아래. 고를 수 있는 폴더, 아래를 다른 원천이 쓰는 폴더, 다른 원천이 쓰는 폴더가 한 목록에 있다. */
export const Default: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("button", { name: "manuals" })).toBeTruthy();
    await expect(
      canvas.getByRole("button", { name: /handbook.*nas-handbook이 씁니다/ }),
    ).toHaveProperty("disabled", true);
    await expect(canvas.getByRole("button", { name: "contracts 안으로 들어가기" })).toHaveProperty(
      "disabled",
      false,
    );
    await expect(canvas.getByText("고른 폴더가 없습니다.")).toBeTruthy();
  },
};

/** 폴더 하나를 골랐다. */
export const Chosen: Story = {
  args: { selected: "manuals" },
  play: async ({ canvasElement }) => {
    const chosen = within(canvasElement).getByRole("button", { name: /^manuals\s*골랐음$/ });
    await expect(chosen.getAttribute("aria-pressed")).toBe("true");
  },
};

/** 폴더 안으로 들어갔다. 위의 길에서 올라갈 수 있다. */
export const Nested: Story = {
  args: {
    path: "contracts/2026",
    state: {
      status: "ready",
      list: aFolderList("contracts/2026", [
        aFolder("kr", { path: "contracts/2026/kr" }),
        aFolder("us", { path: "contracts/2026/us" }),
      ]),
    },
    selected: "contracts/2026/kr",
  },
  play: async ({ canvasElement }) => {
    await expect(
      within(within(canvasElement).getByRole("navigation", { name: "폴더 위치" })).getByRole(
        "button",
        { name: "contracts" },
      ),
    ).toBeTruthy();
  },
};

/** 폴더가 1000개를 넘어 앞의 1000개만 보인다. 이름을 직접 적는다. */
export const Truncated: Story = {
  args: {
    state: { status: "ready", list: aFolderList("", FOLDERS, true) },
    selected: "projects/alpha",
  },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole("textbox", { name: "폴더 이름" })).toHaveProperty(
      "value",
      "projects/alpha",
    );
  },
};

/** 이 폴더 아래에 폴더가 없다. */
export const Empty: Story = {
  args: { state: { status: "ready", list: aFolderList("", []) } },
};

/** 목록을 읽는 중이다. */
export const Loading: Story = {
  args: { state: { status: "loading" } },
};

/** 서버가 그 폴더를 읽지 못했다. 다시 읽을 수 있다. */
export const Failed: Story = {
  args: {
    state: {
      status: "failed",
      failure: failureOf(503, {
        type: "about:blank",
        title: "읽을 수 없습니다",
        status: 503,
        code: "source_unreadable",
        request_id: "0190f2c1-aaaa-7000-8000-00000000007a",
      }),
    },
  },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole("button", { name: "다시 읽기" })).toBeTruthy();
  },
};

/** 요청이 가는 동안 모든 단추가 막힌다. */
export const Disabled: Story = {
  args: { disabled: true, selected: "manuals" },
};
