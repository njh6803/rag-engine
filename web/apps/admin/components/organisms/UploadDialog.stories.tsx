// 파일 올리기 창 견본(보드 doc-upload). 처음 열었을 때, 올리는 중, 받음, 보내기 전에 거절한 파일, 서버가 거절한 파일(413, 415), 창을 닫아
// 끊은 파일이다. 창은 화면 위에 뜨는 모달이라 사진은 어두운 막 위의 창이다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, userEvent, within } from "storybook/test";
import type { UploadItem } from "../../hooks/queries/documents";
import { aGroup, inKnowledgeBases } from "../../testing/groups";
import { UploadDialog } from "./UploadDialog";

const DEFAULT_GROUP = aGroup("기본", {
  is_default: true,
  knowledge_bases: inKnowledgeBases("전사 지식베이스"),
});
const UNUSED_GROUP = aGroup("보관 문서");
const GROUPS = [
  DEFAULT_GROUP,
  aGroup("설비 매뉴얼", { knowledge_bases: inKnowledgeBases("설비") }),
  UNUSED_GROUP,
];

const meta = {
  title: "organisms/UploadDialog",
  component: UploadDialog,
  parameters: { layout: "fullscreen" },
  args: {
    items: [],
    active: false,
    maxUploadMb: 100,
    groups: GROUPS,
    group: DEFAULT_GROUP.id,
    onGroup: fn(),
    onPick: fn(),
    onClose: fn(),
  },
} satisfies Meta<typeof UploadDialog>;

export default meta;
type Story = StoryObj<typeof meta>;

const MIB = 1024 * 1024;

const TYPE_REASON = "이 형식은 받지 않습니다. PDF, DOCX, HWPX만 받습니다.";
const SIZE_REASON = "100MB를 넘어 올릴 수 없습니다. 파일을 나눠 올리세요.";

/** 처음 열었을 때. 끌어 놓는 자리와 파일 고르기, 상한과 원천 안내다. */
export const Empty: Story = {
  play: async ({ canvasElement }) => {
    const dialog = within(canvasElement).getByRole("dialog", { name: "파일 올리기" });
    await expect(within(dialog).getByText("파일을 여기에 끌어 놓으세요")).toBeTruthy();
    await expect(within(dialog).getByText(/하나에 100MB까지 받습니다/u)).toBeTruthy();
    // 첫 선택은 기본 그룹이고, 지식베이스에 든 그룹이라 경고는 없다.
    const field = within(dialog).getByLabelText<HTMLSelectElement>("그룹");
    await expect(field.value).toBe(DEFAULT_GROUP.id);
    await expect(within(dialog).queryByText(/검색되지 않습니다/u)).toBeNull();
  },
};

/** 어느 지식베이스에도 들지 않은 그룹을 고르면 칸 아래에 검색되지 않는다는 경고가 뜬다(보드 doc-upload). */
export const UnusedGroup: Story = {
  args: { group: UNUSED_GROUP.id },
  play: async ({ canvasElement }) => {
    const dialog = within(canvasElement).getByRole("dialog", { name: "파일 올리기" });
    await expect(
      within(dialog).getByText(
        "보관 문서 그룹은 어느 지식베이스에도 들어 있지 않아 올린 문서가 검색되지 않습니다.",
      ),
    ).toBeTruthy();
  },
};

/** 그룹을 바꾸면 고른 그룹의 UUID 를 알린다. */
export const ChooseGroup: Story = {
  play: async ({ canvasElement, args }) => {
    const dialog = within(canvasElement).getByRole("dialog", { name: "파일 올리기" });
    await userEvent.selectOptions(within(dialog).getByLabelText("그룹"), "설비 매뉴얼");
    await expect(args.onGroup).toHaveBeenCalledWith(GROUPS[1]?.id);
  },
};

/** 앞 파일을 올리는 중이고 뒤 파일은 차례를 기다린다. 올리는 동안은 파일을 더 고르지 못한다. */
export const Uploading: Story = {
  args: {
    active: true,
    items: [
      { id: 1, name: "점검 일지 2026-11.pdf", size: 3.1 * MIB, state: { kind: "uploading" } },
      { id: 2, name: "설비 교체 계획.docx", size: 1.4 * MIB, state: { kind: "waiting" } },
    ] satisfies readonly UploadItem[],
  },
  play: async ({ canvasElement }) => {
    const dialog = within(canvasElement).getByRole("dialog", { name: "파일 올리기" });
    await expect(
      within(dialog).getByRole("progressbar", { name: "점검 일지 2026-11.pdf 올리는 중" }),
    ).toBeTruthy();
    await expect(
      within(dialog).getByRole("button", { name: "다른 파일 고르기" }).hasAttribute("disabled"),
    ).toBe(true);
  },
};

/** 서버가 받은 파일. 차례가 오면 수집한다. */
export const Received: Story = {
  args: {
    items: [
      { id: 1, name: "점검 일지 2026-11.pdf", size: 3.1 * MIB, state: { kind: "received" } },
    ] satisfies readonly UploadItem[],
  },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByText("올렸습니다. 차례가 오면 수집합니다."),
    ).toBeTruthy();
  },
};

/** 보내기 전에 거절한 파일(형식, 크기)과 서버가 거절한 파일(413, 415)이 한 묶음에 섞였다. 받은 파일은 그대로 올라간다. */
export const Rejected: Story = {
  args: {
    items: [
      {
        id: 1,
        name: "회의록.pptx",
        size: 0.8 * MIB,
        state: { kind: "rejected", reason: TYPE_REASON },
      },
      {
        id: 2,
        name: "도면 묶음.pdf",
        size: 142 * MIB,
        state: { kind: "rejected", reason: SIZE_REASON },
      },
      {
        id: 3,
        name: "큰 보고서.pdf",
        size: 100.5 * MIB,
        state: { kind: "rejected", reason: SIZE_REASON },
      },
      {
        id: 4,
        name: "깨진 파일.pdf",
        size: 12 * 1024,
        state: { kind: "rejected", reason: TYPE_REASON },
      },
      { id: 5, name: "점검 일지 2026-11.pdf", size: 3.1 * MIB, state: { kind: "received" } },
    ] satisfies readonly UploadItem[],
  },
  play: async ({ canvasElement }) => {
    const dialog = within(canvasElement).getByRole("dialog", { name: "파일 올리기" });
    await expect(within(dialog).getAllByText(TYPE_REASON)).toHaveLength(2);
    await expect(within(dialog).getAllByText(SIZE_REASON)).toHaveLength(2);
    await expect(within(dialog).getByText("142.0MB")).toBeTruthy();
    await expect(within(dialog).getByRole("button", { name: "다른 파일 고르기" })).toBeTruthy();
  },
};

/** 창을 닫아 끊은 파일과 올리지 못한 파일. 다시 열면 이대로 보인다. */
export const Interrupted: Story = {
  args: {
    items: [
      { id: 1, name: "점검 일지 2026-11.pdf", size: 3.1 * MIB, state: { kind: "received" } },
      {
        id: 2,
        name: "설비 교체 계획.docx",
        size: 1.4 * MIB,
        state: { kind: "interrupted", mayHaveArrived: true },
      },
      {
        id: 3,
        name: "출장 규정.docx",
        size: 0.4 * MIB,
        state: { kind: "interrupted", mayHaveArrived: false },
      },
    ] satisfies readonly UploadItem[],
  },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getAllByText(/창을 닫아 올리지 못했습니다/u)).toHaveLength(
      1,
    );
    await expect(within(canvasElement).getAllByText(/서버가 이미 받았을 수 있으니/u)).toHaveLength(
      1,
    );
  },
};

/** 닫기와 다른 파일 고르기를 누르면 알린다. */
export const Pressed: Story = {
  args: {
    items: [
      { id: 1, name: "점검 일지 2026-11.pdf", size: 3.1 * MIB, state: { kind: "received" } },
    ] satisfies readonly UploadItem[],
  },
  play: async ({ canvasElement, args }) => {
    const dialog = within(canvasElement).getByRole("dialog", { name: "파일 올리기" });
    await userEvent.click(within(dialog).getByRole("button", { name: "닫기" }));
    await expect(args.onClose).toHaveBeenCalledTimes(1);
  },
};
