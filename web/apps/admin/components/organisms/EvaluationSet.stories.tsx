// 평가 세트 하나의 화면의 견본(보드 set). 틀(AdminFrame) 안에서 위쪽(경로, 제목, 확인 필요 알림, 문서가 든 지식베이스)과 질의
// 목록(거르기, 표, 50건 더 보기)을 함께 그린다. 그림의 화면, 확인 필요만 거른 화면, 질의가 없는 새 세트, 메뉴를 연 화면(마지막
// 줄, 질의가 한 건뿐일 때), 더 보기가 실패한 화면이다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { useState } from "react";
import { expect, fireEvent, fn, userEvent, waitFor, within } from "storybook/test";
import { VIEWPORTS } from "../../.storybook/viewports";
import type { EvaluationQuery, EvaluationSetDetail, QueryFilter } from "../../api/evaluations";
import { RequestFailure } from "../../api/failure";
import { NO_FILTER } from "../../format/evaluations";
import { anEvidence, aQuery, aSetDetail, coverageOf } from "../../testing/evaluations";
import { aKnowledgeBaseId } from "../../testing/ids";
import { AdminFrame } from "../templates/AdminFrame";
import { AccountMenu } from "./AccountMenu";
import { AdminNav } from "./AdminNav";
import { EvaluationQueries } from "./EvaluationQueries";
import { EvaluationSetOverview } from "./EvaluationSetOverview";

const account = (
  <AccountMenu
    name="ops-lead"
    tier="system_admin"
    pending={false}
    failed={false}
    onLogOut={fn(() => Promise.resolve())}
  />
);

const QUERIES: readonly EvaluationQuery[] = [
  aQuery("해외 출장 숙박비 상한은 직급마다 얼마인가요?", {
    style_auto: true,
    tags: ["출장비", "표"],
    evidence: [anEvidence("passage", "policies/출장/2026 출장 규정.docx")],
  }),
  aQuery("퇴직연금 중도 인출 조건", {
    style: "keyword",
    style_auto: true,
    tags: ["복리후생"],
    evidence: [anEvidence("page", "policies/퇴직/퇴직연금 규정.pdf", { page: 12 })],
  }),
  aQuery("연차는 입사 첫해에 며칠 생기나요?", {
    tags: ["휴가"],
    evidence: [
      anEvidence("passage", "policies/근무/2026 취업 규칙.pdf"),
      anEvidence("document", "policies/근무/휴가 안내.docx"),
    ],
  }),
  aQuery("명예퇴직 신청 자격은 무엇인가요?", {
    style_auto: true,
    evidence: [
      anEvidence("passage", "policies/퇴직/명예퇴직 안내.docx", {
        problem: "document_deleted",
        present: false,
      }),
    ],
  }),
  aQuery("재택근무 장비 지원 금액", {
    style: "keyword",
    style_auto: true,
    tags: ["복리후생"],
    evidence: [
      anEvidence("passage", "policies/복리후생/복리후생 안내.docx", {
        problem: "passage_not_in_document",
      }),
    ],
  }),
  aQuery("협력사 등록 절차", {
    style: "keyword",
    style_auto: true,
    evidence: [
      anEvidence("document", "sales/협력사/등록 안내.pdf", {
        source: "nas-sales",
        problem: "document_not_in_knowledge_base",
      }),
    ],
  }),
];

const DETAIL = aSetDetail("사내 규정 질의", {
  description: "인사팀이 모은 규정 질의입니다.",
  query_count: 310,
  tags: ["계약", "복리후생", "보안", "출장비", "표", "휴가"],
  document_count: 41,
  needs_check: {
    query_count: 4,
    problems: [
      { problem: "document_deleted", query_count: 2 },
      { problem: "passage_not_in_document", query_count: 1 },
      { problem: "document_not_in_knowledge_base", query_count: 1 },
    ],
    knowledge_base: { id: aKnowledgeBaseId("전사 지식"), name: "전사 지식" },
  },
  knowledge_bases: [
    coverageOf("전사 지식", 39),
    coverageOf("영업 지원", 6),
    coverageOf("개발 문서", 0),
  ],
});

const EMPTY = aSetDetail("새 평가 세트");

interface SceneProps {
  readonly set: EvaluationSetDetail;
  readonly queries: readonly EvaluationQuery[];
  readonly filter?: QueryFilter;
  readonly hasMore?: boolean;
  readonly moreFailure?: unknown;
  readonly openMenuOf?: string;
}

function Scene({
  set,
  queries,
  filter = NO_FILTER,
  hasMore = false,
  moreFailure = null,
  openMenuOf,
}: SceneProps) {
  return (
    <AdminFrame nav={<AdminNav current="evaluations" />} account={account}>
      <EvaluationSetOverview set={set} onRename={fn()} onDelete={fn()} onShowNeedsCheck={fn()} />
      <EvaluationQueries
        total={set.query_count}
        tags={set.tags}
        needsCheckCount={set.needs_check.query_count}
        knowledgeBase={set.needs_check.knowledge_base?.name ?? null}
        filter={filter}
        queries={queries}
        reading={false}
        hasMore={hasMore}
        loadingMore={false}
        moreFailure={moreFailure}
        openMenuOf={openMenuOf}
        onFilter={fn()}
        onMore={fn()}
        onAdd={fn()}
        onEdit={fn()}
        onDelete={fn()}
      />
    </AdminFrame>
  );
}

/** 열린 메뉴가 화면 안에 모두 들고, 넓은 폭에서는 오른쪽 끝이 단추의 오른쪽 끝에 맞는가. */
async function expectAtTrigger(canvasElement: HTMLElement, label: string): Promise<void> {
  const canvas = within(canvasElement);
  const menu = canvas.getByRole("menu", { name: label }).getBoundingClientRect();
  const width = document.documentElement.clientWidth;
  await expect(menu.left).toBeGreaterThanOrEqual(0);
  await expect(menu.right).toBeLessThanOrEqual(width);
  if (width >= VIEWPORTS.wide.width) {
    const trigger = canvas.getByRole("button", { name: label }).getBoundingClientRect();
    await expect(menu.right).toBeCloseTo(trigger.right, 0);
  }
}

const meta = {
  title: "organisms/EvaluationSet",
  parameters: { layout: "fullscreen" },
} satisfies Meta;

export default meta;
type Story = StoryObj<typeof meta>;

/** 그림의 화면. 확인 필요 알림과 지식베이스 표, 질의 표, 50건 더 보기가 있다. */
export const Default: Story = {
  render: () => <Scene set={DETAIL} queries={QUERIES} hasMore />,
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("기대 근거를 확인해야 하는 질의가 4건 있습니다")).toBeTruthy();
    await expect(canvas.getByRole("table", { name: "질의" })).toBeTruthy();
    await expect(canvas.getByRole("table", { name: "세트의 문서가 든 지식베이스" })).toBeTruthy();
    await expect(canvas.getByRole("button", { name: "50건 더 보기" })).toBeTruthy();
  },
};

/** 다음 쪽을 읽지 못했다. 읽은 줄은 그대로이고 까닭이 단추 바로 위에 선다. */
export const MoreFailed: Story = {
  render: () => (
    <Scene set={DETAIL} queries={QUERIES} hasMore moreFailure={new RequestFailure(null, null)} />
  ),
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("질의를 더 읽지 못했습니다")).toBeTruthy();
    await expect(canvas.getByRole("button", { name: "50건 더 보기" })).toBeTruthy();
  },
};

/** 확인 필요만 거른 화면. */
export const NeedsCheckOnly: Story = {
  render: () => (
    <Scene
      set={DETAIL}
      queries={QUERIES.filter((query) => query.evidence.some((line) => line.problem !== null))}
      filter={{ ...NO_FILTER, needsCheck: true }}
    />
  ),
  play: async ({ canvasElement }) => {
    const box: HTMLInputElement = within(canvasElement).getByRole("checkbox", {
      name: /확인 필요만 보기/u,
    });
    await expect(box.checked).toBe(true);
  },
};

/** 질의가 없는 새 세트. 알림과 지식베이스 표는 없다. */
export const NoQueries: Story = {
  render: () => <Scene set={EMPTY} queries={[]} />,
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByText("아직 질의가 없습니다. 질의를 추가하세요."),
    ).toBeTruthy();
  },
};

/**
 * 마지막 줄의 메뉴를 연 화면. 화면이 창보다 길면 전체를 찍는 사진이 창 높이를 바꾸고, 창 크기가 바뀌면 메뉴가 닫힌다. 그래서 넓은
 * 폭의 창에 다 들어오게 줄을 셋만 둔다.
 */
export const RowMenu: Story = {
  render: () => (
    <Scene
      set={{ ...EMPTY, query_count: 3 }}
      queries={QUERIES.slice(0, 3)}
      openMenuOf="연차는 입사 첫해에 며칠 생기나요?"
    />
  ),
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole("menuitem", { name: "삭제" })).toBeTruthy();
  },
};

/** 질의가 한 건뿐인 세트에서 메뉴를 연 화면. 표가 메뉴보다 낮아도 메뉴의 항목이 표의 테두리에 잘리지 않는다. */
export const OneQueryMenu: Story = {
  render: () => (
    <Scene
      set={{ ...EMPTY, query_count: 1 }}
      queries={QUERIES.slice(1, 2)}
      openMenuOf="퇴직연금 중도 인출 조건"
    />
  ),
  play: async ({ canvasElement }) => {
    const remove = within(canvasElement).getByRole("menuitem", { name: "삭제" });
    const { left, top, width, height } = remove.getBoundingClientRect();
    // 잘린 항목의 자리를 짚으면 그 뒤의 요소가 나온다.
    const shown = document.elementFromPoint(left + width / 2, top + height / 2);
    await expect(shown).toBe(remove);
    await expectAtTrigger(canvasElement, "퇴직연금 중도 인출 조건 동작");
  },
};

/** 머리의 메뉴를 연 화면. 좁은 폭에서는 단추가 왼쪽에 있어 메뉴가 단추보다 오른쪽으로 나와야 화면 안에 든다. */
export const SetMenu: Story = {
  tags: ["judgment"],
  render: () => <Scene set={DETAIL} queries={QUERIES} />,
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(canvas.getByRole("button", { name: "평가 세트 동작" }));
    await expectAtTrigger(canvasElement, "평가 세트 동작");
  },
};

function ShrinkingScene() {
  const [queries, setQueries] = useState(QUERIES);
  return (
    <>
      <Scene set={{ ...EMPTY, query_count: queries.length }} queries={queries} />
      <button
        type="button"
        onClick={() => {
          setQueries(QUERIES.slice(2));
        }}
      >
        앞의 두 줄 빼기
      </button>
    </>
  );
}

/**
 * 메뉴가 열린 채 30초마다의 읽기로 앞의 줄이 빠진 때. 메뉴가 단추를 따라 올라간다. 화면이 스크롤되지 않은 넓은
 * 폭에서만 본다. 좁은 폭에서는 단추가 보이게 화면을 내려 두어서, 앞의 줄이 빠지면 브라우저가 스크롤을 맞추고 그 스크롤에 메뉴가
 * 닫힌다.
 */
export const MenuFollowsRow: Story = {
  tags: ["judgment"],
  render: () => <ShrinkingScene />,
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const trigger = canvas.getByRole("button", { name: "명예퇴직 신청 자격은 무엇인가요? 동작" });
    // 좁은 폭에서는 단추가 화면 아래에 있다. 그대로 누르면 시험 도구가 옮긴 포커스가 화면을 스크롤하고, 뒤따라온 스크롤 이벤트가
    // 방금 연 메뉴를 닫는다. 그래서 먼저 보이게 한다. 스크롤 이벤트는 requestAnimationFrame 의 콜백보다 먼저 온다.
    trigger.scrollIntoView({ block: "nearest" });
    await new Promise((resolve) => {
      requestAnimationFrame(resolve);
    });
    await userEvent.click(trigger);
    await expectAtTrigger(canvasElement, "명예퇴직 신청 자격은 무엇인가요? 동작");
    if (document.documentElement.clientWidth < VIEWPORTS.wide.width) {
      return;
    }
    const menu = canvas.getByRole("menu");
    const gap = (): number =>
      menu.getBoundingClientRect().top - trigger.getBoundingClientRect().bottom;
    const [opened, before] = [gap(), trigger.getBoundingClientRect().top];
    // 누르기만 보낸다. 사람이 누를 때처럼 마우스를 누르면 메뉴 밖을 누른 것이라 메뉴가 닫힌다.
    await fireEvent.click(canvas.getByRole("button", { name: "앞의 두 줄 빼기" }));
    await waitFor(() => expect(trigger.getBoundingClientRect().top).toBeLessThan(before));
    await expect(gap()).toBeCloseTo(opened, 0);
  },
};
