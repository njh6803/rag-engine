// 비밀번호 규칙 목록 견본(보드 cmp-pw-rules). 처음부터 보이고 규칙마다 맞음과 못 맞춤을 글자와 아이콘으로 함께 보인다. 눌러
// 보내기 전에는 맞지 않는 규칙이 흐린 동그라미뿐이고, 눌러 본 뒤에 위험 색의 "못 맞춤"이 된다. 칸에 적는 대로 셈이 바뀌는 일은
// 화면 시험(`pages/PasswordPage.test`, `pages/SetPasswordPage.test`)이 본다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, within } from "storybook/test";
import { PasswordRuleList } from "./PasswordRuleList";
import { checkPassword } from "./passwordRules";

const meta = {
  title: "molecules/PasswordRuleList",
  component: PasswordRuleList,
  args: { check: checkPassword(""), submitted: false },
} satisfies Meta<typeof PasswordRuleList>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 비어 있을 때. 규칙 넷이 모두 흐린 동그라미이고 아직 틀린 것이 아니라 글자를 달지 않는다. */
export const Untouched: Story = {
  play: async ({ canvasElement }) => {
    const list = within(canvasElement).getByRole("list", { name: "비밀번호 규칙" });
    const items = within(list).getAllByRole("listitem");
    await expect(items.map((item) => item.textContent)).toEqual([
      "8자 이상",
      "영문 대문자 1자 이상",
      "숫자 1자 이상",
      "특수문자 1자 이상",
    ]);
    await expect(within(list).queryByText("맞음")).toBeNull();
    await expect(within(list).queryByText("못 맞춤")).toBeNull();
  },
};

/** 일부만 맞는다. 맞는 규칙은 성공 색의 아이콘과 "맞음"이다. */
export const Partly: Story = {
  args: { check: checkPassword("abcdefgh1") },
  play: async ({ canvasElement }) => {
    const list = within(canvasElement).getByRole("list", { name: "비밀번호 규칙" });
    const items = within(list).getAllByRole("listitem");
    await expect(items.map((item) => item.textContent)).toEqual([
      "8자 이상맞음",
      "영문 대문자 1자 이상",
      "숫자 1자 이상맞음",
      "특수문자 1자 이상",
    ]);
  },
};

/** 모두 맞는다. */
export const AllMet: Story = {
  args: { check: checkPassword("Abcdefg1!") },
  play: async ({ canvasElement }) => {
    const list = within(canvasElement).getByRole("list", { name: "비밀번호 규칙" });
    await expect(within(list).getAllByText("맞음")).toHaveLength(4);
    await expect(within(list).queryByText("못 맞춤")).toBeNull();
  },
};

/** 한글은 특수문자로 센다. "Abc1234한"은 대문자, 숫자, 특수문자(한글)를 모두 채운다. */
export const KoreanCountsAsSpecial: Story = {
  args: { check: checkPassword("Abc1234한") },
  play: async ({ canvasElement }) => {
    const list = within(canvasElement).getByRole("list", { name: "비밀번호 규칙" });
    await expect(within(list).getAllByText("맞음")).toHaveLength(4);
  },
};

/** 규칙을 다 맞추지 않고 눌러 본 뒤. 맞지 않는 규칙이 위험 색의 아이콘(`circle-x`)과 "못 맞춤"이다. */
export const Submitted: Story = {
  args: { check: checkPassword("abc"), submitted: true },
  play: async ({ canvasElement }) => {
    const list = within(canvasElement).getByRole("list", { name: "비밀번호 규칙" });
    await expect(within(list).getAllByText("못 맞춤")).toHaveLength(4);
    const first = within(list).getByText("8자 이상").closest("li");
    await expect(first?.querySelector("svg")).not.toBeNull();
  },
};
