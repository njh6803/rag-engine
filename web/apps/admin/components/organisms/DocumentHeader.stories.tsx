// 문서 하나의 화면 머리 견본(보드 doc-view). 위에 문서 목록으로 돌아가는 링크, 제목과 상태 배지, 원천과 키 줄, 사실 칸이다. 실패한
// 문서와 건너뛴 문서에는 사유 알림이 붙고, 지식베이스 칸은 검색되는 판, 아직 읽는 중, 어느 지식베이스에도 들지 않음으로 갈린다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, within } from "storybook/test";
import { documentRow } from "../../testing/documents";
import { DocumentHeader } from "./DocumentHeader";

const INDEXED = documentRow({
  id: "0190f2c1-0000-7000-8000-000000000101",
  title: "장비 점검 매뉴얼 v4.pdf",
  key: "manuals/점검/장비 점검 매뉴얼 v4.pdf",
  source: "nas-manuals",
  size_bytes: 2_516_582,
  updated_at: "2026-11-25T14:02:00",
});

const meta = {
  title: "organisms/DocumentHeader",
  component: DocumentHeader,
  parameters: { layout: "fullscreen" },
  decorators: [
    (Story) => (
      <div className="p-4">
        <Story />
      </div>
    ),
  ],
  args: {
    document: INDEXED,
    searchable: { knowledgeBase: "default", indexVersion: 3, chunkTotal: 86 },
  },
} satisfies Meta<typeof DocumentHeader>;

// 서버는 실패하거나 건너뛴 문서, 임시 삭제한 문서에도 볼 판의 번호를 채우고 조각만 비워 답한다.
const WITHOUT_CHUNKS = { knowledgeBase: "default", indexVersion: 3, chunkTotal: 0 } as const;

export default meta;
type Story = StoryObj<typeof meta>;

export const Indexed: Story = {
  play: async ({ canvasElement }) => {
    const screen = within(canvasElement);
    await expect(
      screen.getByRole("heading", { level: 1, name: "장비 점검 매뉴얼 v4.pdf" }),
    ).toBeTruthy();
    await expect(screen.getByText("성공")).toBeTruthy();
    await expect(screen.getByText("2.4MB")).toBeTruthy();
    await expect(screen.getByText(/색인 버전 3에서 검색됩니다/u)).toBeTruthy();
    await expect(screen.getByRole("link", { name: "문서 목록" }).getAttribute("href")).toBe(
      "/documents",
    );
  },
};

/** 수집하지 못한 문서. 머리에 실패 배지와 사유가 붙는다. */
export const Failed: Story = {
  args: {
    document: documentRow({
      title: "신규 입사자 안내.hwpx",
      mime: "application/hwp+zip",
      overall_status: "failed",
      overall_error_code: "parse_timeout",
      indexes: [],
    }),
    searchable: WITHOUT_CHUNKS,
  },
  play: async ({ canvasElement }) => {
    const screen = within(canvasElement);
    await expect(screen.getByText("수집하지 못했습니다")).toBeTruthy();
    await expect(screen.getByText("문서를 읽는 데 시간이 너무 오래 걸려 멈췄습니다.")).toBeTruthy();
    await expect(screen.getByText("HWPX")).toBeTruthy();
    await expect(screen.getByText(/색인 버전 3에 없어 검색되지 않습니다/u)).toBeTruthy();
  },
};

/** 판은 있는데 아직 만드는 중이거나 현재 판이 없어 검색되는 판이 없는 지식베이스. */
export const NoIndexVersion: Story = {
  args: { searchable: { knowledgeBase: "default", indexVersion: null, chunkTotal: 0 } },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByText(/아직 검색되는 색인 버전이 없습니다/u),
    ).toBeTruthy();
  },
};

export const Skipped: Story = {
  args: {
    document: documentRow({
      title: "보안 서약서.pdf",
      overall_status: "skipped",
      skip_reason: "encrypted",
      indexes: [],
    }),
    searchable: WITHOUT_CHUNKS,
  },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("암호가 걸려 있습니다")).toBeTruthy();
  },
};

export const Deleted: Story = {
  args: {
    document: documentRow({
      title: "지난 규정집.docx",
      mime: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
      overall_status: "deleted",
      deleted_at: "2026-11-30T00:00:00",
      indexes: [],
    }),
    searchable: WITHOUT_CHUNKS,
  },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("임시 삭제")).toBeTruthy();
  },
};

/** 조각을 읽는 동안 지식베이스 칸은 읽는 중이라고 쓴다. */
export const Reading: Story = {
  args: { searchable: null },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("읽는 중입니다")).toBeTruthy();
  },
};

export const NoKnowledgeBase: Story = {
  args: { searchable: { knowledgeBase: null, indexVersion: null, chunkTotal: 0 } },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByText(/어느 지식베이스에도 들지 않아 검색되지 않습니다/u),
    ).toBeTruthy();
  },
};

/** 긴 제목과 키는 칸을 넘지 않고 줄을 바꾼다. */
export const LongNames: Story = {
  args: {
    document: documentRow({
      title: "2026년 하반기 설비 통합 점검 결과 보고서와 부속 서류 모음 최종본 수정 3차 확정.pdf",
      key: "reports/2026/h2/설비-통합-점검/결과-보고서-부속-서류-모음/최종본-수정-3차-확정.pdf",
      source: "groupware-push",
    }),
  },
};
