// 파싱 결과 견본(보드 doc-view). 탭 줄 아래에 파서가 낸 블록을 종류대로 그린다. 제목은 수준대로, 문단과 목록, 첫 행이 머리인 표이고
// 쪽이 바뀌는 곳에 흐린 "12쪽"이 붙는다. 고른 조각이 덮는 블록은 강조색 줄과 고른 바탕으로 칠하고 "조각 41" 표지를 붙인다. 마지막
// 견본은 보드의 전체 모양(머리, 파싱 결과, 조각 목록)을 틀에 넣어 그린다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, userEvent, within } from "storybook/test";
import { blockRow, documentRow } from "../../testing/documents";
import { BOARD_BLOCKS, BOARD_CHUNKS } from "../../testing/documentView";
import { FailureAlert } from "../molecules/FailureAlert";
import { AdminFrame } from "../templates/AdminFrame";
import { AccountMenu } from "./AccountMenu";
import { AdminNav } from "./AdminNav";
import { ChunkPanel } from "./ChunkPanel";
import { DocumentHeader } from "./DocumentHeader";
import { OriginalPanel } from "./OriginalPanel";
import { ParsedContentPanel } from "./ParsedContentPanel";

const meta = {
  title: "organisms/ParsedContentPanel",
  component: ParsedContentPanel,
  parameters: { layout: "fullscreen" },
  decorators: [
    (Story) => (
      <div className="flex flex-col p-4">
        <Story />
      </div>
    ),
  ],
  args: {
    blocks: BOARD_BLOCKS,
    total: BOARD_BLOCKS.length,
    start: 0,
    size: 100,
    selection: null,
    reading: false,
    emptyMessage: "수집하지 못해 파싱 결과가 없습니다.",
    notice: null,
    busy: false,
    onWindowChange: fn(),
    tab: "parsed",
    onTabChange: fn(),
    original: (
      <OriginalPanel
        probe={{ state: "ready" }}
        pdf
        viewerSrc="about:blank"
        downloadHref="/api/v1/admin/documents/0190f2c1-0000-7000-8000-000000000101/original"
        fileName="장비 점검 매뉴얼 v4.pdf"
        folder="manuals"
      />
    ),
  },
} satisfies Meta<typeof ParsedContentPanel>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 칠한 자리가 없다. 제목, 문단, 표가 종류대로 그려지고 쪽이 바뀌는 곳에 쪽 표지가 붙는다. */
export const Default: Story = {
  play: async ({ canvasElement }) => {
    const screen = within(canvasElement);
    await expect(screen.getByRole("tab", { name: "파싱 결과" }).getAttribute("aria-selected")).toBe(
      "true",
    );
    // 제목 블록의 수준 1이 화면의 `h2` 다(`h1` 은 문서 제목이다).
    await expect(screen.getByRole("heading", { level: 2, name: "3. 점검 주기" })).toBeTruthy();
    await expect(screen.getByRole("heading", { level: 3, name: "3.1 일일 점검" })).toBeTruthy();
    await expect(screen.getAllByRole("columnheader")).toHaveLength(3);
    await expect(screen.getByText("11쪽")).toBeTruthy();
    await expect(screen.getByText("12쪽")).toBeTruthy();
    await expect(screen.getByText("13쪽")).toBeTruthy();
    await expect(canvasElement.querySelectorAll('[aria-current="location"]')).toHaveLength(0);
  },
};

/** 원본 탭을 골랐다(보드 doc-original). 탭 줄에 "원본"이 골라지고 아래에 뷰어 칸과 내려받기가 선다. 파싱 결과는 그리지 않는다. */
export const OriginalSelected: Story = {
  args: { tab: "original" },
  play: async ({ canvasElement, args }) => {
    const screen = within(canvasElement);
    await expect(screen.getByRole("tab", { name: "원본" }).getAttribute("aria-selected")).toBe(
      "true",
    );
    await expect(screen.getByTitle("원본 PDF")).toBeTruthy();
    await expect(screen.queryByRole("heading", { level: 2, name: "3. 점검 주기" })).toBeNull();
    await userEvent.click(screen.getByRole("tab", { name: "파싱 결과" }));
    await expect(args.onTabChange).toHaveBeenLastCalledWith("parsed");
  },
};

/** 원본 탭이 없는 문서(임시 삭제한 가져온 문서). 탭은 파싱 결과 하나이고 `tab` 이 원본이어도 파싱 결과를 보인다. */
export const WithoutOriginal: Story = {
  args: { original: null, tab: "original" },
  play: async ({ canvasElement }) => {
    const screen = within(canvasElement);
    await expect(screen.getAllByRole("tab")).toHaveLength(1);
    await expect(screen.getByRole("heading", { level: 2, name: "3. 점검 주기" })).toBeTruthy();
  },
};

/** 조각 41(월간 점검의 문단과 표)을 골랐다. 두 블록이 칠해지고 첫 블록에 표지가 붙는다. */
export const Painted: Story = {
  args: { selection: { serial: 1, number: 41, range: [6, 7] } },
  play: async ({ canvasElement }) => {
    const painted = canvasElement.querySelectorAll('[aria-current="location"]');
    await expect(painted).toHaveLength(2);
    await expect(within(canvasElement).getByText("조각 41")).toBeTruthy();
  },
};

/** 블록이 한 토막(100개)보다 많다. 아래에 범위 넘기기가 선다. */
export const SecondWindow: Story = {
  args: {
    blocks: Array.from({ length: 100 }, (_, index) =>
      blockRow(100 + index, { page: null, text: `${String(100 + index)}번 블록의 문단이다.` }),
    ),
    total: 250,
    start: 100,
  },
  play: async ({ canvasElement, args }) => {
    const screen = within(canvasElement);
    await expect(screen.getByText("101–200")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "다음" }));
    await expect(args.onWindowChange).toHaveBeenLastCalledWith(200);
    await userEvent.click(screen.getByRole("button", { name: "이전" }));
    await expect(args.onWindowChange).toHaveBeenLastCalledWith(0);
  },
};

export const Reading: Story = {
  args: { blocks: null, total: 0, reading: true },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("파싱 결과를 읽는 중입니다.")).toBeTruthy();
  },
};

export const Empty: Story = {
  args: { blocks: [], total: 0 },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByText("수집하지 못해 파싱 결과가 없습니다."),
    ).toBeTruthy();
  },
};

export const ReadFailed: Story = {
  args: {
    blocks: null,
    total: 0,
    notice: (
      <FailureAlert
        title="파싱 결과를 읽지 못했습니다"
        message="서버에 문제가 생겼습니다. 잠시 뒤에 다시 하세요."
        requestId="0190f2c1-0000-7000-8000-000000000001"
      />
    ),
  },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("파싱 결과를 읽지 못했습니다")).toBeTruthy();
  },
};

/** 보드 doc-view 의 전체 모양. 머리, 파싱 결과, 조각 목록을 틀에 넣었고 조각 41을 골랐다. */
export const InFrame: Story = {
  decorators: [
    (Story) => (
      <AdminFrame
        nav={<AdminNav current="documents" />}
        account={
          <AccountMenu
            name="kim.dev"
            tier="system_admin"
            pending={false}
            failed={false}
            onLogOut={() => Promise.resolve()}
          />
        }
      >
        <DocumentHeader
          document={documentRow({
            id: "0190f2c1-0000-7000-8000-000000000101",
            title: "장비 점검 매뉴얼 v4.pdf",
            key: "manuals/점검/장비 점검 매뉴얼 v4.pdf",
            source: "nas-manuals",
            size_bytes: 2_516_582,
            updated_at: "2026-11-25T14:02:00",
          })}
          searchable={{ knowledgeBase: "default", indexVersion: 3, chunkTotal: 86 }}
          reingesting={false}
          onReingest={() => undefined}
        />
        <div className="flex flex-col gap-8 wide:flex-row wide:items-start">
          <Story />
          <ChunkPanel
            chunks={BOARD_CHUNKS}
            total={86}
            selectedId={BOARD_CHUNKS[2]?.id ?? null}
            reading={false}
            emptyMessage=""
            notice={null}
            canPrevious
            canNext
            busy={false}
            onSelect={() => undefined}
            onPrevious={() => undefined}
            onNext={() => undefined}
          />
        </div>
      </AdminFrame>
    ),
  ],
  args: { selection: { serial: 1, number: 41, range: [6, 7] } },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("heading", { level: 1, name: "장비 점검 매뉴얼 v4.pdf" }),
    ).toBeTruthy();
    await expect(within(canvasElement).getByText("조각 41")).toBeTruthy();
  },
};
