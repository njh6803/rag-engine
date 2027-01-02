// 평가 실행 하나의 화면 견본(보드 going, waiting, canceled, failed, run, run-miss, run-noeval, run-all, run-settings,
// judge-locked, judge-nokey, judge-confirm, judge-going, judge-failed, judge-skipped, judged, 그리고 그림이 없는 판정 대기,
// 멈춤, 취소됨). 틀(AdminFrame) 안에서 상태마다, 탭마다 그린다. 좁은 폭의 보드 run-m 은 사진 비교가 창 폭을 줄여 찍는다. 확인 창들도 여기서 그린다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, within } from "storybook/test";
import type { EvaluationCandidate, EvaluationRun } from "../../api/evaluations/runs";
import type { JudgeLock } from "../../format/evaluationJudgments";
import { NO_RUN_FILTER, type ResultTab } from "../../format/evaluationResultAddress";
import {
  aCandidate,
  aComparison,
  aDelta,
  aFinishedRun,
  aRun,
  aRunQuery,
  aRunSettings,
  atLocal,
} from "../../testing/evaluationRuns";
import { anEvaluationId } from "../../testing/ids";
import type { RunQuery } from "../../api/evaluations/runs";
import { AdminFrame } from "../templates/AdminFrame";
import { AccountMenu } from "./AccountMenu";
import { AdminNav } from "./AdminNav";
import { EvaluationBaselineDialog } from "./EvaluationBaselineDialog";
import { EvaluationCandidateDialog } from "./EvaluationCandidateDialog";
import { EvaluationCancelDialog } from "./EvaluationCancelDialog";
import { EvaluationJudgeDialog } from "./EvaluationJudgeDialog";
import { EvaluationRunView } from "./EvaluationRunView";

const account = (
  <AccountMenu
    name="ops-lead"
    tier="system_admin"
    pending={false}
    failed={false}
    onLogOut={fn(() => Promise.resolve())}
  />
);

function Scene({
  run,
  tab = "summary",
  queries = [],
  candidates: rows = [],
  menuOpen = false,
  lock = "not_allowed",
}: {
  readonly run: EvaluationRun;
  readonly tab?: ResultTab;
  readonly queries?: readonly RunQuery[];
  readonly candidates?: readonly EvaluationCandidate[];
  readonly menuOpen?: boolean;
  readonly lock?: JudgeLock;
}) {
  return (
    <AdminFrame nav={<AdminNav current="evaluations" />} account={account}>
      <EvaluationRunView
        run={run}
        now={new Date(2026, 11, 23, 10, 20)}
        onCancel={fn()}
        onRestart={fn()}
        onSetBaseline={fn()}
        onDelete={fn()}
        baselinePending={false}
        menuOpen={menuOpen}
        judgment={{ lock, cancelling: false, onJudge: fn(), onCancel: fn() }}
        result={{
          tab,
          filter: NO_RUN_FILTER,
          rows: {
            queries,
            reading: false,
            hasMore: false,
            loadingMore: false,
            moreFailure: null,
            onMore: fn(),
          },
          candidates: {
            candidates: rows,
            reading: false,
            hasMore: false,
            loadingMore: false,
            moreFailure: null,
            onMore: fn(),
            onAdd: fn(),
          },
          onTab: fn(),
        }}
      />
    </AdminFrame>
  );
}

const DOCUMENT_ONLY = {
  has_document_only_evidence: true,
  document_only_evidence_count: 21,
} as const;

/** 보드 run 의 실행. 기준 실행 뒤에 평가 세트가 수정됐다. */
const FINISHED = aFinishedRun({
  min_score_stage: true,
  ...DOCUMENT_ONLY,
  evaluation_set_changed: false,
  baseline_comparison: aComparison({
    stages: {
      vector: aDelta(0, 0),
      keyword: aDelta(-0.003, -0.002),
      fused: aDelta(0.007, 0.004),
      rerank: aDelta(0.013, 0.011),
      min_score: aDelta(0.01, 0.008),
    },
    evaluation_set_change: { since: "baseline", modified_at: atLocal(12, 9, 17, 32) },
  }),
});

/** 판정의 견본. 기준 실행 뒤에 평가 세트가 수정되지 않은 끝난 실행에 판정의 상태만 바꾼다. */
function judged(overrides: Partial<EvaluationRun["judgment"]>): EvaluationRun {
  return aFinishedRun({
    judgment: {
      status: "none",
      progress: { measured: 1140, total: 3060 },
      reason: null,
      failure_category: null,
      model: "claude-haiku",
      finished_at: atLocal(12, 21, 3, 55),
      relevant_rate: null,
      agreement_rate: null,
      candidate_count: null,
      ...overrides,
    },
  });
}

const MISSED: readonly RunQuery[] = [
  aRunQuery("해외 출장 숙박비 상한은 직급마다 얼마인가요?", {
    outcome: "missed",
    miss_cause: "lost_in_rerank",
    tags: ["출장비", "표"],
    first_ranks: { vector: 3, keyword: null, fused: 8, rerank: null },
  }),
  aRunQuery("퇴직연금 중도 인출 조건", {
    style: "keyword",
    outcome: "missed",
    miss_cause: "lost_in_rerank",
    tags: ["복리후생"],
    first_ranks: { vector: 5, keyword: 7, fused: 4, rerank: null },
  }),
  aRunQuery("하도급 대금 지급 기한", {
    style: "keyword",
    outcome: "missed",
    miss_cause: "not_in_candidates",
    tags: ["계약"],
    first_ranks: { vector: null, keyword: null, fused: null, rerank: null },
  }),
];

const UNEVALUABLE: readonly RunQuery[] = [
  aRunQuery("명예퇴직 신청 자격은 무엇인가요?", {
    outcome: "unevaluable",
    first_ranks: {},
    evidence: [
      {
        kind: "document",
        source: "nas-policies",
        key: "policies/퇴직/명예퇴직 안내.docx",
        passage: null,
        page: null,
        document_id: null,
        problem: "document_deleted",
      },
    ],
  }),
  aRunQuery("재택근무 장비 지원 금액", {
    style: "keyword",
    outcome: "unevaluable",
    first_ranks: {},
    evidence: [
      {
        kind: "passage",
        source: "nas-policies",
        key: "policies/복리후생/복리후생 안내.docx",
        passage: "장비 지원 금액은 50만 원이다",
        page: null,
        document_id: anEvaluationId("document", "복리후생"),
        problem: "passage_not_in_document",
      },
    ],
  }),
];

const FOUND = aRunQuery("연차는 입사 첫해에 며칠 생기나요?", { tags: ["휴가"] });
const ALL: readonly RunQuery[] = [FOUND, ...MISSED, ...UNEVALUABLE];

const meta = {
  title: "organisms/EvaluationRunView",
  parameters: { layout: "fullscreen" },
} satisfies Meta;

export default meta;
type Story = StoryObj<typeof meta>;

/** 도는 중이다(보드 going). */
export const Going: Story = {
  render: () => <Scene run={aRun("도는 것")} />,
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("progressbar", { name: "평가 진행" })).toBeTruthy();
    await expect(canvas.getByText("28분째")).toBeTruthy();
  },
};

/** 앞에서 하나가 돌고 있어 기다린다(보드 waiting). */
export const Waiting: Story = {
  render: () => (
    <Scene
      run={aRun(
        "대기",
        {
          status: "queued",
          started_at: null,
          settings: null,
          progress: { measured: 0, total: 120 },
          requested_at: atLocal(12, 23, 10, 5),
          queue: {
            waiting_ahead: 0,
            running: [
              {
                run_id: anEvaluationId("run", "앞"),
                kind: "evaluation",
                evaluation_set_name: "사내 규정 질의",
                knowledge_base_name: "전사 지식",
                progress: { measured: 124, total: 310 },
              },
            ],
          },
        },
        { set: "개발 문서 질의", knowledgeBase: "개발 문서" },
      )}
    />
  ),
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("앞의 평가가 끝나기를 기다립니다")).toBeTruthy();
  },
};

/** 취소했다(보드 canceled). */
export const Canceled: Story = {
  render: () => (
    <Scene
      run={aRun("취소", {
        status: "cancelled",
        progress: { measured: 88, total: 310 },
        requested_at: atLocal(12, 17, 15, 40),
        finished_at: atLocal(12, 17, 15, 52),
        cancelled_at: atLocal(12, 17, 15, 52),
        cancelled_by: { kind: "account", name: "ops-lead" },
      })}
    />
  ),
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("button", { name: "같은 조건으로 다시 시작" }),
    ).toBeTruthy();
  },
};

/** 색인이 바뀌어 멈췄다(보드 failed). */
export const Failed: Story = {
  render: () => (
    <Scene
      run={aRun(
        "실패",
        {
          status: "failed",
          failure_code: "index_version_changed",
          changed_index_version_number: 2,
          settings: { ...aRunSettings(), index_version_number: 1 },
          progress: { measured: 40, total: 120 },
          requested_at: atLocal(12, 15, 14, 2),
          finished_at: atLocal(12, 15, 14, 30),
        },
        { set: "개발 문서 질의", knowledgeBase: "개발 문서" },
      )}
    />
  ),
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole("alert")).toBeTruthy();
  },
};

/** 끝났다. 요약 탭이다(보드 run). */
export const Finished: Story = {
  render: () => <Scene run={FINISHED} />,
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("table", { name: "단계마다의 지표" })).toBeTruthy();
    await expect(canvas.getByText("문서만 적은 기대 근거가 섞여 있습니다")).toBeTruthy();
  },
};

/** 놓친 질의 탭이다(보드 run-miss). */
export const Missed: Story = {
  render: () => <Scene run={FINISHED} tab="miss" queries={MISSED} />,
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole("table", { name: "놓친 질의" })).toBeTruthy();
  },
};

/** 평가할 수 없음 탭이다(보드 run-noeval). */
export const Unevaluable: Story = {
  render: () => <Scene run={FINISHED} tab="unevaluable" queries={UNEVALUABLE} />,
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("table", { name: "평가할 수 없는 질의" }),
    ).toBeTruthy();
  },
};

/** 모든 질의 탭이다(보드 run-all). */
export const AllQueriesTab: Story = {
  render: () => <Scene run={FINISHED} tab="all" queries={ALL} />,
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole("table", { name: "모든 질의" })).toBeTruthy();
  },
};

/** 그때의 설정 탭이다(보드 run-settings). */
export const Settings: Story = {
  render: () => <Scene run={FINISHED} tab="settings" />,
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByLabelText("지식베이스")).toBeTruthy();
  },
};

/** 리랭크를 재지 않았고 기준이 없다. 머리의 ⋯ 메뉴를 열었다. */
export const WithoutRerankMenu: Story = {
  render: () => <Scene run={aFinishedRun({ rerank: false, baseline_comparison: null })} menuOpen />,
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole("menu")).toBeTruthy();
  },
};

/** 기준 실행을 바꾸기 전에 되묻는 창. */
export const ChangeBaseline: Story = {
  render: () => (
    <EvaluationBaselineDialog
      from={atLocal(12, 2, 14, 10)}
      to={atLocal(12, 21, 3, 0)}
      pending={false}
      failure={null}
      onConfirm={fn()}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("dialog", { name: "기준 실행 바꾸기" }),
    ).toBeTruthy();
  },
};

/** 취소 확인 창. */
export const Cancel: Story = {
  render: () => (
    <EvaluationCancelDialog
      measured={124}
      total={310}
      pending={false}
      failure={null}
      onConfirm={fn()}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole("dialog", { name: "평가 취소" })).toBeTruthy();
  },
};

/** 허용하지 않은 지식베이스라 판정 단추가 잠겼다(보드 judge-locked). */
export const JudgeLocked: Story = {
  render: () => <Scene run={judged({ model: null, finished_at: null })} />,
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("button", { name: "LLM으로 판정하기" }),
    ).toBeDisabled();
  },
};

/** 판정기가 없는 설치다(보드 judge-nokey). */
export const JudgeNoKey: Story = {
  render: () => <Scene run={judged({ model: null, finished_at: null })} lock="not_configured" />,
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByText("이 설치에는 판정기가 설정되지 않았습니다"),
    ).toBeVisible();
  },
};

/** 판정을 걸기 전의 확인 창(보드 judge-confirm). */
export const JudgeConfirm: Story = {
  render: () => (
    <EvaluationJudgeDialog
      stage="리랭크 뒤"
      measuredQueries={306}
      knowledgeBaseName="전사 지식"
      pending={false}
      failure={null}
      onConfirm={fn()}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("dialog", { name: "LLM으로 관련성을 판정합니다" }),
    ).toBeTruthy();
  },
};

/** 판정이 돌고 있다(보드 judge-going). */
export const JudgeGoing: Story = {
  render: () => <Scene run={judged({ status: "running", finished_at: null })} lock={null} />,
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("progressbar", { name: "판정 진행" }),
    ).toBeTruthy();
  },
};

/** 판정이 대기 중이다. 그림이 없어 명세의 문장이다. */
export const JudgeQueued: Story = {
  render: () => <Scene run={judged({ status: "queued", finished_at: null })} lock={null} />,
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole("button", { name: "판정 취소" })).toBeTruthy();
  },
};

/** LLM이 거절해 판정이 실패했다(보드 judge-failed). */
export const JudgeFailed: Story = {
  render: () => (
    <Scene
      run={judged({
        status: "failed",
        reason: "judge_rejected",
        failure_category: "usage_limit",
      })}
      lock={null}
    />
  ),
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole("alert")).toBeVisible();
  },
};

/** 허용이 꺼져 있어 건너뛰었다(보드 judge-skipped). */
export const JudgeSkipped: Story = {
  render: () => (
    <Scene run={judged({ status: "skipped", reason: "llm_export_not_allowed", model: null })} />
  ),
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("LLM 판정을 건너뛰었습니다")).toBeVisible();
  },
};

/** 도는 동안 허용이 꺼져 멈췄다. 그림이 없어 명세의 문장이다. */
export const JudgeStopped: Story = {
  render: () => <Scene run={judged({ status: "stopped" })} />,
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("판정 멈춤")).toBeVisible();
  },
};

/** 취소했다. 그림이 없어 명세의 문장이다. */
export const JudgeCancelled: Story = {
  render: () => <Scene run={judged({ status: "cancelled" })} lock={null} />,
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("button", { name: "다시 판정하기" }),
    ).toBeEnabled();
  },
};

/** 판정이 끝나 참고 숫자 둘이 붙었다(보드 judged). */
export const Judged: Story = {
  render: () => (
    <Scene
      run={judged({
        status: "completed",
        progress: { measured: 3060, total: 3060 },
        relevant_rate: 0.194,
        agreement_rate: 0.948,
        candidate_count: 268,
      })}
      lock={null}
    />
  ),
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("region", { name: "LLM 관련성 판정" }),
    ).toBeVisible();
  },
};

/** 보드 cands 의 후보 셋과, 이미 추가한 줄 하나, 문서를 완전히 지워 글이 빈 줄 하나. */
const CANDIDATES: readonly EvaluationCandidate[] = [
  aCandidate("해외 출장 숙박비 상한은 직급마다 얼마인가요?", {
    tags: ["출장비", "표"],
    rank: 1,
    document_name: "2025 출장비 정산 사례.xlsx",
    section: ["해외", "표"],
    text: "출장지 | 숙박비 | 처리 도쿄 | 210,000원 | 승인 싱가포르 | 265,000원 | 상한 초과로 반려",
  }),
  aCandidate("경조금 지급 기준", {
    style: "keyword",
    text: "본인 결혼은 500,000원, 자녀 결혼은 300,000원을 지급합니다. 사유가 생긴 날부터 30일 안에 신청합니다.",
  }),
  aCandidate("병가를 쓰려면 진단서가 필요한가요?", {
    rank: 3,
    section: ["4. 휴가", "병가"],
    text: "사흘 넘게 쉬는 병가는 진단서를 붙여 신청합니다. 사흘까지는 진료 확인서로 대신할 수 있습니다.",
    added: { at: atLocal(12, 23, 10, 12), by: { kind: "account", name: "ops-lead" } },
  }),
  aCandidate("퇴직연금 중도 인출 조건", {
    style: "keyword",
    rank: 6,
    document_name: "퇴직연금 안내.pdf",
    document_id: null,
    section: null,
    text: null,
  }),
];

/** 판정이 끝난 실행의 "빠진 정답 후보" 탭(보드 cands). */
export const CandidatesTab: Story = {
  render: () => (
    <Scene
      run={judged({ status: "completed", candidate_count: 268 })}
      tab="candidates"
      candidates={CANDIDATES}
      lock={null}
    />
  ),
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("region", { name: "빠진 정답 후보" }),
    ).toBeVisible();
    await expect(within(canvasElement).getByText("추가함")).toBeVisible();
  },
};

/** 후보를 기대 근거에 추가하는 창(보드 cand-add). */
export const CandidateAdd: Story = {
  render: () => (
    <EvaluationCandidateDialog
      candidate={aCandidate("경조금 지급 기준", {
        style: "keyword",
        text: "본인 결혼은 500,000원, 자녀 결혼은 300,000원을 지급합니다. 사유가 생긴 날부터 30일 안에 신청합니다.",
      })}
      setId={anEvaluationId("set", "사내 규정 질의")}
      setName="사내 규정 질의"
      pending={false}
      failure={null}
      onConfirm={fn()}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("dialog", { name: "기대 근거에 추가" }),
    ).toBeTruthy();
  },
};
