// 대시보드 본문의 견본(보드 dash, dash-empty, dash-error, dash-m, 평가가 떨어진 eval-screen 의 dash 와 dash-m). 틀(AdminFrame) 안에서 그린다. 기본 화면, 검색이 없는 화면, 색인
// 버전을 만드는 중, 첫 설치, 읽지 못한 채 값이 남은 화면과 값이 없는 화면, 읽는 중이다. 실패한 문서의 줄(보드 8a, 8b, 까닭이 여섯
// 가지 이상), Qdrant의 위험 줄(보드 4a, 4b, 비밀 키가 다름, 그 밖의 거절), 검색을 준비하는 중(8c)과 알림이 여럿인 화면(8d)도
// 선다. 폭 375의 그림(10a, 10b)은 사진 비교가 좁은 창으로도 찍는다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, within } from "storybook/test";
import { RequestFailure } from "../../api/failure";
import {
  aBackupStatus,
  aBackupWarning,
  aDashboard,
  aKnowledgeBase,
  anEmptyDashboard,
  aSearchCopy,
  someFailedDocuments,
  somePreparingKnowledgeBases,
} from "../../testing/dashboard";
import { aDropItem, aFailureItem } from "../../testing/evaluationSchedules";
import { anInstallation } from "../../testing/knowledgeBases";
import { aLastReindex, anIndexVersion } from "../../testing/reindexHistory";
import { aPushSource, aRecord, aSource, at } from "../../testing/sources";
import { Button } from "@rag-engine/ui";
import { ReadFailureAlert } from "../molecules/ReadFailureAlert";
import { ScreenHeader } from "../molecules/ScreenHeader";
import { AdminFrame } from "../templates/AdminFrame";
import { AccountMenu } from "./AccountMenu";
import { AdminNav } from "./AdminNav";
import { DashboardView } from "./DashboardView";

const account = (
  <AccountMenu
    name="ops-lead"
    tier="system_admin"
    pending={false}
    failed={false}
    onLogOut={fn(() => Promise.resolve())}
  />
);

const NOW = new Date(2026, 10, 26, 19, 38, 30);
const RUNNING = {
  status: "running",
  started_at: at(11, 26, 19, 26),
  finished_at: null,
} as const;

const SOURCES = [
  aSource({
    name: "nas-manuals",
    last_sync: aRecord({ status: "failed", failure_code: "source_unreadable" }),
  }),
  aSource({
    name: "nas-handbook",
    schedule: "0 */6 * * *",
    next_run_at: at(11, 27, 0, 0),
    last_sync: aRecord(RUNNING),
  }),
  aSource({
    name: "nas-policies",
    schedule: "0 3 * * 1",
    next_run_at: null,
    paused: true,
    last_sync: aRecord({ started_at: at(11, 23, 3, 0), finished_at: at(11, 23, 3, 1) }),
  }),
  aPushSource("groupware-push"),
  aPushSource("upload", 12),
];

function header(readAt: string | null) {
  return (
    <ScreenHeader
      title="대시보드"
      description={
        readAt === null
          ? "30초마다 새로 읽습니다."
          : `30초마다 새로 읽습니다. ${readAt}에 읽었습니다.`
      }
      action={<Button variant="secondary">새로 고침</Button>}
    />
  );
}

const meta = {
  title: "organisms/DashboardView",
  component: DashboardView,
  parameters: { layout: "fullscreen" },
  decorators: [
    (Story, { parameters }) => (
      <AdminFrame
        nav={<AdminNav current="dashboard" evaluationWarning={parameters["warning"] === true} />}
        account={account}
      >
        {header("19:38")}
        <Story />
      </AdminFrame>
    ),
  ],
  args: {
    dashboard: aDashboard(),
    sources: SOURCES,
    knowledgeBases: [aKnowledgeBase()],
    installation: anInstallation(),
    reading: false,
    now: NOW,
    canManageBackups: true,
    reindex: { pending: false, failure: null, onStart: fn() },
    reingest: { pending: false, failure: null, result: null, onReingest: fn() },
  },
} satisfies Meta<typeof DashboardView>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 숫자 카드, 원천 표, 색인 칸이 선 기본 화면. */
export const Default: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("link", { name: "수집 대기 문서 3 건 보기" })).toBeTruthy();
    await expect(canvas.getByRole("link", { name: "실패한 문서 2 건 보기" })).toBeTruthy();
    await expect(canvas.getByText("182ms")).toBeTruthy();
    await expect(canvas.getByText("12분째")).toBeTruthy();
    await expect(canvas.getByRole("table", { name: "색인" })).toBeTruthy();
    await expect(canvas.getByRole("link", { name: "default" })).toBeTruthy();
  },
};

/** 최근 24시간에 검색이 한 건도 없다. */
export const NoSearches: Story = {
  args: {
    dashboard: aDashboard({
      search_latency: { window_hours: 24, count: 0, p50_ms: null, p95_ms: null },
    }),
  },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("최근 24시간 검색 없음")).toBeTruthy();
  },
};

const BUILDING = {
  index_version_id: "0190f2c1-0000-7000-8000-0000000000d4",
  number: 4,
  total: 18902,
  pending: 6492,
  indexed: 12400,
  failed: 10,
};

/** 새 색인 버전을 만드는 중이다. 위의 확인 필요 상자에 진행 줄이 서고 색인 칸에도 진행이 적힌다. */
export const Building: Story = {
  args: {
    knowledgeBases: [aKnowledgeBase({ reindex_needed: true, building: BUILDING })],
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("progressbar", { name: "재색인 진행" })).toBeTruthy();
    await expect(canvas.getByText("12,410 / 18,902 문서")).toBeTruthy();
    await expect(
      canvas.getByText(
        "새 색인 버전을 만드는 중입니다. 문서 18,902건 가운데 12,410건을 처리했습니다.",
      ),
    ).toBeTruthy();
  },
};

/** 새 릴리스가 낱말 분석기를 바꿔 다시 색인해야 한다. 확인 필요 상자에 경고 줄과 "재색인 시작" 단추가 선다. */
export const ReindexNeeded: Story = {
  args: {
    knowledgeBases: [
      aKnowledgeBase({ reindex_needed: true, reindex_reasons: ["tokenizer_changed"] }),
    ],
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("default 지식베이스를 다시 색인해야 합니다")).toBeTruthy();
    await expect(canvas.getByRole("button", { name: "재색인 시작" })).toBeTruthy();
  },
};

/** 다시 색인할 까닭이 여럿이고 그중 임베딩이 바뀌었다. 범위는 모든 문서를 처음부터 다시 색인하는 것이다. */
export const ReindexNeededManyReasons: Story = {
  args: {
    knowledgeBases: [
      aKnowledgeBase({
        reindex_needed: true,
        reindex_reasons: ["embedding_changed", "chunker_changed", "tokenizer_changed"],
      }),
    ],
  },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText(/문서를 처음부터 다시 색인합니다/)).toBeTruthy();
  },
};

/** 지식베이스가 셋이다. 색인 표가 한 줄씩 서고, 임베딩이 바뀐 지식베이스의 경고 줄에는 그 화면으로 가는 링크가 붙는다. */
export const ThreeKnowledgeBases: Story = {
  args: {
    knowledgeBases: [
      aKnowledgeBase({ name: "전사 지식" }),
      aKnowledgeBase({
        name: "영업 지원",
        chunk_count: 6210,
        document_count: 614,
        search_blocked: true,
      }),
      aKnowledgeBase({
        name: "개발 문서",
        chunk_count: 9876,
        document_count: 1104,
        reindex_needed: true,
        reindex_reasons: ["embedding_changed"],
      }),
    ],
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(
      within(canvas.getByRole("table", { name: "색인" })).getAllByRole("row"),
    ).toHaveLength(4);
    await expect(canvas.getByText("영업 지원 지식베이스의 검색이 멈췄습니다")).toBeTruthy();
    await expect(canvas.getByRole("link", { name: "지식베이스 설정으로" })).toBeTruthy();
    // 하나는 임베딩이 바뀐 지식베이스의 경고 줄, 하나는 색인 칸 아래의 링크다.
    await expect(canvas.getAllByRole("link", { name: "지식베이스 화면으로" })).toHaveLength(2);
  },
};

/** 재색인 시작을 보내는 중이다. 단추가 막혀 있다. */
export const ReindexStarting: Story = {
  args: {
    knowledgeBases: [
      aKnowledgeBase({ reindex_needed: true, reindex_reasons: ["chunker_changed"] }),
    ],
    reindex: { pending: true, failure: null, onStart: fn() },
  },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("button", { name: "재색인 시작" }).hasAttribute("disabled"),
    ).toBe(true);
  },
};

/** 재색인 시작이 거절됐다. 상자 안, 경고 줄 위에 실패 알림이 선다. */
export const ReindexFailed: Story = {
  args: {
    knowledgeBases: [
      aKnowledgeBase({ reindex_needed: true, reindex_reasons: ["chunker_changed"] }),
    ],
    reindex: {
      pending: false,
      failure: { id: aKnowledgeBase().id, error: new RequestFailure(null, null) },
      onStart: fn(),
    },
  },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole("alert").textContent).toContain(
      "재색인을 시작하지 못했습니다",
    );
  },
};

const FAILED = aBackupWarning();
const MISSED = aBackupWarning({
  kind: "missed",
  schedule_name: "weekly",
  at: "2026-12-06T18:00:00Z",
  code: null,
  more: 1,
});
const NONE_ENABLED = aBackupWarning({
  kind: "none_enabled",
  schedule_name: null,
  at: null,
  code: null,
});

/** 시스템 관리자가 본 화면(보드 dash-a). 백업 경고 셋이 재색인 줄 위에 서고 줄마다 백업 화면으로 가는 링크가 있다. */
export const BackupWarnings: Story = {
  args: {
    dashboard: aDashboard({ backup: aBackupStatus([FAILED, MISSED, NONE_ENABLED]) }),
    knowledgeBases: [
      aKnowledgeBase({ reindex_needed: true, reindex_reasons: ["tokenizer_changed"] }),
    ],
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("4건")).toBeTruthy();
    await expect(canvas.getByText("가장 최근 예약 백업이 실패했습니다")).toBeTruthy();
    await expect(canvas.getByText("예약 백업이 제때 생성되지 않았습니다")).toBeTruthy();
    await expect(canvas.getByText("켜진 백업 예약이 없습니다")).toBeTruthy();
    await expect(canvas.getAllByRole("link", { name: "백업 화면으로" })).toHaveLength(3);
  },
};

/** 관리자 단계가 본 화면(보드 dash-admin). 링크 대신 시스템 관리자에게 알리라는 안내가 선다. */
export const BackupWarningsForAdmin: Story = {
  args: {
    dashboard: aDashboard({ backup: aBackupStatus([FAILED]) }),
    canManageBackups: false,
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(
      canvas.getByText("백업은 시스템 관리자가 다룹니다. 시스템 관리자에게 알리세요."),
    ).toBeTruthy();
    await expect(canvas.queryByRole("link", { name: "백업 화면으로" })).toBeNull();
  },
};

/** 문서가 하나도 없는 첫 설치(보드 dash-first). 숫자와 표 대신 시작 안내가 서고, 켜진 백업 예약이 없다는 경고가 그 위에 선다. */
export const FirstRun: Story = {
  args: { dashboard: anEmptyDashboard(), sources: [], knowledgeBases: [] },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("link", { name: "파일 올리기" })).toBeTruthy();
    await expect(canvas.queryByRole("table", { name: "원천" })).toBeNull();
    await expect(canvas.getByText("켜진 백업 예약이 없습니다")).toBeTruthy();
  },
};

/** 값을 새로 읽지 못했다. 마지막으로 읽은 값은 그대로 두고 위에 알림이 선다. */
export const ReadFailedWithValues: Story = {
  decorators: [
    (Story) => (
      <>
        <ReadFailureAlert
          since={new Date(2026, 10, 26, 19, 39)}
          readAt={new Date(2026, 10, 26, 19, 38)}
          error={new RequestFailure(null, null)}
        />
        <Story />
      </>
    ),
  ],
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("status").textContent).toContain("아래는 19:38에 읽은 값입니다.");
    await expect(canvas.getByRole("link", { name: "실패한 문서 2 건 보기" })).toBeTruthy();
  },
};

/** 한 번도 읽지 못한 채 서버에 닿지 못했다. 알림만 선다. */
export const ReadFailed: Story = {
  args: { dashboard: null, sources: null, knowledgeBases: null },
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

/** 아직 읽는 중이다. */
export const Loading: Story = {
  args: { dashboard: null, sources: null, knowledgeBases: null, reading: true },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("progressbar", { name: "대시보드를 읽는 중" }),
    ).toBeTruthy();
  },
};

/** 지식베이스 없음인 문서가 있다. 숫자 카드에 점선 원 아이콘과 수가 서고 문서 화면으로 가는 링크다. */
export const WithNoKnowledgeBaseDocuments: Story = {
  args: {
    dashboard: aDashboard({
      documents: {
        total: 1296,
        waiting: 1,
        ingesting: 2,
        indexed: 1277,
        no_knowledge_base: 12,
        skipped: 2,
        failed: 2,
      },
    }),
  },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("link", { name: "지식베이스 없음 문서 12 건 보기" }),
    ).toBeTruthy();
  },
};

/** 재색인이 실패해 옛 색인을 그대로 둔 지식베이스. */
const KEPT = aKnowledgeBase({
  name: "개발 문서",
  current_index_version: anIndexVersion(2, { status: "current" }),
  reindex_needed: true,
  reindex_reasons: ["chunking_settings_changed"],
  last_reindex: aLastReindex({
    number: 3,
    outcome: "kept",
    failed_searchable: 5,
    top_failure_code: "embedding_unavailable",
  }),
});

/** 재색인이 실패해 옛 색인을 그대로 쓴다(보드 4c). 다시 색인해야 한다는 줄 대신 이 줄이 "재색인 시작" 단추를 가진다. */
export const ReindexKept: Story = {
  args: { knowledgeBases: [aKnowledgeBase(), KEPT] },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(
      canvas.getByText("개발 문서 재색인이 실패해 옛 색인을 그대로 씁니다"),
    ).toBeTruthy();
    await expect(canvas.getByRole("button", { name: "재색인 시작" })).toBeTruthy();
  },
};

/** 임베딩 모델을 바꾼 재색인이 실패해 검색되지 않는다(보드 4d). 백업 위험도 같은 위험이고, 같은 정도에서는 재색인 실패가 먼저라 위에 선다. */
export const ReindexKeptModelChanged: Story = {
  args: {
    dashboard: aDashboard({ backup: aBackupStatus([aBackupWarning()]) }),
    knowledgeBases: [{ ...KEPT, reindex_reasons: ["embedding_changed"] }],
    installation: anInstallation({ embedding_model: "intfloat/multilingual-e5-large" }),
  },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByText("개발 문서 재색인이 실패해 검색되지 않습니다"),
    ).toBeTruthy();
  },
};

/** 실패한 문서가 있는 집계. 숫자 카드의 "실패"도 같은 수다. */
function failingDashboard(failed: Parameters<typeof someFailedDocuments>[0]) {
  const documents = someFailedDocuments(failed);
  const counts = aDashboard().documents;
  const failing = documents.searchable + documents.not_searchable;
  return aDashboard({
    documents: { ...counts, total: counts.total - counts.failed + failing, failed: failing },
    failed_documents: documents,
  });
}

/** 조각 나누기를 바꾼 재색인 뒤의 실패(보드 8a). 일부는 앞서 만든 조각으로 계속 검색되고 일부는 검색되지 않는다. */
export const FailedDocuments: Story = {
  args: { dashboard: failingDashboard({}) },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("실패한 문서가 7건 있습니다")).toBeTruthy();
    await expect(canvas.getByRole("list", { name: "실패한 까닭" })).toBeTruthy();
    await expect(canvas.getByRole("link", { name: "문서 보기" })).toBeTruthy();
    await expect(canvas.getByRole("button", { name: "모두 다시 수집" })).toBeTruthy();
  },
};

/** 임베딩 모델을 바꾼 재색인 뒤의 실패(보드 8b). 모두 검색되지 않는다. */
export const FailedDocumentsModelChanged: Story = {
  args: {
    dashboard: failingDashboard({
      searchable: 0,
      not_searchable: 3,
      not_searchable_all_by_model: true,
      reasons: [{ error_code: "embedding_unavailable", documents: 3 }],
    }),
  },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByText(/임베딩 모델을 바꾼 재색인이라 옛 조각을 쓸 수 없습니다/),
    ).toBeTruthy();
  },
};

/** 까닭이 여섯 가지 이상이다. 수가 많은 다섯 줄 뒤에 나머지를 한 줄로 묶는다. */
export const FailedDocumentsManyReasons: Story = {
  args: {
    dashboard: failingDashboard({
      searchable: 3800,
      not_searchable: 1240,
      reasons: [
        { error_code: "embedding_unavailable", documents: 3120 },
        { error_code: "parse_failed", documents: 1002 },
        { error_code: "parse_timeout", documents: 511 },
        { error_code: "database_unavailable", documents: 263 },
        { error_code: "worker_lost", documents: 132 },
      ],
      other_reason_count: 3,
      other_document_count: 12,
    }),
  },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("그 밖의 까닭 3가지로 12건")).toBeTruthy();
  },
};

/** Qdrant에 닿지 못해 검색이 멈췄다(보드 dash). 채우는 것이 있어도 검색을 준비하는 줄은 숨는다. */
export const QdrantUnreachable: Story = {
  args: {
    dashboard: aDashboard({
      search_copy: aSearchCopy({
        status: "unreachable",
        knowledge_bases: somePreparingKnowledgeBases(),
      }),
    }),
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("Qdrant에 닿지 못해 검색이 멈췄습니다")).toBeTruthy();
    await expect(canvas.queryByText("검색을 준비하는 중입니다")).toBeNull();
    await expect(canvas.getByText("1건")).toBeTruthy();
  },
};

/** Qdrant의 디스크가 찼다(보드 dash-refused). */
export const QdrantNoSpace: Story = {
  args: { dashboard: aDashboard({ search_copy: aSearchCopy({ status: "no_space" }) }) },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("Qdrant가 새 조각을 받지 못하고 있습니다")).toBeTruthy();
    await expect(canvas.getByText(/Qdrant의 디스크에 남은 자리가 없습니다/)).toBeTruthy();
  },
};

/** 서버에 적은 비밀 키가 Qdrant와 다르다. */
export const QdrantBadKey: Story = {
  args: { dashboard: aDashboard({ search_copy: aSearchCopy({ status: "bad_key" }) }) },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByText("Qdrant가 비밀 키를 받지 않아 검색이 멈췄습니다"),
    ).toBeTruthy();
  },
};

/** 작업자에 적은 비밀 키만 다르다. 채우는 것이 있어도 검색을 준비하는 줄은 숨는다. */
export const QdrantWorkerBadKey: Story = {
  args: {
    dashboard: aDashboard({
      search_copy: aSearchCopy({
        status: "worker_bad_key",
        knowledge_bases: somePreparingKnowledgeBases(),
      }),
    }),
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(
      canvas.getByText("Qdrant가 작업자의 비밀 키를 받지 않아 새 문서가 검색에 반영되지 않습니다"),
    ).toBeTruthy();
    await expect(canvas.getByText(/작업자를 다시 띄우세요/)).toBeTruthy();
    await expect(canvas.queryByText("검색을 준비하는 중입니다")).toBeNull();
  },
};

/** 그 밖의 까닭으로 Qdrant가 요청을 거절했다. */
export const QdrantRejected: Story = {
  args: { dashboard: aDashboard({ search_copy: aSearchCopy({ status: "rejected" }) }) },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByText(/Qdrant 컨테이너의 로그에서 까닭을 확인하세요/),
    ).toBeTruthy();
  },
};

/** 검색 사본을 조각에서 다시 채우는 중이다(보드 dash-filling, 폭 375는 dash-m-filling). */
export const Preparing: Story = {
  args: {
    dashboard: aDashboard({
      search_copy: aSearchCopy({ knowledge_bases: somePreparingKnowledgeBases() }),
    }),
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("검색을 준비하는 중입니다")).toBeTruthy();
    const list = canvas.getByRole("list", { name: "지식베이스마다의 준비" });
    await expect(within(list).getAllByRole("listitem")).toHaveLength(3);
    const filling = within(list).getByRole("progressbar", { name: "전사 지식" });
    await expect(filling.getAttribute("aria-valuenow")).toBe("11200");
    await expect(filling.getAttribute("aria-valuemax")).toBe("18902");
    await expect(within(list).getByText("11,200 / 18,902 조각")).toBeTruthy();
    await expect(within(list).getByText("채우는 중")).toBeTruthy();
    await expect(within(list).getByText("검색됩니다")).toBeTruthy();
    await expect(within(list).getByText("기다리는 중")).toBeTruthy();
  },
};

/** 알림이 여럿이다(보드 dash-many). Qdrant의 위험, 실패한 문서, 옛 색인을 그대로 쓰는 재색인 순으로 선다. */
export const ManyAlerts: Story = {
  args: {
    dashboard: {
      ...failingDashboard({}),
      search_copy: aSearchCopy({
        status: "no_space",
        knowledge_bases: somePreparingKnowledgeBases(),
      }),
    },
    knowledgeBases: [aKnowledgeBase(), KEPT],
  },
  play: async ({ canvasElement }) => {
    const titles = within(canvasElement)
      .getAllByText(/^(위험|경고|알림):$/)
      .map((mark) => mark.parentElement?.textContent);
    await expect(titles).toEqual([
      "위험: Qdrant가 새 조각을 받지 못하고 있습니다",
      "경고: 실패한 문서가 7건 있습니다",
      "경고: 개발 문서 재색인이 실패해 옛 색인을 그대로 씁니다",
    ]);
  },
};

/**
 * eval-screen 의 보드 dash, dash-m. 다시 색인할 지식베이스의 줄은 그대로이고, 일정으로 돈 평가의 떨어짐이 한 줄 더 선다. 메뉴의
 * "검색 평가"에는 경고 세모가 붙는다.
 */
export const EvaluationDropped: Story = {
  parameters: { warning: true },
  args: {
    dashboard: aDashboard({ evaluation_attention: [aDropItem()] }),
    knowledgeBases: [
      aKnowledgeBase({ reindex_needed: true, reindex_reasons: ["tokenizer_changed"] }),
    ],
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("button", { name: "재색인 시작" })).toBeVisible();
    await expect(canvas.getByRole("link", { name: "결과 보기" })).toBeVisible();
    await expect(canvas.getByText("2건")).toBeVisible();
  },
};

/** 한 짝에 떨어짐과 실패가 함께 선 대시보드. */
export const EvaluationDroppedAndFailed: Story = {
  parameters: { warning: true },
  args: { dashboard: aDashboard({ evaluation_attention: [aFailureItem(), aDropItem()] }) },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole("link", { name: "자세히 보기" })).toBeVisible();
  },
};
