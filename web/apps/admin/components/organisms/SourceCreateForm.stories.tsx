// 원천 만들기 양식 견본(보드 src-create). 처음 모양, 채운 모양, 서버가 거절한 모양(폴더 겹침과 이름 중복), 연결 확인의 두 결과, 요청이
// 가는 동안, 그룹 목록을 읽지 못한 모양이다. 폴더 고르기는 요청을 아는 쪽이 만들어 넘기므로 여기서는 견본 목록을 그대로 넘긴다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, within } from "storybook/test";
import { draftOf } from "../../format/schedule";
import { aFolder, aFolderList } from "../../testing/folders";
import { aGroup } from "../../testing/groups";
import { aGroupId } from "../../testing/ids";
import { FolderPicker } from "./FolderPicker";
import { SourceCreateForm, type SourceCreateValue } from "./SourceCreateForm";

const EMPTY: SourceCreateValue = {
  name: "",
  folder: "",
  group: "",
  excludeText: "",
  schedule: { ...draftOf(null), kind: "daily" },
};

const FILLED: SourceCreateValue = {
  name: "nas-contracts",
  folder: "contracts/2026",
  // 고른 그룹은 이름이 아니라 UUID 다. 칸에는 이름이 보인다.
  group: aGroupId("legal"),
  excludeText: "**/~$*\n*.tmp",
  schedule: { ...draftOf(null), kind: "weekly" },
};

const GROUPS = ["engineering", "legal", "sales"].map((name) =>
  aGroup(name, { is_default: name === "engineering" }),
);

function picker(selected: string) {
  return (
    <FolderPicker
      path={selected === "" ? "" : "contracts"}
      state={{
        status: "ready",
        list:
          selected === ""
            ? aFolderList("", [
                aFolder("manuals"),
                aFolder("handbook", { selectable: false, used_by: "nas-handbook" }),
                aFolder("contracts"),
              ])
            : aFolderList("contracts", [aFolder("2026", { path: "contracts/2026" })]),
      }}
      selected={selected}
      disabled={false}
      onOpen={fn()}
      onSelect={fn()}
      onReload={fn()}
    />
  );
}

const meta = {
  title: "organisms/SourceCreateForm",
  component: SourceCreateForm,
  parameters: { layout: "padded" },
  args: {
    value: EMPTY,
    onChange: fn(),
    groups: GROUPS,
    issues: {},
    pending: false,
    picker: picker(""),
    check: { pending: false, outcome: null },
    onCheck: fn(),
    onSubmit: fn(),
  },
} satisfies Meta<typeof SourceCreateForm>;

export default meta;
type Story = StoryObj<typeof meta>;

const CHECKED_AT = new Date(2026, 10, 26, 19, 38, 30);

/** 처음 모양. 이름과 폴더를 비워 두고 일정은 매일이다. */
export const Default: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("textbox", { name: "이름" })).toHaveProperty("value", "");
    await expect(canvas.getByRole("button", { name: "만들기" })).toBeTruthy();
    await expect(canvas.getByRole("link", { name: "취소" }).getAttribute("href")).toBe("/sources");
  },
};

/** 폴더와 그룹, 일정, 제외 패턴까지 채웠다. */
export const Filled: Story = {
  args: { value: FILLED, picker: picker("contracts/2026") },
  play: async ({ canvasElement }) => {
    // 칸의 값은 UUID 이고 사람에게는 이름이 보인다.
    const select = within(canvasElement).getByRole("combobox", { name: "그룹" });
    await expect(select).toHaveProperty("value", aGroupId("legal"));
    await expect(within(select).getByRole("option", { name: "legal" })).toHaveProperty(
      "selected",
      true,
    );
  },
};

/** 비운 칸은 요청 없이 그 칸에 알린다. */
export const MissingFields: Story = {
  args: { issues: { name: "이름을 적으세요.", folder: "폴더를 고르세요." } },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("이름을 적으세요.")).toBeTruthy();
    await expect(within(canvasElement).getByRole("alert").textContent).toBe("폴더를 고르세요.");
  },
};

/** 서버가 폴더를 거절했다(다른 원천이 쓰는 폴더와 겹친다). */
export const FolderOverlap: Story = {
  args: {
    value: FILLED,
    picker: picker("contracts/2026"),
    issues: { folder: "다른 원천이 쓰는 폴더와 겹칩니다. 다른 폴더를 고르세요." },
  },
};

/** 같은 이름의 원천이 이미 있다. */
export const NameTaken: Story = {
  args: {
    value: FILLED,
    picker: picker("contracts/2026"),
    issues: { name: "같은 이름의 원천이 이미 있습니다. 다른 이름을 적으세요." },
  },
};

/** 연결 확인: 서버가 그 폴더를 읽었다. */
export const CheckPassed: Story = {
  args: {
    value: FILLED,
    picker: picker("contracts/2026"),
    check: { pending: false, outcome: { ok: true, at: CHECKED_AT } },
  },
};

/** 연결 확인: 서버가 그 폴더를 읽지 못했다. */
export const CheckFailed: Story = {
  args: {
    value: FILLED,
    picker: picker("contracts/2026"),
    check: {
      pending: false,
      outcome: { ok: false, at: CHECKED_AT, message: "서버에 그 폴더가 없습니다." },
    },
  },
};

/** 만드는 요청이 가는 동안 모든 칸이 막힌다. */
export const Pending: Story = {
  args: { value: FILLED, picker: picker("contracts/2026"), pending: true },
};

/** 그룹 목록을 아직 읽지 못했다. 그룹 칸은 기본 그룹 하나로 막혀 있다. */
export const GroupsUnavailable: Story = {
  args: { groups: null },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole("combobox", { name: "그룹" })).toHaveProperty(
      "disabled",
      true,
    );
  },
};
