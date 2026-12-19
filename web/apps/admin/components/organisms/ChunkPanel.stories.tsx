// 조각 목록 견본(보드 doc-view). 머리에 "조각 86", 조각마다 번호와 근거 위치 한 줄과 두 줄로 줄인 글, 맨 아래에 범위 넘기기다. 고른
// 조각은 왼쪽에 강조색 줄과 고른 바탕과 확인 표시가 붙는다. 읽는 중, 조각 없음, 읽지 못함은 목록 대신 한 줄로 알린다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, userEvent, within } from "storybook/test";
import { BOARD_CHUNKS } from "../../testing/documentView";
import { FailureAlert } from "../molecules/FailureAlert";
import { ChunkPanel } from "./ChunkPanel";
import { ChunkKnowledgeBasePicker } from "./DocumentIndexes";

const SELECTED = BOARD_CHUNKS[2];

const meta = {
  title: "organisms/ChunkPanel",
  component: ChunkPanel,
  parameters: { layout: "fullscreen" },
  decorators: [
    (Story) => (
      <div className="p-4">
        <Story />
      </div>
    ),
  ],
  args: {
    chunks: BOARD_CHUNKS,
    total: 86,
    selectedId: null,
    reading: false,
    emptyMessage: "수집하지 못해 조각이 없습니다.",
    notice: null,
    canPrevious: true,
    canNext: true,
    busy: false,
    onSelect: fn(),
    onPrevious: fn(),
    onNext: fn(),
  },
} satisfies Meta<typeof ChunkPanel>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 아무 조각도 고르지 않았다. 조각을 누르면 그 조각을 알리고, 키보드(Enter)로도 고른다. */
export const Default: Story = {
  play: async ({ canvasElement, args }) => {
    const screen = within(canvasElement);
    await expect(screen.getByRole("heading", { level: 2, name: "조각 86" })).toBeTruthy();
    const options = screen.getAllByRole("option");
    await expect(options).toHaveLength(5);
    await expect(screen.getByText("12쪽, 3. 점검 주기 > 3.2 월간 점검")).toBeTruthy();
    await userEvent.click(options[1] ?? canvasElement);
    await expect(args.onSelect).toHaveBeenCalledTimes(1);
    options[0]?.focus();
    await userEvent.keyboard("{Enter}");
    await expect(args.onSelect).toHaveBeenCalledTimes(2);
    await userEvent.keyboard("{ArrowDown}");
    await expect(document.activeElement).toBe(options[1]);
  },
};

/** 조각 41을 골랐다. */
export const Selected: Story = {
  args: { selectedId: SELECTED?.id ?? null },
  play: async ({ canvasElement }) => {
    const screen = within(canvasElement);
    const options = screen.getAllByRole("option");
    await expect(options[2]?.getAttribute("aria-selected")).toBe("true");
    await expect(options[1]?.getAttribute("aria-selected")).toBe("false");
  },
};

export const FirstPage: Story = {
  args: { canPrevious: false },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("button", { name: "이전" }).hasAttribute("disabled"),
    ).toBe(true);
  },
};

export const Reading: Story = {
  args: { chunks: null, total: 0, reading: true },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("조각을 읽는 중입니다.")).toBeTruthy();
  },
};

export const Empty: Story = {
  args: { chunks: [], total: 0 },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("수집하지 못해 조각이 없습니다.")).toBeTruthy();
    await expect(within(canvasElement).queryByRole("listbox")).toBeNull();
  },
};

export const ReadFailed: Story = {
  args: {
    chunks: null,
    total: 0,
    notice: (
      <FailureAlert
        title="조각을 읽지 못했습니다"
        message="서버에 문제가 생겼습니다. 잠시 뒤에 다시 하세요."
        requestId="0190f2c1-0000-7000-8000-000000000001"
      />
    ),
  },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("조각을 읽지 못했습니다")).toBeTruthy();
  },
};

/** 문서가 지식베이스 둘에 든다. 머리 아래에 조각을 읽을 지식베이스를 고르는 칸이 서고, 지식베이스마다 청킹이 달라 조각이 다르다고 알린다. */
export const WithKnowledgeBasePicker: Story = {
  args: {
    picker: (
      <ChunkKnowledgeBasePicker
        knowledgeBases={[
          { id: "0190f2c1-0000-7000-8000-0000000000a1", name: "설비 지식베이스", chunkCount: 86 },
          { id: "0190f2c1-0000-7000-8000-0000000000a2", name: "전사 지식베이스", chunkCount: 41 },
        ]}
        value="0190f2c1-0000-7000-8000-0000000000a1"
        onChange={fn()}
      />
    ),
  },
  play: async ({ canvasElement }) => {
    const screen = within(canvasElement);
    await expect(screen.getByRole("combobox", { name: "지식베이스" })).toBeTruthy();
    await expect(screen.getByText("지식베이스마다 청킹이 달라 조각이 다릅니다.")).toBeTruthy();
    await expect(screen.getByRole("option", { name: "전사 지식베이스 (조각 41)" })).toBeTruthy();
  },
};
