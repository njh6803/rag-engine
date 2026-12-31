// 검색 시험 본문의 견본(보드 try, try-states, try-m). 틀(AdminFrame) 안에서 그린다. 검색 전, 결과가 있는 화면, 결과가 없는 화면,
// 검색하는 중, 현재 색인 버전이 없는 지식베이스, 검색을 못 한 화면(까닭이 없는 때와 까닭 넷), 서버가 칸을 거절한 화면, 지식베이스 목록을
// 읽지 못한 화면이다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, within } from "storybook/test";
import { RequestFailure } from "../../api/failure";
import { EMPTY_DRAFT } from "../../format/search";
import { aGroupId, aKnowledgeBaseId } from "../../testing/ids";
import { aHit, aSearchResponse } from "../../testing/search";
import { FailureAlert } from "../molecules/FailureAlert";
import { ReadFailureAlert } from "../molecules/ReadFailureAlert";
import { ScreenHeader } from "../molecules/ScreenHeader";
import { SearchFailureNotice } from "../molecules/SearchFailureNotice";
import { AdminFrame } from "../templates/AdminFrame";
import { AccountMenu } from "./AccountMenu";
import { AdminNav } from "./AdminNav";
import { SearchTestView } from "./SearchTestView";

const account = (
  <AccountMenu
    name="ops-lead"
    tier="system_admin"
    pending={false}
    failed={false}
    onLogOut={fn(() => Promise.resolve())}
  />
);

const ASKED = {
  ...EMPTY_DRAFT,
  query: "월간 점검에서 확인할 항목",
  knowledgeBase: aKnowledgeBaseId("default"),
};

const meta = {
  title: "organisms/SearchTestView",
  component: SearchTestView,
  parameters: { layout: "fullscreen" },
  decorators: [
    (Story) => (
      <AdminFrame nav={<AdminNav current="search" />} account={account}>
        <ScreenHeader
          title="검색 시험"
          description="MCP 클라이언트가 같은 질문으로 검색하면 받는 결과입니다."
        />
        <Story />
      </AdminFrame>
    ),
  ],
  args: {
    draft: ASKED,
    onChange: fn(),
    knowledgeBases: [
      {
        id: aKnowledgeBaseId("default"),
        name: "default",
        groups: [
          { id: aGroupId("인사 규정"), name: "인사 규정", is_default: true, document_count: 312 },
          { id: aGroupId("개발 공통"), name: "개발 공통", is_default: false, document_count: 87 },
        ],
      },
      {
        id: aKnowledgeBaseId("handbook"),
        name: "handbook",
        groups: [
          { id: aGroupId("개발 공통"), name: "개발 공통", is_default: false, document_count: 87 },
        ],
      },
    ],
    noCurrentVersion: false,
    issues: {},
    pending: false,
    unreadable: false,
    response: aSearchResponse(),
    failure: null,
    onSubmit: fn(),
  },
} satisfies Meta<typeof SearchTestView>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 결과가 선 기본 화면. 머리에 건수와 걸린 시간, 카드마다 순위와 점수, 근거 위치가 보인다. */
export const Results: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("heading", { name: "결과 4건, 182ms 걸림" })).toBeTruthy();
    await expect(canvas.getAllByRole("article")).toHaveLength(4);
    await expect(canvas.getByText("질문은 저장하지 않습니다.")).toBeTruthy();
  },
};

/** 그룹 하나로 걸러 찾은 화면(화면 11). 그룹 거르기에 칩이 서고, 결과 카드마다 그 조각의 그룹 이름이 보인다. */
export const GroupFiltered: Story = {
  args: {
    draft: { ...ASKED, groups: [aGroupId("인사 규정")] },
    response: aSearchResponse({
      results: [
        aHit(),
        aHit({ chunk_id: "0190f2c1-0000-7000-8000-0000000000c2", rank: 2, score: 0.7 }),
      ],
    }),
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("그룹 거르기")).toBeTruthy();
    await expect(canvas.getAllByRole("article")).toHaveLength(2);
    // 칩 하나와 결과 카드 둘에 그룹 이름이 보인다.
    await expect(canvas.getAllByText("인사 규정")).toHaveLength(3);
  },
};

/** 아직 검색하지 않았다. 질문 칸과 조건만 서고 결과 자리에는 안내가 선다. */
export const BeforeSearch: Story = {
  args: { draft: { ...EMPTY_DRAFT, knowledgeBase: aKnowledgeBaseId("default") }, response: null },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByText(
        "질문을 적고 검색하면 MCP 클라이언트가 받는 결과가 여기에 섭니다.",
      ),
    ).toBeTruthy();
  },
};

/** 검색이 가는 동안. 결과 자리에 읽는 중 표시가 서고 검색 단추는 잠긴다. */
export const Searching: Story = {
  args: { pending: true, response: null },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("progressbar", { name: "검색하는 중" }),
    ).toBeTruthy();
  },
};

/** 맞는 조각이 없다. 건수와 걸린 시간은 그대로 보이고 다음에 해 볼 일이 선다. */
export const NoResults: Story = {
  args: { response: aSearchResponse({ results: [], took_ms: 95.6 }) },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("heading", { name: "결과 0건, 96ms 걸림" })).toBeTruthy();
    await expect(canvas.getByText("맞는 조각이 없습니다.")).toBeTruthy();
  },
};

/** 고른 지식베이스에 현재 색인 버전이 없다. 검색 단추가 잠기고 결과 자리에 알림이 선다. */
export const NoCurrentVersion: Story = {
  args: { noCurrentVersion: true, response: null },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByText("지식베이스 default에는 아직 현재 색인 버전이 없습니다"),
    ).toBeTruthy();
  },
};

/** 서버가 검색을 하지 못했다. 적은 질문과 조건은 그대로 두고 결과 자리에 알림이 선다. */
export const SearchFailed: Story = {
  args: {
    response: null,
    failure: (
      <FailureAlert
        title="검색하지 못했습니다"
        message="지금은 검색을 쓸 수 없습니다. 잠시 뒤에 다시 하세요."
        requestId="0190f2c1-0000-7000-8000-000000000001"
      />
    ),
  },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("검색하지 못했습니다")).toBeTruthy();
  },
};

const REQUEST_ID = "0190f2c1-0000-7000-8000-000000000001";

/** Qdrant 에 닿지 못했다(보드 try, try-m). */
export const QdrantUnreachable: Story = {
  args: {
    response: null,
    failure: (
      <SearchFailureNotice
        cause="qdrant_unreachable"
        knowledgeBaseName="default"
        requestId={REQUEST_ID}
      />
    ),
  },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("지금은 검색할 수 없습니다")).toBeTruthy();
    await expect(within(canvasElement).getByText(/Qdrant에 닿지 못했습니다/)).toBeTruthy();
  },
};

/** Qdrant 가 요청을 거절했다. */
export const QdrantRefused: Story = {
  args: {
    response: null,
    failure: (
      <SearchFailureNotice
        cause="qdrant_refused"
        knowledgeBaseName="default"
        requestId={REQUEST_ID}
      />
    ),
  },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText(/Qdrant가 요청을 거절했습니다/)).toBeTruthy();
  },
};

/** 검색 사본을 채우는 중이다(보드 try-preparing). 기다리면 끝나는 일이라 정보 톤이고 대시보드 링크가 선다. */
export const SearchCopyFilling: Story = {
  args: {
    response: null,
    failure: (
      <SearchFailureNotice
        cause="search_copy_filling"
        knowledgeBaseName="default"
        requestId={REQUEST_ID}
      />
    ),
  },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("link", { name: "대시보드에서 진행 보기" }),
    ).toBeTruthy();
  },
};

/** 임베딩 모델이 바뀌어 지금 색인으로 검색할 수 없다. */
export const EmbeddingModelChanged: Story = {
  args: {
    response: null,
    failure: (
      <SearchFailureNotice
        cause="embedding_model_changed"
        knowledgeBaseName="default"
        requestId={REQUEST_ID}
      />
    ),
  },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText(/임베딩 모델이 바뀌어/)).toBeTruthy();
  },
};

/** 서버가 칸의 값을 거절했다. 그 칸 아래에 사람의 말로 까닭이 선다. */
export const FieldRejected: Story = {
  args: {
    draft: { ...ASKED, minScore: "1.5" },
    response: null,
    issues: {
      minScore:
        "최소 점수는 0 이상 1 이하의 수로 적으세요. 리랭커가 없는 지식베이스에는 쓸 수 없습니다.",
    },
  },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByText(
        "최소 점수는 0 이상 1 이하의 수로 적으세요. 리랭커가 없는 지식베이스에는 쓸 수 없습니다.",
      ),
    ).toBeTruthy();
  },
};

/** 지식베이스 목록을 읽지 못했다. 목록 칸은 비고 검색 단추는 잠긴다. 위에 읽지 못했다는 알림이 선다. */
export const KnowledgeBasesUnreadable: Story = {
  args: {
    draft: { ...ASKED, knowledgeBase: "" },
    knowledgeBases: [],
    unreadable: true,
    response: null,
  },
  decorators: [
    (Story) => (
      <>
        <ReadFailureAlert
          since={new Date(2026, 10, 26, 19, 38)}
          readAt={null}
          error={new RequestFailure(null, null)}
        />
        <Story />
      </>
    ),
  ],
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole("status").textContent).toContain(
      "서버에 닿지 않습니다",
    );
  },
};
