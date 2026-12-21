// 여러 개 고르기 칸(그려 둔 보드 cmp-multi). 사람에게는 이름이 보이고 칸의 값은 UUID 다. 고르고 빼면 UUID 목록으로 알리고,
// 이름으로 찾고, 모두 빼고, 꺼진 칸은 열리지 않으며, Esc 는 목록만 닫는다.

import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, test, vi } from "vitest";
import { aKnowledgeBaseId, isUuid } from "../../testing/ids";
import { MultiSelectField, type MultiSelectOption } from "./MultiSelectField";

const OPTIONS: readonly MultiSelectOption[] = [
  { id: aKnowledgeBaseId("sales"), name: "영업 지원" },
  { id: aKnowledgeBaseId("dev"), name: "개발 문서" },
  { id: aKnowledgeBaseId("default"), name: "전사 지식", isDefault: true },
];

/** 고른 값을 상태로 들고 바뀔 때마다 `spy` 에 알리는 틀. */
function Harness({
  initial = [],
  disabled = false,
  spy,
}: {
  readonly initial?: readonly string[];
  readonly disabled?: boolean;
  readonly spy: (value: readonly string[]) => void;
}) {
  const [value, setValue] = useState(initial);
  return (
    <MultiSelectField
      label="지식베이스"
      noun="지식베이스"
      options={OPTIONS}
      value={value}
      disabled={disabled}
      onChange={(next) => {
        setValue(next);
        spy(next);
      }}
    />
  );
}

describe("MultiSelectField", () => {
  test("열면 이름으로 보이는 목록이 서고 기본 지식베이스에 표지가 붙는다", async () => {
    render(<Harness spy={vi.fn<(value: readonly string[]) => void>()} />);

    await userEvent.click(screen.getByRole("button", { name: /지식베이스 고르기/ }));

    expect(screen.getByRole("checkbox", { name: "영업 지원" })).toBeTruthy();
    expect(screen.getByRole("checkbox", { name: "전사 지식" })).toBeTruthy();
    expect(screen.getByText("기본")).toBeTruthy();
    expect(screen.getByText("0개 고름")).toBeTruthy();
  });

  test("고르면 이름이 아니라 UUID 로 알리고 칩이 선다", async () => {
    const spy = vi.fn<(value: readonly string[]) => void>();
    render(<Harness spy={spy} />);

    await userEvent.click(screen.getByRole("button", { name: /지식베이스 고르기/ }));
    await userEvent.click(screen.getByRole("checkbox", { name: "영업 지원" }));
    await userEvent.click(screen.getByRole("checkbox", { name: "개발 문서" }));

    expect(spy).toHaveBeenLastCalledWith([aKnowledgeBaseId("sales"), aKnowledgeBaseId("dev")]);
    expect(spy.mock.lastCall?.[0]?.every(isUuid)).toBe(true);
    expect(screen.getByRole("button", { name: "영업 지원 빼기" })).toBeTruthy();
    expect(screen.getByText("2개 고름")).toBeTruthy();
  });

  test("칩의 빼기 단추는 그 지식베이스만 뺀다", async () => {
    const spy = vi.fn<(value: readonly string[]) => void>();
    render(<Harness initial={[aKnowledgeBaseId("sales"), aKnowledgeBaseId("dev")]} spy={spy} />);

    await userEvent.click(screen.getByRole("button", { name: "영업 지원 빼기" }));

    expect(spy).toHaveBeenLastCalledWith([aKnowledgeBaseId("dev")]);
    expect(screen.queryByRole("button", { name: "영업 지원 빼기" })).toBeNull();
  });

  test("이름으로 찾으면 맞는 것만 남고 없으면 없다고 알린다", async () => {
    render(<Harness spy={vi.fn<(value: readonly string[]) => void>()} />);
    await userEvent.click(screen.getByRole("button", { name: /지식베이스 고르기/ }));

    await userEvent.type(screen.getByRole("searchbox", { name: "이름으로 찾기" }), "문서");

    expect(screen.getByRole("checkbox", { name: "개발 문서" })).toBeTruthy();
    expect(screen.queryByRole("checkbox", { name: "영업 지원" })).toBeNull();

    await userEvent.clear(screen.getByRole("searchbox", { name: "이름으로 찾기" }));
    await userEvent.type(screen.getByRole("searchbox", { name: "이름으로 찾기" }), "법무");

    expect(screen.getByText("'법무'와 맞는 지식베이스가 없습니다.")).toBeTruthy();
  });

  test("모두 빼기는 고른 것을 비운다", async () => {
    const spy = vi.fn<(value: readonly string[]) => void>();
    render(<Harness initial={[aKnowledgeBaseId("sales")]} spy={spy} />);
    await userEvent.click(screen.getByRole("button", { name: /지식베이스 고르기/ }));

    await userEvent.click(screen.getByRole("button", { name: "모두 빼기" }));

    expect(spy).toHaveBeenLastCalledWith([]);
  });

  test("목록에 없는 UUID 만 남았어도 모두 빼기로 비울 수 있다", async () => {
    // 고른 뒤 그 지식베이스가 지워져 목록에서 사라진 경우. 칩도 없고 개수는 0이지만 값에는 남아 있다.
    const spy = vi.fn<(value: readonly string[]) => void>();
    render(<Harness initial={[aKnowledgeBaseId("gone")]} spy={spy} />);
    await userEvent.click(screen.getByRole("button", { name: /지식베이스 고르기/ }));

    await userEvent.click(screen.getByRole("button", { name: "모두 빼기" }));

    expect(spy).toHaveBeenLastCalledWith([]);
  });

  test("고를 수 없는 항목은 체크된 채 눌리지 않고 칩으로 서지 않으며 개수에 들지 않는다", async () => {
    const spy = vi.fn<(value: readonly string[]) => void>();
    render(
      <MultiSelectField
        label="그룹"
        noun="그룹"
        options={[
          {
            id: aKnowledgeBaseId("member"),
            name: "든 그룹",
            note: "이미 들어 있음",
            disabled: true,
          },
          { id: aKnowledgeBaseId("other"), name: "다른 그룹" },
        ]}
        value={[aKnowledgeBaseId("other")]}
        onChange={spy}
      />,
    );
    await userEvent.click(screen.getByRole("button", { name: /그룹 고르기/ }));

    const member = screen.getByRole("checkbox", { name: "든 그룹" });
    await userEvent.click(member);

    expect(member).toHaveProperty("checked", true);
    expect(member).toHaveProperty("disabled", true);
    expect(screen.getByText("이미 들어 있음")).toBeTruthy();
    expect(spy).not.toHaveBeenCalled();
    expect(screen.queryByRole("button", { name: "든 그룹 빼기" })).toBeNull();
    expect(screen.getByRole("button", { name: "다른 그룹 빼기" })).toBeTruthy();
    expect(screen.getByText("1개 고름")).toBeTruthy();
  });

  test("꺼진 칸은 열리지 않는다", async () => {
    render(<Harness disabled spy={vi.fn<(value: readonly string[]) => void>()} />);

    const trigger = screen.getByRole("button", { name: /지식베이스 고르기/ });
    await userEvent.click(trigger);

    expect(trigger).toHaveProperty("disabled", true);
    expect(screen.queryByRole("checkbox")).toBeNull();
  });

  test("Esc 는 목록만 닫는다", async () => {
    render(<Harness spy={vi.fn<(value: readonly string[]) => void>()} />);
    await userEvent.click(screen.getByRole("button", { name: /지식베이스 고르기/ }));
    expect(screen.getByRole("checkbox", { name: "영업 지원" })).toBeTruthy();

    await userEvent.keyboard("{Escape}");

    expect(screen.queryByRole("checkbox")).toBeNull();
  });
});
