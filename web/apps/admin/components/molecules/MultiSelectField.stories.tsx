// 여러 개 고르기 칸 견본(보드 cmp-multi). 닫힌 칸, 고른 것이 칩으로 선 칸, 목록을 연 칸(고른 것이 위에 서고 기본 표지가 붙는다),
// 오류가 선 칸, 꺼진 칸이다. 사람에게는 이름이 보이고 칸의 값은 UUID 다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, within } from "storybook/test";
import { aKnowledgeBaseId } from "../../testing/ids";
import { MultiSelectField } from "./MultiSelectField";

const OPTIONS = [
  { id: aKnowledgeBaseId("sales"), name: "영업 지원", note: "영업 자료, 법무" },
  { id: aKnowledgeBaseId("dev"), name: "개발 문서", note: "설계 문서" },
  {
    id: aKnowledgeBaseId("default"),
    name: "전사 지식",
    note: "전사 공통, 인사 규정, 법무",
    isDefault: true,
  },
];

const HELP =
  "reader가 검색할 지식베이스입니다. 고르지 않으면 모든 지식베이스를 검색하며, 나중에 생성한 지식베이스도 포함됩니다.";

const meta = {
  title: "molecules/MultiSelectField",
  component: MultiSelectField,
  decorators: [
    (Story) => (
      <div className="max-w-panel p-4">
        <Story />
      </div>
    ),
  ],
  args: {
    label: "지식베이스",
    noun: "지식베이스",
    options: OPTIONS,
    value: [],
    help: HELP,
    onChange: fn(),
  },
} satisfies Meta<typeof MultiSelectField>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 아무것도 고르지 않았다. 고르지 않으면 전부라는 도움말이 선다. */
export const Empty: Story = {
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("button", { name: /지식베이스 고르기/ }),
    ).toBeTruthy();
  },
};

/** 둘을 골랐다. 고른 것이 칩으로 서고 칩마다 빼기 단추가 있다. */
export const Chosen: Story = {
  args: { value: [aKnowledgeBaseId("sales"), aKnowledgeBaseId("dev")] },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("button", { name: "영업 지원 빼기" })).toBeTruthy();
    await expect(canvas.getByRole("button", { name: "개발 문서 빼기" })).toBeTruthy();
  },
};

/** 목록을 열었다. 고른 것이 위에 서고 기본 지식베이스에 "기본" 표지가 붙으며 맨 아래에 고른 개수와 "모두 빼기" 가 선다. */
export const Open: Story = {
  args: { value: [aKnowledgeBaseId("sales"), aKnowledgeBaseId("dev")], initiallyOpen: true },
  decorators: [
    (Story) => (
      <div className="min-h-panel">
        <Story />
      </div>
    ),
  ],
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("checkbox", { name: "전사 지식" })).toHaveProperty(
      "checked",
      false,
    );
    await expect(canvas.getByText("기본")).toBeTruthy();
    await expect(canvas.getByText("2개 고름")).toBeTruthy();
  },
};

/** 서버가 그 지식베이스가 없다고 거절했다. 상자 테두리와 도움말 자리의 글이 오류로 바뀐다. */
export const Rejected: Story = {
  args: {
    value: [aKnowledgeBaseId("sales")],
    error: "그 지식베이스가 없습니다. 목록에서 다시 고르세요.",
  },
};

/** admin 토큰이라 칸이 꺼졌다. */
export const Disabled: Story = {
  args: { disabled: true, help: "admin 토큰은 지식베이스를 가리지 않습니다." },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("button", { name: /지식베이스 고르기/ }),
    ).toHaveProperty("disabled", true);
  },
};
