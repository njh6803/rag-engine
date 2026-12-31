// 질의 하나의 화면 견본(보드 miss, miss-piece, miss-side, miss-m, miss-m-piece). 틀(AdminFrame) 안에서 보기마다 그린다. 좁은
// 폭의 보드는 사진 비교가 창 폭을 줄여 찍고, 그 폭에는 "목록 옆" 보기가 없어 화면처럼 단계별로 보인다. 글이 없는 조각의 줄
// (문서가 완전히 삭제된 것)도 여기서 그린다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, userEvent, within } from "storybook/test";
import type { RunHit, RunQueryDetail } from "../../api/evaluations/runs";
import { aFinishedRun, aRunHit, aRunQuery, aRunQueryDetail } from "../../testing/evaluationRuns";
import { anEvaluationId } from "../../testing/ids";
import { useWideScreen } from "../../hooks/useWideScreen";
import { AdminFrame } from "../templates/AdminFrame";
import { AccountMenu } from "./AccountMenu";
import { AdminNav } from "./AdminNav";
import type { QueryNav } from "./EvaluationQueryParts";
import { EvaluationQuerySide } from "./EvaluationQuerySide";
import { EvaluationQueryView } from "./EvaluationQueryView";

const account = (
  <AccountMenu
    name="ops-lead"
    tier="system_admin"
    pending={false}
    failed={false}
    onLogOut={fn(() => Promise.resolve())}
  />
);

const RUN = aFinishedRun();

type Stage = "vector" | "keyword" | "fused" | "rerank";

/** 순위를 정한 조각. 점수는 그림의 값에 가깝게 단계마다의 크기로 짓는다. */
function hit(
  name: string,
  section: readonly string[],
  ranks: Partial<Record<Stage, number>>,
  overrides: Partial<RunHit> = {},
): RunHit {
  const score = (stage: Stage, rank: number): number => {
    if (stage === "keyword") {
      return 19 - rank * 0.83;
    }
    return stage === "fused" ? 0.033 - rank * 0.0004 : 0.9 - rank * 0.011;
  };
  const stages = Object.fromEntries(
    (["vector", "keyword", "fused", "rerank"] as const).flatMap((stage) => {
      const rank = ranks[stage];
      return rank === undefined ? [] : [[stage, { rank, score: score(stage, rank) }]];
    }),
  );
  return aRunHit(name, {
    document_name: name,
    section: [...section],
    text: `${name}의 조각입니다. 국내 출장 숙박비는 1박을 기준으로 실비로 정산하고, 직급별 상한은 별표 1에 따른다.`,
    stages,
    ...overrides,
  });
}

const EVIDENCE = hit(
  "2026 출장 규정.docx",
  ["제4장 해외 출장", "제17조 숙박비"],
  { vector: 3, fused: 8, rerank: 14 },
  {
    text: "해외 출장 숙박비는 별표 2의 직급별 상한 안에서 실비로 정산한다. 상한을 넘겨야 할 때는 출발 전에 소속 부서장의 승인을 받는다.",
    matched_evidence: [0],
  },
);

const HITS: readonly RunHit[] = [
  EVIDENCE,
  hit("2026 출장 규정.docx", ["제3장 국내 출장", "제11조 숙박비"], {
    vector: 1,
    keyword: 2,
    fused: 1,
    rerank: 1,
  }),
  hit("복리후생 안내.docx", ["출장 지원", "숙소 예약"], {
    vector: 4,
    keyword: 1,
    fused: 2,
    rerank: 4,
  }),
  hit("신규 입사자 안내.hwpx", ["3. 비용 정산", "출장비"], {
    vector: 6,
    keyword: 3,
    fused: 4,
    rerank: 3,
  }),
  hit("2025 출장비 정산 사례.xlsx", ["해외", "표"], {
    vector: 2,
    keyword: 6,
    fused: 3,
    rerank: 2,
  }),
  hit("2026 취업 규칙.pdf", ["제5장 근무", "제31조 출장"], {
    vector: 5,
    keyword: 7,
    fused: 5,
    rerank: 5,
  }),
  hit("보안 서약서.pdf", ["4. 해외 반출"], { keyword: 8 }),
];

/** 문서가 완전히 삭제되어 글과 절 경로가 빈 조각. */
const ERASED: readonly RunHit[] = [
  EVIDENCE,
  hit(
    "삭제된 출장 사례.docx",
    [],
    { vector: 1, keyword: 1, fused: 1, rerank: 1 },
    { text: null, section: null, document_id: null },
  ),
];

const MISSED: RunQueryDetail = aRunQueryDetail("해외 출장 숙박비 상한은 직급마다 얼마인가요?", {
  outcome: "missed",
  miss_cause: "lost_in_rerank",
  tags: ["출장비", "표"],
  first_ranks: { vector: 3, keyword: null, fused: 8, rerank: null },
  evidence: [
    {
      kind: "passage",
      source: "nas-policies",
      key: "policies/출장/2026 출장 규정.docx",
      passage: "해외 출장 숙박비는 별표 2의 직급별 상한 안에서 실비로 정산한다",
      page: null,
      document_id: anEvaluationId("document", "2026 출장 규정"),
      problem: null,
    },
  ],
  hits: [...HITS],
});

const NAV: QueryNav = {
  tab: "miss",
  listHref: "#",
  position: 0,
  total: 17,
  prevHref: null,
  nextHref: "#",
};

const LIST = [
  MISSED,
  aRunQuery("퇴직연금 중도 인출 조건", {
    style: "keyword",
    tags: ["복리후생"],
    outcome: "missed",
    miss_cause: "lost_in_rerank",
  }),
  aRunQuery("하도급 대금 지급 기한", {
    style: "keyword",
    tags: ["계약"],
    outcome: "missed",
    miss_cause: "not_in_candidates",
  }),
].map((query) => ({ query, href: "#" }));

function Scene({
  view,
  query = MISSED,
}: {
  readonly view: "stage" | "piece" | "side";
  readonly query?: RunQueryDetail;
}) {
  const wide = useWideScreen();
  return (
    <AdminFrame nav={<AdminNav current="evaluations" />} account={account}>
      {view === "side" && wide ? (
        <EvaluationQuerySide
          run={RUN}
          query={query}
          nav={{ ...NAV, total: LIST.length }}
          list={LIST}
          view="side"
          onView={fn()}
        />
      ) : (
        <EvaluationQueryView
          run={RUN}
          query={query}
          nav={NAV}
          view={view === "side" ? "stage" : view}
          wide={wide}
          onView={fn()}
        />
      )}
    </AdminFrame>
  );
}

const meta = {
  title: "organisms/EvaluationQuery",
  component: Scene,
  parameters: { layout: "fullscreen" },
} satisfies Meta<typeof Scene>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 단계별 보기(보드 miss, miss-m). */
export const Stage: Story = {
  args: { view: "stage" },
  play: async ({ canvasElement }) => {
    const heading = await within(canvasElement).findByRole("heading", { level: 1 });
    await expect(heading.textContent).toBe(MISSED.query);
  },
};

/** 조각별 보기(보드 miss-piece, miss-m-piece). */
export const Piece: Story = {
  args: { view: "piece" },
};

/** 목록 옆 보기(보드 miss-side). 좁은 폭에서는 단계별이다. */
export const Side: Story = {
  args: { view: "side" },
};

/** 문서가 완전히 삭제되어 글이 없는 조각의 줄. */
export const NoText: Story = {
  args: { view: "piece", query: aRunQueryDetail(MISSED.query, { ...MISSED, hits: [...ERASED] }) },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    // 좁은 폭의 카드는 기대 근거가 든 조각만 펼친 채 연다.
    const closed = canvas.queryByRole("button", { name: "삭제된 출장 사례.docx의 글 보기" });
    if (closed !== null) {
      await userEvent.click(closed);
    }
    await expect(canvas.getByText("문서가 완전히 삭제되어 조각의 글이 없습니다")).toBeVisible();
  },
};

/** 저장된 조각이 없는 질의. */
export const NoHits: Story = {
  args: { view: "stage", query: aRunQueryDetail(MISSED.query, { ...MISSED, hits: [] }) },
};
