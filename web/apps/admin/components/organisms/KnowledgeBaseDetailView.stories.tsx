// 지식베이스 하나 화면의 견본(보드 kb-page, kb-reindex, kb-default). 틀(AdminFrame) 안에서 그린다. 경로 줄, 제목과 UUID, 색인,
// 든 그룹, 설정, 설치가 정하는 것이 위에서 아래로 한 열로 서므로 좁은 폭(사진 비교의 폭 320)도 같은 구조다. 처음 모습, 기본
// 지식베이스, 재색인이 필요한 경우(청킹을 바꿈, 임베딩 모델이 바뀜), 재색인이 도는 경우, 시작 요청의 실패, 든 그룹이 없는 경우,
// 리랭커 서버가 없는 설치, 없는 UUID 의 안내다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, within } from "storybook/test";
import { failureOf } from "../../api/failure";
import {
  aKnowledgeBaseDetail,
  aKnowledgeBaseGroup,
  anInstallationWithoutReranker,
} from "../../testing/knowledgeBases";
import { AdminFrame } from "../templates/AdminFrame";
import { AccountMenu } from "./AccountMenu";
import { AdminNav } from "./AdminNav";
import { KnowledgeBaseDetailView } from "./KnowledgeBaseDetailView";
import { KnowledgeBaseNotFound } from "./KnowledgeBaseNotFound";

const account = (
  <AccountMenu
    name="ops-lead"
    tier="system_admin"
    pending={false}
    failed={false}
    onLogOut={fn(() => Promise.resolve())}
  />
);

const PROBLEM = {
  type: "about:blank",
  title: "문제",
  request_id: "0190f2c1-aaaa-7000-8000-00000000007a",
} as const;

const GROUPS = [
  aKnowledgeBaseGroup("설비 매뉴얼", { document_count: 312, chunk_count: 4710 }),
  aKnowledgeBaseGroup("점검 기록", { document_count: 48, chunk_count: 960 }),
];

const FILLED = aKnowledgeBaseDetail("설비 지식베이스", {
  description: "설비 매뉴얼과 점검 기록",
  document_count: 360,
  chunk_count: 5670,
  groups: GROUPS,
});

const meta = {
  title: "organisms/KnowledgeBaseDetailView",
  component: KnowledgeBaseDetailView,
  parameters: { layout: "fullscreen" },
  decorators: [
    (Story) => (
      <AdminFrame nav={<AdminNav current="knowledgeBases" />} account={account}>
        <Story />
      </AdminFrame>
    ),
  ],
  args: {
    knowledgeBase: FILLED,
    reindexPending: false,
    reindexFailure: null,
    onStartReindex: fn(),
  },
} satisfies Meta<typeof KnowledgeBaseDetailView>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 처음 모습. 재색인이 필요 없으니 경고가 없다. 든 그룹의 이름은 그 그룹 화면으로 가는 링크다. */
export const Default: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("heading", { level: 1, name: "설비 지식베이스" })).toBeTruthy();
    await expect(canvas.getByRole("link", { name: "설비 매뉴얼" })).toBeTruthy();
    await expect(canvas.queryByText("다시 색인해야 합니다")).toBeNull();
  },
};

/** 기본 지식베이스. 이름 옆에 "기본" 표지가 선다. */
export const DefaultKnowledgeBase: Story = {
  args: {
    knowledgeBase: aKnowledgeBaseDetail("default", {
      groups: [aKnowledgeBaseGroup("기본", { is_default: true, document_count: 1284 })],
    }),
  },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getAllByText("기본").length).toBeGreaterThan(0);
  },
};

/** 청킹 설정을 바꿨다. 경고에 바뀐 값이 괄호로 붙고, 재색인하는 동안 검색이 지금의 색인 버전으로 답한다는 말이 이어진다. */
export const ChunkingChanged: Story = {
  args: {
    knowledgeBase: {
      ...FILLED,
      reindex_needed: true,
      reindex_reasons: ["chunking_settings_changed"],
      settings: {
        ...FILLED.settings,
        chunking: { strategy: "heading", max_tokens: 768, overlap_tokens: 96 },
      },
    },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("다시 색인해야 합니다")).toBeTruthy();
    await expect(canvas.getByRole("button", { name: "재색인 시작" })).toBeTruthy();
  },
};

/** 설치의 임베딩 모델이 바뀌었다. 검색이 맞지 않는 결과를 낼 수 있다는 경고가 선다. */
export const EmbeddingChanged: Story = {
  args: {
    knowledgeBase: {
      ...FILLED,
      reindex_needed: true,
      reindex_reasons: ["embedding_changed"],
    },
  },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByText(/설치의 임베딩 모델이 바뀌었습니다/u),
    ).toBeTruthy();
  },
};

/** 재색인 시작 요청이 가는 중이다. 단추가 막혀 있다. */
export const ReindexStarting: Story = {
  args: {
    knowledgeBase: {
      ...FILLED,
      reindex_needed: true,
      reindex_reasons: ["chunker_changed"],
    },
    reindexPending: true,
  },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("button", { name: "재색인 시작" }).hasAttribute("disabled"),
    ).toBe(true);
  },
};

/** 재색인이 돈다. 경고 대신 진행 줄이 서고 단추는 없다. */
export const Reindexing: Story = {
  args: {
    knowledgeBase: {
      ...FILLED,
      reindex_needed: true,
      reindex_reasons: ["chunker_changed"],
      building: {
        index_version_id: "0190f2c1-0000-7000-8000-0000000000d4",
        number: 4,
        total: 360,
        pending: 180,
        indexed: 176,
        failed: 4,
      },
    },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("다시 색인하는 중입니다")).toBeTruthy();
    await expect(canvas.queryByRole("button", { name: "재색인 시작" })).toBeNull();
  },
};

/** 시작을 눌렀더니 다른 운영자가 먼저 시작했다는 거절(409)이다. 알림이 색인 절 위에 선다. */
export const ReindexRejected: Story = {
  args: {
    knowledgeBase: {
      ...FILLED,
      reindex_needed: true,
      reindex_reasons: ["chunker_changed"],
    },
    reindexFailure: failureOf(409, {
      ...PROBLEM,
      status: 409,
      code: "reindex_in_progress",
    }),
  },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("재색인을 시작하지 못했습니다")).toBeTruthy();
  },
};

/** 든 그룹이 없다. 어느 문서도 이 지식베이스에서 검색되지 않는다. */
export const NoGroups: Story = {
  args: {
    knowledgeBase: aKnowledgeBaseDetail("보관 지식베이스", {
      groups: [],
      document_count: 0,
      chunk_count: 0,
      current_index_version: null,
      index_versions: [],
      reindex_needed: true,
      reindex_reasons: ["no_current_version"],
    }),
  },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("든 그룹이 없습니다.")).toBeTruthy();
  },
};

/** 리랭커 서버가 없는 설치. 설정에는 리랭커가 꺼져 있고 설치 절에 그 사실이 선다. */
export const NoRerankerInstalled: Story = {
  args: {
    knowledgeBase: {
      ...FILLED,
      installation: anInstallationWithoutReranker(),
      settings: { ...FILLED.settings, reranker_enabled: false, reranker_model: null },
    },
  },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("설치에 리랭커 서버가 없습니다.")).toBeTruthy();
  },
};

/** 주소의 UUID 가 가리키는 지식베이스가 없다. 안내와 목록으로 가는 링크만 선다. */
export const NotFound: Story = {
  render: () => <KnowledgeBaseNotFound />,
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(
      canvas.getByRole("heading", { level: 1, name: "지식베이스를 찾을 수 없습니다" }),
    ).toBeTruthy();
    await expect(canvas.getByRole("link", { name: "지식베이스 목록으로" })).toBeTruthy();
  },
};
