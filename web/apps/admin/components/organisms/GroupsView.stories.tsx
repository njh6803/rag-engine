// 그룹 목록 화면의 견본(보드 group-list). 틀(AdminFrame) 안에서 그린다. 기본 목록(마지막 줄의 메뉴를 연 채), 기본 그룹의 메뉴(삭제가
// 꺼지고 까닭이 선다), 그룹이 하나뿐인 목록, 화면의 상태 셋(읽는 중, 빈 목록, 읽지 못함)이다. 좁은 폭의 사진은 사진 비교가 폭 320 으로도
// 찍는다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { useState } from "react";
import { expect, fireEvent, fn, userEvent, waitFor, within } from "storybook/test";
import { RequestFailure } from "../../api/failure";
import { menuTop } from "../../hooks/menuPlacement";
import { aGroup, inKnowledgeBases } from "../../testing/groups";
import { bringIntoView, expectEveryRowMenuShown, expectMenuShown } from "../../testing/rowMenus";
import { ReadFailureAlert } from "../molecules/ReadFailureAlert";
import { ScreenHeader } from "../molecules/ScreenHeader";
import { AdminFrame } from "../templates/AdminFrame";
import { AccountMenu } from "./AccountMenu";
import { AdminNav } from "./AdminNav";
import { GroupsView } from "./GroupsView";

const account = (
  <AccountMenu
    name="ops-lead"
    tier="system_admin"
    pending={false}
    failed={false}
    onLogOut={fn(() => Promise.resolve())}
  />
);

const SCENE = [
  aGroup("기본", {
    is_default: true,
    description: "처음부터 있는 그룹",
    knowledge_bases: inKnowledgeBases("전사 지식베이스", "설비 지식베이스"),
    document_count: 1284,
    source_count: 3,
  }),
  aGroup("설비 매뉴얼", {
    description: "점검과 교체 문서",
    knowledge_bases: inKnowledgeBases("설비 지식베이스"),
    document_count: 312,
    source_count: 1,
  }),
  aGroup("인사 규정", {
    knowledge_bases: inKnowledgeBases("전사 지식베이스"),
    document_count: 48,
    source_count: 1,
  }),
  aGroup("보관 문서", { description: "아직 어느 지식베이스에도 넣지 않았다" }),
];

const meta = {
  title: "organisms/GroupsView",
  component: GroupsView,
  parameters: { layout: "fullscreen" },
  decorators: [
    (Story) => (
      <AdminFrame nav={<AdminNav current="groups" />} account={account}>
        <ScreenHeader
          title="그룹"
          description="문서가 속하는 묶음입니다. 원천과 올린 파일은 그룹 하나에 문서를 넣고, 그룹을 지식베이스에 넣으면 그 문서가 검색됩니다."
        />
        <Story />
      </AdminFrame>
    ),
  ],
  args: { groups: SCENE, reading: false, onEdit: fn(), onDelete: fn() },
} satisfies Meta<typeof GroupsView>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 기본 목록. 마지막 줄의 메뉴를 연 채다. 지식베이스에 들지 않은 그룹은 점선 원과 흐린 글이다. */
export const Default: Story = {
  args: { openMenuOf: "보관 문서" },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("table", { name: "그룹" })).toBeTruthy();
    await expect(canvas.getByRole("menuitem", { name: "수정" })).toBeTruthy();
    await expect(canvas.getByText("어느 지식베이스에도 들어 있지 않습니다")).toBeTruthy();
    await expect(canvas.getByText("전사 지식베이스, 설비 지식베이스")).toBeTruthy();
  },
};

/** 기본 그룹의 메뉴. 삭제는 눌리지 않고 그 아래에 까닭이 선다. */
export const DefaultGroupMenu: Story = {
  args: { openMenuOf: "기본" },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("menuitem", { name: "삭제" }).hasAttribute("disabled")).toBe(
      true,
    );
    await expect(canvas.getByText("기본 그룹은 삭제할 수 없습니다")).toBeTruthy();
  },
};

/** 그룹이 기본 그룹 하나뿐이다. 표가 메뉴보다 낮아도 메뉴가 표의 테두리에 잘리지 않는다. */
export const SingleGroup: Story = {
  args: { groups: SCENE.slice(0, 1), openMenuOf: "기본" },
  play: async ({ canvasElement }) => {
    await expectMenuShown(within(canvasElement).getByRole("menu"));
  },
};

/** 줄마다 메뉴를 연다. 어느 줄에서나 항목이 모두 보이고 표는 밀리지 않는다. */
export const EveryRowMenu: Story = {
  tags: ["judgment"],
  play: async ({ canvasElement }) => {
    await expectEveryRowMenuShown(canvasElement, "그룹 표", 4);
  },
};

/** 그룹이 하나뿐인 표에서 메뉴를 연다. 표가 메뉴보다 낮아도 잘리지 않는다. */
export const SingleRowMenu: Story = {
  tags: ["judgment"],
  args: { groups: SCENE.slice(0, 1) },
  play: async ({ canvasElement }) => {
    await expectEveryRowMenuShown(canvasElement, "그룹 표", 1);
  },
};

/**
 * 메뉴를 연 채 화면을 스크롤한다. 메뉴가 닫히고, 메뉴 안에 있던 포커스는 단추로 돌아온다. 단추가 화면 밖으로 나갔어도 화면은
 * 되돌아가지 않는다. 포커스가 다른 곳에 있었으면 옮기지 않는다.
 */
export const ScrollClosesMenu: Story = {
  tags: ["judgment"],
  render: (args) => (
    <>
      <GroupsView {...args} />
      <div style={{ height: "200vh" }} />
    </>
  ),
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const trigger = canvas.getByRole("button", { name: "설비 매뉴얼 메뉴" });
    const link = canvas.getByRole("link", { name: "설비 매뉴얼" });
    await bringIntoView(trigger);
    await userEvent.click(trigger);
    await expect(canvas.getByRole("menuitem", { name: "수정" })).toHaveFocus();
    window.scrollBy(0, window.innerHeight);
    const scrolled = window.scrollY;
    await waitFor(() => expect(canvas.queryByRole("menu")).toBeNull());
    await expect(trigger).toHaveFocus();
    await expect(trigger.getBoundingClientRect().bottom).toBeLessThan(0);
    await expect(window.scrollY).toBe(scrolled);

    await bringIntoView(trigger);
    await userEvent.click(trigger);
    link.focus({ preventScroll: true });
    await expect(canvas.getByRole("menu")).toBeVisible();
    window.scrollBy(0, 20);
    await waitFor(() => expect(canvas.queryByRole("menu")).toBeNull());
    await expect(link).toHaveFocus();
  },
};

/**
 * 메뉴를 연 사이에 표 위의 것이 줄어 표가 올라간다(알림이 사라지는 때와 같다). 메뉴는 다시 그려지지 않지만 단추의 새 자리에서
 * 정해지는 곳(`menuTop`)으로 옮겨 간다.
 */
export const MenuFollowsLayout: Story = {
  tags: ["judgment"],
  render: (args) => (
    <>
      <div data-testid="표 위의 것" style={{ height: 16 }} />
      <GroupsView {...args} />
    </>
  ),
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const trigger = canvas.getByRole("button", { name: "기본 메뉴" });
    await bringIntoView(trigger);
    await userEvent.click(trigger);
    const menu = canvas.getByRole("menu");
    const before = trigger.getBoundingClientRect().top;
    canvas.getByTestId("표 위의 것").style.height = "0";
    const moved = trigger.getBoundingClientRect();
    await expect(moved.top).toBeCloseTo(before - 16, 0);
    await waitFor(() => {
      const { top, height } = menu.getBoundingClientRect();
      return expect(top).toBeCloseTo(menuTop(moved, height, window.innerHeight), 0);
    });
  },
};

function ReversibleGroups(props: Parameters<typeof GroupsView>[0]) {
  const [groups, setGroups] = useState(props.groups);
  return (
    <>
      <GroupsView {...props} groups={groups} />
      <button
        type="button"
        onClick={() => {
          setGroups(groups?.toReversed() ?? null);
        }}
      >
        차례 뒤집기
      </button>
    </>
  );
}

/** 메뉴를 연 사이에 다시 읽은 목록의 차례가 바뀐다(다른 운영자가 이름을 고친 때와 같다). 메뉴가 표 위에 뜬 채로 남는다. */
export const MenuSurvivesReorder: Story = {
  tags: ["judgment"],
  render: (args) => <ReversibleGroups {...args} />,
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const trigger = canvas.getByRole("button", { name: "설비 매뉴얼 메뉴" });
    await bringIntoView(trigger);
    await userEvent.click(trigger);
    const menu = canvas.getByRole("menu");
    const before = trigger.getBoundingClientRect().top;
    // 누르기만 보낸다. 사람이 누를 때처럼 마우스를 누르면 메뉴 밖을 누른 것이라 메뉴가 닫힌다.
    await fireEvent.click(canvas.getByRole("button", { name: "차례 뒤집기" }));
    await waitFor(() => expect(trigger.getBoundingClientRect().top).not.toBe(before));
    await waitFor(() => expect(menu.matches(":popover-open")).toBe(true));
    await expectMenuShown(menu);
  },
};

/** 아직 읽는 중이다. */
export const Loading: Story = {
  args: { groups: null, reading: true },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("progressbar", { name: "그룹을 읽는 중" }),
    ).toBeTruthy();
  },
};

/** 그룹이 하나도 없다. */
export const Empty: Story = {
  args: { groups: [] },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByText("그룹이 없습니다. 그룹을 생성하세요."),
    ).toBeTruthy();
  },
};

/** 한 번도 읽지 못한 채 서버에 닿지 못했다. 알림만 선다. */
export const ReadFailed: Story = {
  args: { groups: null, reading: false },
  decorators: [
    (Story) => (
      <>
        <ReadFailureAlert
          since={new Date(2026, 11, 2, 11, 58)}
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
