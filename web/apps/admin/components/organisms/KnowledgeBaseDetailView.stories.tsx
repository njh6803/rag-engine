// 지식베이스 하나 화면의 견본(보드 kb-page, kb-reindex, kb-default, kb-chunk-edit, kb-rejected, kb-m, eval-screen 의 kb-export).
// 틀(AdminFrame) 안에서 그린다. 경로 줄, 제목과 UUID, 색인, 든 그룹, 설정, 설치가 정하는 것, 삭제가 위에서 아래로 한 열로 서므로 좁은
// 폭(사진 비교의 폭 320)도 같은 구조다. 처음 모습, 기본 지식베이스, 재색인이 필요한 경우(청킹을 바꿈, 임베딩 모델이 바뀜), 재색인이
// 도는 경우, 시작 요청의 실패, 든 그룹이 없는 경우, LLM 으로 내보내기를 허용한 경우, 설정을 고치는 경우(청킹을 바꾼 상태, 저장이 거절된
// 상태, 저장하는 중), 리랭커 서버가 없는 설치(리랭커가 꺼진 경우, 켜진 채 기억된 경우, 최소 점수 기본값이 남은 경우), 없는 UUID 의
// 안내다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, within } from "storybook/test";
import { failureOf } from "../../api/failure";
import type { KnowledgeBaseDetail } from "../../api/knowledgeBases";
import { MIN_SCORE_NEEDS_RERANKER, settingsFormOf } from "../../format/knowledgeBases";
import {
  aKnowledgeBaseDetail,
  aKnowledgeBaseGroup,
  anInstallation,
  anInstallationWithoutReranker,
} from "../../testing/knowledgeBases";
import { aLastReindex, anIndexVersion } from "../../testing/reindexHistory";
import { AdminFrame } from "../templates/AdminFrame";
import { AccountMenu } from "./AccountMenu";
import { AdminNav } from "./AdminNav";
import { KnowledgeBaseDetailView, type SettingsEditing } from "./KnowledgeBaseDetailView";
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

// 설치가 고르게 하는 전략(구조 우선)으로 현재 버전과 설정의 청킹을 맞춘다. 재색인이 필요 없는 지식베이스다.
const CHUNKING = { strategy: "structure_first", max_tokens: 512, overlap_tokens: 64 };
const FILLED_BASE = aKnowledgeBaseDetail("설비 지식베이스", {
  description: "설비 매뉴얼과 점검 기록",
  document_count: 360,
  chunk_count: 5670,
  groups: GROUPS,
});
const FILLED: KnowledgeBaseDetail = {
  ...FILLED_BASE,
  current_index_version:
    FILLED_BASE.current_index_version === null
      ? null
      : { ...FILLED_BASE.current_index_version, chunking: CHUNKING },
  settings: { ...FILLED_BASE.settings, chunking: CHUNKING },
};

/** 설정 절의 칸과 저장 요청의 상태. 처음 값은 읽은 값 그대로이고 고친 칸이 없다. */
function editing(
  knowledgeBase: KnowledgeBaseDetail,
  overrides: Partial<SettingsEditing> = {},
): SettingsEditing {
  return {
    form: settingsFormOf(knowledgeBase),
    edited: false,
    issues: {},
    pending: false,
    failure: null,
    onChange: fn(),
    onSave: fn(),
    onRevert: fn(),
    ...overrides,
  };
}

/** 지식베이스와 그 지식베이스에서 읽은 값으로 선 설정 칸을 한 쌍으로 준다. */
function shown(knowledgeBase: KnowledgeBaseDetail, overrides: Partial<SettingsEditing> = {}) {
  return { knowledgeBase, settings: editing(knowledgeBase, overrides) };
}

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
    ...shown(FILLED),
    reindexPending: false,
    reindexFailure: null,
    onStartReindex: fn(),
    onAddGroups: fn(),
    onRemoveGroup: fn(),
    onDelete: fn(),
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
    // 든 그룹마다 "빼기" 단추가 있다.
    await expect(canvas.getByRole("button", { name: "설비 매뉴얼 그룹 빼기" })).toBeTruthy();
    await expect(canvas.getByRole("button", { name: "점검 기록 그룹 빼기" })).toBeTruthy();
    await expect(canvas.queryByText("다시 색인해야 합니다")).toBeNull();
    // LLM 으로 내보내기 허용은 꺼진 채 시작한다.
    await expect(canvas.getByRole("switch", { name: "LLM으로 내보내기 허용" })).not.toBeChecked();
    // 고친 칸이 없으면 저장과 되돌리기를 누를 수 없다.
    await expect(canvas.getByRole("button", { name: "저장" }).hasAttribute("disabled")).toBe(true);
    await expect(canvas.getByRole("button", { name: "되돌리기" }).hasAttribute("disabled")).toBe(
      true,
    );
  },
};

/** 기본 지식베이스. 이름 옆에 "기본" 표지가 서고, 삭제 단추는 눌리지 않고 까닭이 선다. */
export const DefaultKnowledgeBase: Story = {
  args: shown(
    aKnowledgeBaseDetail("default", {
      groups: [aKnowledgeBaseGroup("기본", { is_default: true, document_count: 1284 })],
    }),
  ),
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getAllByText("기본").length).toBeGreaterThan(0);
    await expect(
      canvas.getByRole("button", { name: "지식베이스 삭제" }).hasAttribute("disabled"),
    ).toBe(true);
    await expect(canvas.getByText(/기본 지식베이스는 삭제할 수 없습니다/u)).toBeTruthy();
  },
};

/** LLM 으로 내보내기를 허용한 지식베이스(보드 kb-export). 켜져 있어도 재색인 경고나 다른 알림은 서지 않는다. */
export const LlmExportAllowed: Story = {
  args: shown({ ...FILLED, llm_export_allowed: true }),
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("switch", { name: "LLM으로 내보내기 허용" })).toBeChecked();
    await expect(canvas.getByText(/설치 밖의 LLM으로 보낼 수 있습니다/u)).toBeTruthy();
    await expect(canvas.queryByText("다시 색인해야 합니다")).toBeNull();
  },
};

const CHUNKING_CHANGED = {
  ...FILLED,
  reindex_needed: true,
  reindex_reasons: ["chunking_settings_changed" as const],
  settings: {
    ...FILLED.settings,
    chunking: { strategy: "structure_first", max_tokens: 768, overlap_tokens: 96 },
  },
};

/** 청킹 설정을 바꿨다. 경고에 바뀐 값이 괄호로 붙고, 재색인하는 동안 검색이 지금의 색인 버전으로 답한다는 말이 이어진다. */
export const ChunkingChanged: Story = {
  args: shown(CHUNKING_CHANGED),
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("다시 색인해야 합니다")).toBeTruthy();
    await expect(canvas.getByRole("button", { name: "재색인 시작" })).toBeTruthy();
  },
};

/** 설치의 임베딩 모델이 바뀌었다. 검색이 오류로 답할 수 있다는 경고가 선다. */
export const EmbeddingChanged: Story = {
  args: shown({
    ...FILLED,
    reindex_needed: true,
    reindex_reasons: ["embedding_changed"],
  }),
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByText(
        "설치의 임베딩 모델이 바뀌었습니다. 재색인이 끝날 때까지 이 지식베이스의 검색이 오류로 답할 수 있습니다.",
      ),
    ).toBeTruthy();
  },
};

const CHUNKER_CHANGED = {
  ...FILLED,
  reindex_needed: true,
  reindex_reasons: ["chunker_changed" as const],
};

/** 재색인 시작 요청이 가는 중이다. 단추가 막혀 있다. */
export const ReindexStarting: Story = {
  args: { ...shown(CHUNKER_CHANGED), reindexPending: true },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("button", { name: "재색인 시작" }).hasAttribute("disabled"),
    ).toBe(true);
  },
};

/** 재색인이 돈다. 경고 대신 진행 줄이 서고 단추는 없다. */
export const Reindexing: Story = {
  args: shown({
    ...CHUNKER_CHANGED,
    building: {
      index_version_id: "0190f2c1-0000-7000-8000-0000000000d4",
      number: 4,
      total: 360,
      pending: 180,
      indexed: 176,
      failed: 4,
    },
  }),
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("다시 색인하는 중입니다")).toBeTruthy();
    await expect(canvas.queryByRole("button", { name: "재색인 시작" })).toBeNull();
  },
};

/** 시작을 눌렀더니 다른 운영자가 먼저 시작했다는 거절(409)이다. 알림이 색인 절 위에 선다. */
export const ReindexRejected: Story = {
  args: {
    ...shown(CHUNKER_CHANGED),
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
  args: shown(
    aKnowledgeBaseDetail("보관 지식베이스", {
      groups: [],
      document_count: 0,
      chunk_count: 0,
      current_index_version: null,
      index_versions: [],
      reindex_needed: true,
      reindex_reasons: ["no_current_version"],
    }),
  ),
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("든 그룹이 없습니다.")).toBeTruthy();
  },
};

/** 청킹을 고치는 중이다(화면 20). 조각 최대 크기를 바꿨고, 저장하면 재색인 필요가 뜬다는 알림이 선다. 저장과 되돌리기를 누를 수 있다. */
export const EditingChunking: Story = {
  args: shown(FILLED, {
    form: { ...settingsFormOf(FILLED), maxTokens: "768" },
    edited: true,
  }),
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("저장하면 재색인 필요가 뜹니다")).toBeTruthy();
    await expect(canvas.getByRole("button", { name: "저장" }).hasAttribute("disabled")).toBe(false);
    await expect(canvas.getByRole("button", { name: "되돌리기" }).hasAttribute("disabled")).toBe(
      false,
    );
  },
};

const WITH_MIN_SCORE = {
  ...FILLED,
  settings: { ...FILLED.settings, min_score: 0.3 },
};

/**
 * 저장이 거절됐다(화면 21). 최소 점수 기본값이 있는 채 리랭커를 껐다. 알림이 설정 절 위에 서고, 문장은 스위치 아래에 서며,
 * 최소 점수 칸에 위험 테두리가 선다.
 */
export const SettingsRejected: Story = {
  args: shown(WITH_MIN_SCORE, {
    form: { ...settingsFormOf(WITH_MIN_SCORE), rerankerEnabled: false },
    edited: true,
    issues: { reranker: MIN_SCORE_NEEDS_RERANKER },
    failure: failureOf(422, {
      ...PROBLEM,
      status: 422,
      code: "min_score_requires_reranker",
    }),
  }),
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("저장하지 못했습니다")).toBeTruthy();
    await expect(canvas.getByText(MIN_SCORE_NEEDS_RERANKER)).toBeTruthy();
    await expect(
      canvas.getByRole("textbox", { name: /^최소 점수 기본값/u }).getAttribute("aria-invalid"),
    ).toBe("true");
  },
};

/** 저장 요청이 가는 중이다. 칸이 막히고 저장 단추가 진행 중으로 선다. */
export const SettingsSaving: Story = {
  args: shown(FILLED, {
    form: { ...settingsFormOf(FILLED), name: "설비 통합 지식베이스" },
    edited: true,
    pending: true,
  }),
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("textbox", { name: "이름" }).hasAttribute("disabled")).toBe(true);
    await expect(canvas.getByRole("button", { name: "되돌리기" }).hasAttribute("disabled")).toBe(
      true,
    );
  },
};

/** 리랭커 서버가 없는 설치에서 리랭커 사용이 꺼진 지식베이스. 스위치가 꺼진 채 눌리지 않고 그 사실이 선다. */
export const NoRerankerInstalled: Story = {
  args: shown({
    ...FILLED,
    installation: anInstallationWithoutReranker(),
    settings: { ...FILLED.settings, reranker_enabled: false, reranker_model: null },
  }),
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("switch", { name: "리랭커 사용" }).hasAttribute("disabled")).toBe(
      true,
    );
    // 설정 절과 설치가 정하는 것 절에 같은 문장이 선다.
    await expect(canvas.getAllByText("설치에 리랭커 서버가 없습니다.")).toHaveLength(2);
  },
};

/** 리랭커 서버가 없는 설치에서 리랭커 사용이 켜진 채 기억된 지식베이스. 스위치가 켜진 모양이고 끌 수만 있다. */
export const NoRerankerButRememberedOn: Story = {
  args: shown({
    ...FILLED,
    installation: anInstallationWithoutReranker(),
  }),
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const toggle = canvas.getByRole("switch", { name: "리랭커 사용" });
    await expect(toggle.hasAttribute("disabled")).toBe(false);
    await expect(
      canvas.getByText(
        "설치에 리랭커 서버가 없어 지금은 리랭커 없이 검색합니다. 리랭커 서버를 다시 띄우면 이 설정대로 쓰입니다.",
      ),
    ).toBeTruthy();
  },
};

/** 리랭커 서버가 없는 설치에 최소 점수 기본값이 남았다. 칸은 비울 수만 있고 아래에 검색이 멈춘 이유가 위험색으로 선다. */
export const NoRerankerMinScoreLeft: Story = {
  args: shown({
    ...WITH_MIN_SCORE,
    installation: anInstallationWithoutReranker(),
    search_blocked: true,
  }),
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(
      canvas.getByText(
        "설치에 리랭커 서버가 없어 이 값 때문에 검색이 멈춰 있습니다. 비우면 검색이 돌아옵니다.",
      ),
    ).toBeTruthy();
    await expect(
      canvas.getByRole("textbox", { name: /^최소 점수 기본값/u }).getAttribute("aria-invalid"),
    ).toBe("true");
  },
};

/** 첫 색인. 재색인 기록 칸이 비어 있다. */
const FIRST_INDEX = anIndexVersion(1, {
  reindex_reasons: null,
  changed_chunking: null,
  finished_at: null,
  outcome: null,
  failed_searchable: null,
  failed_missing: null,
});

/** 마지막 재색인이 모두 성공했고 지난 기록이 둘이다(보드 9b `kb-ok`). 기록 상자는 접힌 채다. */
export const LastReindexSucceeded: Story = {
  args: shown({
    ...FILLED,
    last_reindex: aLastReindex({ number: 3 }),
    index_versions: [anIndexVersion(3, { status: "current" }), anIndexVersion(2), FIRST_INDEX],
  }),
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("마지막 재색인")).toBeTruthy();
    await expect(canvas.getByText("모두 성공")).toBeTruthy();
    const toggle = canvas.getByRole("button", { name: /^재색인 기록/u });
    await expect(toggle.getAttribute("aria-expanded")).toBe("false");
    await expect(toggle.textContent).toContain("2건");
    await expect(canvas.queryByRole("table", { name: "재색인 기록" })).toBeNull();
  },
};

/** 기록을 펼쳤고, 마지막 재색인은 검색되는 실패와 빠진 실패가 섞였다. */
export const ReindexHistoryMixed: Story = {
  args: {
    ...shown({
      ...FILLED,
      last_reindex: aLastReindex({
        number: 3,
        failed_searchable: 3,
        failed_missing: 2,
        top_failure_code: "embedding_rejected",
      }),
      index_versions: [
        anIndexVersion(3, {
          status: "current",
          failed_searchable: 3,
          failed_missing: 2,
          top_failure_code: "embedding_rejected",
        }),
        anIndexVersion(2),
        FIRST_INDEX,
      ],
    }),
    historyInitiallyOpen: true,
  },
  play: async ({ canvasElement }) => {
    const table = within(within(canvasElement).getByRole("table", { name: "재색인 기록" }));
    await expect(
      table.getByText("5건 실패(3건은 옛 설정의 조각으로 검색됨, 2건은 검색에서 빠짐)"),
    ).toBeTruthy();
    await expect(
      within(canvasElement).getByText(
        "결과는 재색인이 끝난 때의 것입니다. 그 뒤에 문서를 다시 수집해도 바뀌지 않습니다.",
      ),
    ).toBeTruthy();
  },
};

/** 까닭 여섯과 "직접 시작함", 결과의 남은 글을 모두 세운 기록. */
export const ReindexHistoryReasons: Story = {
  args: {
    ...shown({
      ...FILLED,
      last_reindex: aLastReindex({ number: 8, outcome: "kept", failed_searchable: 4 }),
      index_versions: [
        anIndexVersion(8, {
          reindex_reasons: ["embedding_changed"],
          changed_chunking: [],
          outcome: "kept",
          failed_searchable: 4,
        }),
        anIndexVersion(7, {
          reindex_reasons: ["chunking_settings_changed"],
          changed_chunking: ["strategy", "max_tokens", "overlap_tokens"],
          failed_searchable: 5,
        }),
        anIndexVersion(6, {
          reindex_reasons: ["chunker_changed", "tokenizer_changed"],
          changed_chunking: [],
          failed_missing: 3,
        }),
        anIndexVersion(5, { reindex_reasons: ["schema_changed"], changed_chunking: [] }),
        anIndexVersion(4, { reindex_reasons: ["no_current_version"], changed_chunking: [] }),
        anIndexVersion(3, { reindex_reasons: [], changed_chunking: [] }),
        FIRST_INDEX,
      ],
    }),
    historyInitiallyOpen: true,
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("바꾸지 못함")).toBeTruthy();
    const table = within(canvas.getByRole("table", { name: "재색인 기록" }));
    for (const text of [
      "실패, 옛 색인을 그대로 둠",
      "5건 실패, 옛 설정의 조각으로 검색됨",
      "3건 실패, 검색에서 빠짐",
      "청킹 전략을 바꿈, 조각 최대 크기를 바꿈, 겹침을 바꿈",
      "새 릴리스가 조각 나누기를 바꿈, 새 릴리스가 낱말 분석기를 바꿈",
      "새 릴리스가 색인 형식을 바꿈",
      "색인 버전이 없었음",
      "직접 시작함",
      "임베딩 모델을 바꿈",
    ]) {
      await expect(table.getByText(text)).toBeTruthy();
    }
  },
};

/** 재색인한 적이 없다. 칸은 "없음"이고 기록 상자가 없다. */
export const NeverReindexed: Story = {
  args: shown({ ...FILLED, last_reindex: null, index_versions: [FIRST_INDEX] }),
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("없음")).toBeTruthy();
    await expect(canvas.queryByRole("button", { name: /^재색인 기록/u })).toBeNull();
  },
};

/** 이 기능 전에 끝난 재색인이다. 칸과 표의 결과가 "기록 없음"이다. */
export const ReindexWithoutRecord: Story = {
  args: {
    ...shown({
      ...FILLED,
      last_reindex: aLastReindex({
        finished_at: null,
        outcome: null,
        failed_searchable: null,
        failed_missing: null,
      }),
      index_versions: [
        anIndexVersion(2, {
          status: "current",
          reindex_reasons: null,
          changed_chunking: null,
          finished_at: null,
          outcome: null,
          failed_searchable: null,
          failed_missing: null,
        }),
        FIRST_INDEX,
      ],
    }),
    historyInitiallyOpen: true,
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getAllByText("기록 없음")).toHaveLength(2);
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

/** 번호 2를 쓰는 지식베이스. 번호 1인 첫 색인 뒤에 재색인을 한 번 마쳤다. */
const REINDEXED: KnowledgeBaseDetail = {
  ...FILLED,
  current_index_version: anIndexVersion(2, { status: "current", chunking: CHUNKING }),
  last_reindex: aLastReindex({ failed_searchable: 5 }),
  index_versions: [anIndexVersion(2, { status: "current", failed_searchable: 5 }), FIRST_INDEX],
};

/** 지금 버전을 만든 재색인에서 실패한 문서가 남은 지식베이스. 검색되는 수와 빠진 수를 준다. */
function withMisses(searchable: number, missing: number, byModel = 0): KnowledgeBaseDetail {
  return {
    ...REINDEXED,
    last_reindex: aLastReindex({ failed_searchable: searchable, failed_missing: missing }),
    index_versions: [
      anIndexVersion(2, {
        status: "current",
        failed_searchable: searchable,
        failed_missing: missing,
      }),
      FIRST_INDEX,
    ],
    reindex_misses: { searchable, missing, missing_by_model: byModel },
  };
}

/** 색인 절의 알림 하나가 제목을 말하는지 본다. */
function noticeSays(title: string): NonNullable<Story["play"]> {
  return async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText(title)).toBeTruthy();
  };
}

/** 실패한 문서가 옛 설정의 조각으로 계속 검색된다(보드 9a). */
export const RemainingMissesSearchable: Story = {
  args: shown(withMisses(5, 0)),
  play: noticeSays("재색인이 끝났지만 5건이 실패했습니다"),
};

/** 임베딩 모델을 바꾼 재색인이라 실패한 문서가 검색에서 빠졌다(보드 9c). */
export const RemainingMissesDropped: Story = {
  args: shown(withMisses(0, 3, 3)),
  play: noticeSays("재색인이 끝났지만 3건이 검색에서 빠졌습니다"),
};

/** 검색되는 실패와 빠진 실패가 섞였다. */
export const RemainingMissesMixed: Story = {
  args: shown(withMisses(3, 2, 2)),
  play: noticeSays("재색인이 끝났지만 2건이 검색에서 빠졌습니다"),
};

/** 청킹 설정을 바꾼 재색인이 모두 실패해 옛 색인을 그대로 쓴다. */
const KEPT: KnowledgeBaseDetail = {
  ...REINDEXED,
  reindex_needed: true,
  reindex_reasons: ["chunking_settings_changed"],
  settings: {
    ...REINDEXED.settings,
    chunking: { strategy: "structure_first", max_tokens: 768, overlap_tokens: 64 },
  },
  last_reindex: aLastReindex({
    number: 3,
    outcome: "kept",
    failed_searchable: 5,
    top_failure_code: "embedding_unavailable",
  }),
};

/** 옛 색인을 그대로 쓴다(보드 9d). */
export const ReindexKept: Story = {
  args: shown(KEPT),
  play: noticeSays("재색인이 실패해 옛 색인을 그대로 씁니다"),
};

/** 임베딩 모델을 바꾼 재색인이 실패해 이 지식베이스가 검색되지 않는다(보드 9f). */
export const ReindexKeptModelChanged: Story = {
  args: shown({
    ...KEPT,
    reindex_reasons: ["embedding_changed"],
    installation: anInstallation({ embedding_model: "intfloat/multilingual-e5-large" }),
  }),
  play: noticeSays("재색인이 실패해 이 지식베이스가 검색되지 않습니다"),
};

/** 검색 사본을 조각에서 다시 채우는 중이다(보드 9e, kb-preparing). */
export const Preparing: Story = {
  args: shown({
    ...FILLED,
    search_copy: { state: "filling", total_chunks: 18902, filled_chunks: 11200 },
  }),
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("검색을 준비하는 중입니다")).toBeTruthy();
    const progress = canvas.getByRole("progressbar", { name: "검색 준비" });
    await expect(progress.getAttribute("aria-valuenow")).toBe("11200");
    await expect(progress.getAttribute("aria-valuemax")).toBe("18902");
    await expect(canvas.getByText("11,200 / 18,902 조각")).toBeTruthy();
  },
};

/** 다시 색인해야 하는 지식베이스라도 색인 절의 알림은 검색을 준비하는 중 하나다. */
export const PreparingBeforeReindexNotice: Story = {
  tags: ["judgment"],
  args: shown({
    ...CHUNKER_CHANGED,
    search_copy: { state: "waiting", total_chunks: 18902, filled_chunks: 0 },
  }),
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("검색을 준비하는 중입니다")).toBeTruthy();
    await expect(canvas.queryByText("다시 색인해야 합니다")).toBeNull();
    await expect(canvas.queryByRole("button", { name: "재색인 시작" })).toBeNull();
  },
};
