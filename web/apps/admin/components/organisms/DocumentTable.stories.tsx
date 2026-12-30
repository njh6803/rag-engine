// 문서 목록의 표 견본(보드 doc-list). 상태마다 배지가 다르고 실패와 건너뜀에는 사유가 붙는다. 동작 열은 문서의 원천에 따라 지우기, 지우는
// 법의 안내(글이 바로 보인다), 복구(밀어 넣는 원천의 지운 문서에만)다. 마지막 견본은 보드의 전체 모양(머리, 거르기, 표, 쪽
// 넘기기)을 틀에 넣어 그린다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, userEvent, within } from "storybook/test";
import { documentRow } from "../../testing/documents";
import { aKnowledgeBaseId } from "../../testing/ids";
import { Pager } from "../molecules/Pager";
import { ScreenHeader } from "../molecules/ScreenHeader";
import { AdminFrame } from "../templates/AdminFrame";
import { AccountMenu } from "./AccountMenu";
import { AdminNav } from "./AdminNav";
import { DocumentFilters } from "./DocumentFilters";
import { DocumentTable, type SourceKinds } from "./DocumentTable";

const KINDS: SourceKinds = new Map([
  ["upload", "push"],
  ["groupware-push", "push"],
  ["nas-manuals", "pull"],
  ["nas-handbook", "pull"],
  ["nas-policies", "pull"],
]);

const DOCUMENTS = [
  documentRow({
    id: "0190f2c1-0000-7000-8000-000000000101",
    title: "장비 점검 매뉴얼 v4.pdf",
    source: "nas-manuals",
    updated_at: "2026-11-25T14:02:00",
    indexes: [
      {
        knowledge_base_id: aKnowledgeBaseId("default"),
        knowledge_base: "default",
        index_version: "current",
        status: "indexed",
        chunk_count: 86,
        error_code: null,
        old_settings: false,
        missing_by_model: false,
        model_changed: false,
        copy_waiting: null,
      },
    ],
  }),
  documentRow({
    id: "0190f2c1-0000-7000-8000-000000000102",
    title: "설비 교체 계획.docx",
    source: "upload",
    overall_status: "waiting",
    updated_at: "2026-11-27T09:10:00",
    indexes: [],
  }),
  documentRow({
    id: "0190f2c1-0000-7000-8000-000000000103",
    title: "점검 일지 2026-11.pdf",
    source: "upload",
    overall_status: "ingesting",
    updated_at: "2026-11-27T09:11:00",
    indexes: [],
  }),
  documentRow({
    id: "0190f2c1-0000-7000-8000-000000000104",
    title: "신규 입사자 안내.hwpx",
    source: "nas-handbook",
    overall_status: "failed",
    overall_error_code: "parse_timeout",
    updated_at: "2026-11-26T19:30:00",
    indexes: [],
  }),
  documentRow({
    id: "0190f2c1-0000-7000-8000-000000000105",
    title: "스캔본 계약서.pdf",
    source: "upload",
    overall_status: "skipped",
    skip_reason: "no_text",
    updated_at: "2026-11-24T10:12:00",
    indexes: [],
  }),
  documentRow({
    id: "0190f2c1-0000-7000-8000-000000000106",
    title: "보안 서약서.pdf",
    source: "groupware-push",
    overall_status: "skipped",
    skip_reason: "encrypted",
    updated_at: "2026-11-24T10:15:00",
    indexes: [],
  }),
  documentRow({
    id: "0190f2c1-0000-7000-8000-000000000107",
    title: "지난 규정집.docx",
    source: "upload",
    overall_status: "deleted",
    deleted_at: "2026-11-30T00:00:00",
    updated_at: "2026-11-20T00:00:00",
    indexes: [],
  }),
];

/**
 * 좁은 화면에서는 표가 감싼 칸 안에서 가로로 밀린다. 누른 단추를 보이려고 브라우저가 칸을 밀어 놓으면 사진이 그 위치에
 * 따라 달라져서, 누르는 견본은 끝에서 칸을 처음 자리로 되돌린다.
 */
function scrollBackToStart(canvasElement: HTMLElement): void {
  for (const wrapper of canvasElement.querySelectorAll(".overflow-x-auto")) {
    wrapper.scrollLeft = 0;
  }
}

const meta = {
  title: "organisms/DocumentTable",
  component: DocumentTable,
  parameters: { layout: "fullscreen" },
  decorators: [
    (Story) => (
      <div className="p-4">
        <Story />
      </div>
    ),
  ],
  args: {
    documents: DOCUMENTS,
    kinds: KINDS,
    restoring: null,
    onDelete: fn(),
    onRestore: fn(),
  },
} satisfies Meta<typeof DocumentTable>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 상태 여섯과 동작 셋. 사유는 실패와 건너뜀에만 붙는다. */
export const AllStates: Story = {
  play: async ({ canvasElement }) => {
    const table = within(canvasElement).getByRole("table", { name: "문서" });
    // 좁은 폭에서는 머리줄이 보이지 않아도 화면 읽기 프로그램이 열 이름을 읽어야 한다.
    for (const name of ["제목", "원천", "그룹", "상태", "조각", "갱신", "동작"]) {
      await expect(within(table).getByRole("columnheader", { name })).toBeTruthy();
    }
    await expect(within(table).getByText("대기")).toBeTruthy();
    await expect(within(table).getByText("수집 중")).toBeTruthy();
    await expect(within(table).getByText("실패")).toBeTruthy();
    await expect(within(table).getAllByText("건너뜀")).toHaveLength(2);
    await expect(within(table).getByText("임시 삭제")).toBeTruthy();
    await expect(
      within(table).getByText("문서를 읽는 데 시간이 너무 오래 걸려 멈췄습니다."),
    ).toBeTruthy();
    await expect(within(table).getByText("글자가 없습니다")).toBeTruthy();
    await expect(within(table).getByText("암호가 걸려 있습니다")).toBeTruthy();
  },
};

/** 지우기는 밀어 넣는 원천의 문서에만 있고, 복구는 임시 삭제한 문서에만 있다. 누르면 그 문서를 알린다. */
export const Actions: Story = {
  play: async ({ canvasElement, args }) => {
    const screen = within(canvasElement);
    await expect(
      screen.queryByRole("button", { name: "지우기 장비 점검 매뉴얼 v4.pdf" }),
    ).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "지우기 설비 교체 계획.docx" }));
    await expect(args.onDelete).toHaveBeenCalledTimes(1);
    await userEvent.click(screen.getByRole("button", { name: "복구 지난 규정집.docx" }));
    await expect(args.onRestore).toHaveBeenCalledTimes(1);
    scrollBackToStart(canvasElement);
  },
};

/** 가져오는 원천의 문서에는 지우기 단추 대신 지우는 법의 안내가 바로 보인다. */
export const PullGuide: Story = {
  args: { documents: DOCUMENTS.slice(0, 1) },
  play: async ({ canvasElement }) => {
    const screen = within(canvasElement);
    await expect(
      screen.getByText("서버 폴더의 문서는 폴더에서 파일을 지우면 다음 동기화가 지웁니다."),
    ).toBeTruthy();
    await expect(screen.queryByRole("button", { name: /^(지우기|복구) / })).toBeNull();
  },
};

export const Restoring: Story = {
  args: { restoring: "0190f2c1-0000-7000-8000-000000000107" },
};

/** 보드 doc-list 의 전체 모양. 머리, 거르기, 표, 쪽 넘기기를 틀에 넣었다. */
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
        <ScreenHeader
          title="문서"
          count="1,284"
          description="원천에서 들어온 문서와 그 상태입니다. 문서를 열면 어떻게 잘렸는지 봅니다."
        />
        <DocumentFilters
          search=""
          onSearch={() => undefined}
          sources={["nas-manuals", "nas-handbook", "nas-policies", "groupware-push", "upload"]}
          source={null}
          onSource={() => undefined}
          groups={[]}
          group={null}
          onGroup={() => undefined}
          status={null}
          onStatus={() => undefined}
          includeDeleted={false}
          onIncludeDeleted={() => undefined}
        />
        <Story />
        <Pager
          total={1284}
          from={1}
          to={50}
          page={1}
          pages={26}
          onPrevious={() => undefined}
          onNext={() => undefined}
        />
      </AdminFrame>
    ),
  ],
  args: { documents: DOCUMENTS.slice(0, 6) },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("heading", { level: 1, name: "문서" }),
    ).toBeTruthy();
  },
};

/** 지식베이스 없음인 문서. 배지가 점선 테두리이고 조각 칸은 "없음"이다. */
export const NoKnowledgeBase: Story = {
  args: {
    documents: [
      documentRow({
        id: "0190f2c1-0000-7000-8000-000000000108",
        title: "신사업 검토 보고서.pdf",
        group: "신규 사업",
        source: "upload",
        overall_status: "no_knowledge_base",
        updated_at: "2026-11-27T09:12:00",
        indexes: [],
      }),
    ],
  },
  play: async ({ canvasElement }) => {
    const table = within(canvasElement).getByRole("table", { name: "문서" });
    await expect(within(table).getByText("지식베이스 없음")).toBeTruthy();
    await expect(within(table).getByText("없음")).toBeTruthy();
  },
};

const NOTICE_DOCUMENTS = (
  [
    ["2026년 지원금 발급 결과.hwp", "indexed", "old_settings"],
    ["점검 일지 2026-12.pdf", "ingesting", "old_settings"],
    ["용역 대가 산정 기준.hwp", "failed", "old_settings"],
    ["수의계약 업무 처리 요령.hwp", "failed", "still_searchable"],
    ["1998년 시설 관리 규정.hwp", "failed", "not_searchable"],
    ["설비 점검 주기표.pdf", "ingesting", "waiting_unreachable"],
    ["신규 장비 도입 검토.docx", "ingesting", "waiting_no_space"],
    ["외주 용역 관리 지침.pdf", "ingesting", "waiting_refused"],
  ] as const
).map(([title, overall_status, notice], index) =>
  documentRow({
    id: `0190f2c1-0000-7000-8000-00000000020${String(index)}`,
    title,
    source: "nas-manuals",
    overall_status,
    overall_error_code: overall_status === "failed" ? "embedding_unavailable" : null,
    notice,
    updated_at: "2026-11-25T14:02:00",
  }),
);

/**
 * 상태 아래의 한 줄. "옛 설정으로 검색 중"은 성공과 수집 중 배지 아래에도 선다. Qdrant를 기다리는 셋은 수집 중 배지 아래에 선다.
 * 좁은 폭에서는 짧은 글이다.
 */
export const Notices: Story = {
  args: { documents: NOTICE_DOCUMENTS },
  play: async ({ canvasElement }) => {
    const table = within(canvasElement).getByRole("table", { name: "문서" });
    await expect(within(table).getAllByText("옛 설정으로 검색 중")).toHaveLength(3);
    await expect(within(table).getByText("검색은 그대로 됩니다")).toBeTruthy();
    await expect(within(table).getByText("검색되지 않습니다")).toBeTruthy();
    await expect(within(table).getByText("Qdrant가 돌아오기를 기다립니다")).toBeTruthy();
    await expect(within(table).getByText("Qdrant에 자리가 나기를 기다립니다")).toBeTruthy();
    await expect(within(table).getByText("Qdrant가 다시 받기를 기다립니다")).toBeTruthy();
  },
};
