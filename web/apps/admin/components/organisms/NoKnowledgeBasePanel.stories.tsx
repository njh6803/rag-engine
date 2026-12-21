// 지식베이스 없음인 문서의 조각 자리 알림 견본(그려 둔 보드 doc-view-nokb). 마지막 견본은 보드의 전체 모양(머리, 파싱 결과, 알림)을
// 틀에 넣어 그린다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, within } from "storybook/test";
import { documentRow } from "../../testing/documents";
import { BOARD_BLOCKS } from "../../testing/documentView";
import { aGroupId } from "../../testing/ids";
import { AdminFrame } from "../templates/AdminFrame";
import { AccountMenu } from "./AccountMenu";
import { AdminNav } from "./AdminNav";
import { DocumentHeader } from "./DocumentHeader";
import { NoKnowledgeBasePanel } from "./NoKnowledgeBasePanel";
import { ParsedContentPanel } from "./ParsedContentPanel";

const meta = {
  title: "organisms/NoKnowledgeBasePanel",
  component: NoKnowledgeBasePanel,
  parameters: { layout: "fullscreen" },
  decorators: [
    (Story) => (
      <div className="flex flex-col p-4">
        <Story />
      </div>
    ),
  ],
  args: { group: "신규 사업" },
} satisfies Meta<typeof NoKnowledgeBasePanel>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 까닭과 지식베이스 목록으로 가는 단추가 선다. */
export const Default: Story = {
  play: async ({ canvasElement }) => {
    const screen = within(canvasElement);
    await expect(screen.getByRole("heading", { level: 2, name: "조각이 없습니다" })).toBeTruthy();
    await expect(
      screen.getByText(/이 문서의 그룹\(신규 사업\)이 어느 지식베이스에도/u),
    ).toBeTruthy();
    await expect(
      screen.getByRole("link", { name: "그룹을 지식베이스에 넣기" }).getAttribute("href"),
    ).toBe("/knowledge-bases");
  },
};

/** 화면 6. 문서 하나 화면에서 왼쪽 파싱 결과는 그대로 보이고 오른쪽 조각 자리에 이 알림이 선다. */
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
            id: "0190f2c1-0000-7000-8000-000000000109",
            title: "신사업 검토 보고서.pdf",
            key: "신사업 검토 보고서.pdf",
            source: "upload",
            group: "신규 사업",
            group_id: aGroupId("신규 사업"),
            overall_status: "no_knowledge_base",
            size_bytes: 1_048_576,
            updated_at: "2026-11-25T14:02:00",
            indexes: [],
          })}
          searchable={{ knowledgeBase: null, indexVersion: null, chunkTotal: 0 }}
          reingesting={false}
          onReingest={() => undefined}
        />
        <div className="flex flex-col gap-8 wide:flex-row wide:items-start">
          <ParsedContentPanel
            blocks={BOARD_BLOCKS}
            total={BOARD_BLOCKS.length}
            start={0}
            size={100}
            selection={null}
            reading={false}
            emptyMessage=""
            notice={null}
            busy={false}
            onWindowChange={fn()}
            tab="parsed"
            onTabChange={fn()}
            original={null}
          />
          <Story />
        </div>
      </AdminFrame>
    ),
  ],
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("heading", { level: 1, name: "신사업 검토 보고서.pdf" }),
    ).toBeTruthy();
    await expect(within(canvasElement).getByText("조각이 없습니다")).toBeTruthy();
  },
};
