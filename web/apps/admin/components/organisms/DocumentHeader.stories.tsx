// 문서 하나의 화면 머리 견본(보드 doc-view). 위에 문서 목록으로 돌아가는 링크, 제목과 상태 배지, 원천과 키 줄, 사실 칸이다. 실패한
// 문서와 건너뛴 문서에는 사유 알림이 붙고, 지식베이스 칸은 검색되는 버전, 아직 읽는 중, 어느 지식베이스에도 들지 않음으로 갈린다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, userEvent, within } from "storybook/test";
import { documentRow } from "../../testing/documents";
import { aGroupId, aKnowledgeBaseId } from "../../testing/ids";
import { DocumentHeader } from "./DocumentHeader";
import { DocumentIndexLines } from "./DocumentIndexes";

const INDEXED = documentRow({
  group: "설비 매뉴얼",
  group_id: aGroupId("설비 매뉴얼"),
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
    onReingest: fn(),
    reingesting: false,
  },
} satisfies Meta<typeof DocumentHeader>;

// 조각이 하나도 없는 문서를 읽은 답이다. 서버는 볼 버전이 있으면 조각이 없어도 번호를 채운다.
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
    // 그룹 이름은 그 그룹의 화면으로 가는 링크다(사실 칸의 맨 앞).
    await expect(screen.getByRole("link", { name: "설비 매뉴얼" }).getAttribute("href")).toBe(
      `/groups/${aGroupId("설비 매뉴얼")}`,
    );
    await expect(screen.getByText(/색인 버전 3에서 검색됩니다/u)).toBeTruthy();
    await expect(screen.getByRole("link", { name: "문서 목록" }).getAttribute("href")).toBe(
      "/documents",
    );
    // 성공한 문서는 다시 수집할 일이 없어 단추가 없다.
    await expect(screen.queryByRole("button", { name: "다시 수집" })).toBeNull();
  },
};

const FAILED_ROW = documentRow({
  title: "신규 입사자 안내.hwpx",
  mime: "application/hwp+zip",
  overall_status: "failed",
  overall_error_code: "parse_timeout",
  indexes: [],
});

/** 수집하지 못한 문서. 머리에 실패 배지와 사유가 붙고, 오른쪽에 다시 수집 단추가 있다. */
export const Failed: Story = {
  args: { document: FAILED_ROW, searchable: WITHOUT_CHUNKS },
  play: async ({ canvasElement, args }) => {
    const screen = within(canvasElement);
    await expect(screen.getByText("수집하지 못했습니다")).toBeTruthy();
    await expect(screen.getByText("문서를 읽는 데 시간이 너무 오래 걸려 멈췄습니다.")).toBeTruthy();
    await expect(screen.getByText("HWPX")).toBeTruthy();
    await expect(screen.getByText(/색인 버전 3에 없어 검색되지 않습니다/u)).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "다시 수집" }));
    await expect(args.onReingest).toHaveBeenCalledTimes(1);
  },
};

/** 다시 수집 요청이 가는 동안. 단추는 진행을 보이고 눌리지 않는다. */
export const Reingesting: Story = {
  args: { document: FAILED_ROW, searchable: WITHOUT_CHUNKS, reingesting: true },
  play: async ({ canvasElement, args }) => {
    const button = within(canvasElement).getByRole("button", { name: /다시 수집/u });
    await userEvent.click(button);
    await expect(args.onReingest).not.toHaveBeenCalled();
  },
};

/** 버전은 있는데 아직 만드는 중이거나 현재 버전이 없어 검색되는 버전이 없는 지식베이스. */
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
    const screen = within(canvasElement);
    await expect(screen.getByText("암호가 걸려 있습니다")).toBeTruthy();
    await expect(screen.getByRole("button", { name: "다시 수집" })).toBeTruthy();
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
    const screen = within(canvasElement);
    await expect(screen.getByText("임시 삭제")).toBeTruthy();
    await expect(screen.queryByRole("button", { name: "다시 수집" })).toBeNull();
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

const TWO_INDEXES = documentRow({
  indexes: [
    {
      knowledge_base_id: aKnowledgeBaseId("설비 지식베이스"),
      knowledge_base: "설비 지식베이스",
      index_version: "current",
      status: "indexed",
      chunk_count: 86,
      error_code: null,
      old_settings: false,
      missing_by_model: false,
      model_changed: false,
      copy_waiting: null,
    },
    {
      knowledge_base_id: aKnowledgeBaseId("전사 지식베이스"),
      knowledge_base: "전사 지식베이스",
      index_version: "current",
      status: "indexed",
      chunk_count: 0,
      error_code: null,
      old_settings: false,
      missing_by_model: false,
      model_changed: false,
      copy_waiting: null,
    },
    {
      knowledge_base_id: aKnowledgeBaseId("전사 지식베이스"),
      knowledge_base: "전사 지식베이스",
      index_version: "building",
      status: "pending",
      chunk_count: 0,
      error_code: null,
      old_settings: false,
      missing_by_model: false,
      model_changed: false,
      copy_waiting: null,
    },
  ],
});

/** 문서가 지식베이스 둘에 든다. 지식베이스 칸에 지식베이스마다 현재 버전과 만드는 중인 버전의 상태가 한 줄씩 선다. */
export const InTwoKnowledgeBases: Story = {
  args: {
    document: TWO_INDEXES,
    indexNote: (
      <DocumentIndexLines
        indexes={TWO_INDEXES.indexes}
        versions={
          new Map([
            [aKnowledgeBaseId("설비 지식베이스"), { current: 3, building: null }],
            [aKnowledgeBaseId("전사 지식베이스"), { current: 2, building: 3 }],
          ])
        }
        documentStatus="parsed"
      />
    ),
  },
  play: async ({ canvasElement }) => {
    const screen = within(canvasElement);
    await expect(screen.getByText(/색인 버전 3에서 검색됩니다/u)).toBeTruthy();
    await expect(screen.getByText(/색인 버전 2에 없어 검색되지 않습니다/u)).toBeTruthy();
    await expect(screen.getByText(/새 색인 버전에 반영하는 중입니다/u)).toBeTruthy();
  },
};

/** 파싱을 마쳤지만 그룹이 어느 지식베이스에도 들지 않은 문서. 배지가 점선 테두리의 "지식베이스 없음"이고 다시 수집 단추는 없다. */
export const NoKnowledgeBaseStatus: Story = {
  args: {
    document: documentRow({
      group: "신규 사업",
      group_id: aGroupId("신규 사업"),
      title: "신사업 검토 보고서.pdf",
      overall_status: "no_knowledge_base",
      indexes: [],
    }),
    searchable: { knowledgeBase: null, indexVersion: null, chunkTotal: 0 },
  },
  play: async ({ canvasElement }) => {
    const screen = within(canvasElement);
    await expect(screen.getAllByText("지식베이스 없음").length).toBeGreaterThan(0);
    await expect(screen.queryByRole("button", { name: "다시 수집" })).toBeNull();
  },
};

const [INDEX] = INDEXED.indexes;
if (INDEX === undefined) {
  throw new Error("견본 문서에 색인 상태가 없다");
}

const FAILED_ARGS = {
  overall_status: "failed",
  overall_error_code: "embedding_unavailable",
} as const;

/** 보드 doc-view. 다시 수집이 실패했지만 옛 설정의 조각으로 계속 검색된다. */
export const FailedSearchingWithOldSettings: Story = {
  args: {
    document: documentRow({
      ...INDEXED,
      ...FAILED_ARGS,
      notice: "old_settings",
      indexes: [{ ...INDEX, status: "failed", old_settings: true }],
    }),
  },
  play: async ({ canvasElement }) => {
    const screen = within(canvasElement);
    await expect(screen.getByRole("alert").textContent).toContain(
      "다시 수집이 성공하면 새 설정으로 만든 조각으로 바뀝니다.",
    );
    await expect(screen.getByText(/에서 옛 설정으로 검색됩니다/u)).toBeTruthy();
  },
};

/** 보드 doc-kept. 실패했지만 지금 설정의 조각이 남아 검색은 그대로다. */
export const FailedStillSearchable: Story = {
  args: {
    document: documentRow({
      ...INDEXED,
      ...FAILED_ARGS,
      notice: "still_searchable",
      indexes: [{ ...INDEX, status: "failed" }],
    }),
  },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole("alert").textContent).toContain(
      "앞서 만든 조각이 지금 내용에 맞아 검색은 그대로 됩니다.",
    );
  },
};

const DROPPED = documentRow({
  ...INDEXED,
  ...FAILED_ARGS,
  notice: "not_searchable",
  indexes: [
    {
      ...INDEX,
      knowledge_base: "전사 지식",
      status: "failed",
      chunk_count: 0,
      missing_by_model: true,
      model_changed: false,
      copy_waiting: null,
    },
    { ...INDEX, knowledge_base_id: aKnowledgeBaseId("영업 지원"), knowledge_base: "영업 지원" },
  ],
});

/** 보드 doc-dropped. 임베딩 모델을 바꾼 재색인이라 지식베이스 하나에서 빠졌다. */
export const FailedDroppedByModel: Story = {
  args: {
    document: DROPPED,
    indexNote: (
      <DocumentIndexLines
        indexes={DROPPED.indexes}
        versions={
          new Map([
            [INDEX.knowledge_base_id, { current: 3, building: null }],
            [aKnowledgeBaseId("영업 지원"), { current: 2, building: null }],
          ])
        }
        documentStatus="parsed"
      />
    ),
  },
  play: async ({ canvasElement }) => {
    const screen = within(canvasElement);
    await expect(screen.getByRole("alert").textContent).toContain(
      "임베딩 모델을 바꾼 재색인이라 옛 조각을 쓸 수 없어 전사 지식에서는 검색되지 않습니다.",
    );
    await expect(screen.getByText(/색인 버전 3에 없어 검색되지 않습니다/u)).toBeTruthy();
    await expect(screen.getByText(/색인 버전 2에서 검색됩니다/u)).toBeTruthy();
  },
};

/** 모델을 바꾼 것이 까닭이 아니게 빠졌다. */
export const FailedDropped: Story = {
  args: {
    document: documentRow({
      ...INDEXED,
      ...FAILED_ARGS,
      notice: "not_searchable",
      indexes: [{ ...INDEX, knowledge_base: "전사 지식", status: "failed", chunk_count: 0 }],
    }),
    searchable: WITHOUT_CHUNKS,
  },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole("alert").textContent).toContain(
      "지금 내용으로 만든 조각이 없어 전사 지식에서는 검색되지 않습니다. 다시 수집이 성공하면 검색됩니다.",
    );
  },
};

/** 다시 수집하는 동안에도 옛 설정의 조각으로 검색된다. */
export const ReingestingWithOldSettings: Story = {
  args: {
    document: documentRow({
      ...INDEXED,
      overall_status: "ingesting",
      notice: "old_settings",
      indexes: [{ ...INDEX, status: "pending", old_settings: true }],
    }),
  },
  play: async ({ canvasElement }) => {
    const screen = within(canvasElement);
    await expect(screen.getByText("수집 중")).toBeTruthy();
    await expect(screen.getByText("옛 설정으로 검색 중")).toBeTruthy();
    await expect(screen.getByText(/새 설정으로 조각을 만들면 바뀝니다/u)).toBeTruthy();
  },
};

/** 임베딩 모델이 바뀐 뒤 새 색인으로 넘어가기 전이다. 색인을 마친 문서도 검색된다고 적지 않는다. */
export const ModelChanged: Story = {
  args: {
    document: documentRow({ ...INDEXED, indexes: [{ ...INDEX, model_changed: true }] }),
  },
  play: async ({ canvasElement }) => {
    const screen = within(canvasElement);
    await expect(screen.getByRole("status").textContent).toContain(
      "재색인이 끝날 때까지 이 지식베이스의 검색이 오류로 답할 수 있습니다.",
    );
    await expect(screen.getByText(/에서 검색이 안 될 수 있습니다/u)).toBeTruthy();
    await expect(screen.queryByText(/에서 검색됩니다/u)).toBeNull();
  },
};

/** 다시 수집도 실패했고 임베딩 모델이 바뀌었다. 실패 알림 안에서 함께 알리고 검색은 그대로라고 적지 않는다. */
export const FailedModelChanged: Story = {
  args: {
    document: documentRow({
      ...INDEXED,
      ...FAILED_ARGS,
      indexes: [{ ...INDEX, status: "failed", model_changed: true }],
    }),
  },
  play: async ({ canvasElement }) => {
    const alert = within(canvasElement).getByRole("alert");
    await expect(alert.textContent).toContain(
      "설치의 임베딩 모델이 바뀌었습니다. 재색인이 끝날 때까지 이 지식베이스의 검색이 오류로 답할 수 있습니다.",
    );
    await expect(alert.textContent).not.toContain("검색은 그대로 됩니다");
    await expect(within(canvasElement).queryByRole("status")).toBeNull();
  },
};

// 색인은 마쳤지만 검색 사본(Qdrant)에 조각이 아직 들어가지 않은 문서다(보드 doc-waiting).
const waitingDocument = (
  notice: "waiting_unreachable" | "waiting_no_space" | "waiting_refused",
  copy_waiting: "unreachable" | "no_space" | "rejected",
) =>
  documentRow({
    ...INDEXED,
    overall_status: "ingesting",
    notice,
    indexes: [{ ...INDEX, copy_waiting }],
  });

/** 보드 doc-waiting. Qdrant에 닿지 못해 기다린다. */
export const WaitingUnreachable: Story = {
  args: { document: waitingDocument("waiting_unreachable", "unreachable") },
  play: async ({ canvasElement }) => {
    const screen = within(canvasElement);
    await expect(screen.getByText("수집 중")).toBeTruthy();
    await expect(screen.getByRole("status").textContent).toContain(
      "Qdrant가 돌아오면 저절로 마칩니다. 그때까지 이 문서는 검색에 나오지 않습니다.",
    );
    await expect(screen.getByText(/색인 버전 3에 반영하는 중입니다/u)).toBeTruthy();
    await expect(screen.queryByRole("button", { name: "다시 수집" })).toBeNull();
  },
};

export const WaitingNoSpace: Story = {
  args: { document: waitingDocument("waiting_no_space", "no_space") },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole("status").textContent).toContain(
      "자리를 늘리면 저절로 마칩니다. 그때까지 이번에 넣거나 고친 내용은 검색에 나오지 않습니다.",
    );
  },
};

export const WaitingRefused: Story = {
  args: { document: waitingDocument("waiting_refused", "rejected") },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole("status").textContent).toContain(
      "Qdrant가 거절해 검색 사본에 넣지 못했습니다. 대시보드의 알림을 확인하세요.",
    );
  },
};
