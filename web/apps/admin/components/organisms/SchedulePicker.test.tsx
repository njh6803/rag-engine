// 일정 고르기(티켓 20). 틀 다섯을 고르면 서버가 받는 표현식이 어떻게 바뀌는지, 틀을 바꿨다 돌아와도 앞에 고른 값이 남는지,
// 직접 쓴 표현식을 서버가 거절한 말이 어디에 서는지 본다. 부품은 요청을 모르므로 서버 없이 그린다.

import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, test } from "vitest";
import { draftOf, expressionOf, type ScheduleDraft } from "../../format/schedule";
import { SchedulePicker } from "./SchedulePicker";

function Harness({
  initial,
  error = null,
  disabled = false,
}: {
  readonly initial: ScheduleDraft;
  readonly error?: string | null;
  readonly disabled?: boolean;
}) {
  const [draft, setDraft] = useState(initial);
  return (
    <>
      <SchedulePicker draft={draft} onChange={setDraft} error={error} disabled={disabled} />
      <p>보내는 표현식: {expressionOf(draft) ?? "없음"}</p>
    </>
  );
}

const DAILY: ScheduleDraft = { ...draftOf(null), kind: "daily" };

describe("틀을 고르면 표현식이 바뀐다", () => {
  test("틀 다섯이 서고 지금 틀이 골라져 있다", () => {
    render(<Harness initial={DAILY} />);

    for (const label of [
      "매일",
      "매주",
      "정해 둔 간격마다",
      "직접 쓰기(cron 표현식)",
      "일정 없음",
    ]) {
      expect(screen.getByRole("radio", { name: label })).toBeTruthy();
    }
    expect(screen.getByRole("radio", { name: "매일" })).toHaveProperty("checked", true);
    expect(screen.getByText("보내는 표현식: 0 2 * * *")).toBeTruthy();
  });

  test("매일은 시각을 고른다", async () => {
    render(<Harness initial={DAILY} />);

    await userEvent.selectOptions(screen.getByRole("combobox", { name: "매일 시각" }), "6");

    expect(screen.getByText("보내는 표현식: 0 6 * * *")).toBeTruthy();
  });

  test("매주는 요일과 시각을 고른다", async () => {
    render(<Harness initial={DAILY} />);

    await userEvent.click(screen.getByRole("radio", { name: "매주" }));
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "요일" }), "0");
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "매주 시각" }), "21");

    expect(screen.getByText("보내는 표현식: 0 21 * * 0")).toBeTruthy();
  });

  test("정해 둔 간격마다는 분과 시간 간격을 고른다", async () => {
    render(<Harness initial={DAILY} />);

    await userEvent.selectOptions(screen.getByRole("combobox", { name: "간격" }), "minutes:30");
    expect(screen.getByText("보내는 표현식: */30 * * * *")).toBeTruthy();

    await userEvent.selectOptions(screen.getByRole("combobox", { name: "간격" }), "hours:4");
    expect(screen.getByText("보내는 표현식: 0 */4 * * *")).toBeTruthy();
  });

  test("일정 없음을 고르면 일정이 없다", async () => {
    render(<Harness initial={DAILY} />);

    await userEvent.click(screen.getByRole("radio", { name: "일정 없음" }));

    expect(screen.getByText("보내는 표현식: 없음")).toBeTruthy();
  });

  test("틀을 바꿨다 돌아와도 앞에 고른 값이 남는다", async () => {
    render(<Harness initial={DAILY} />);

    await userEvent.selectOptions(screen.getByRole("combobox", { name: "매일 시각" }), "9");
    await userEvent.click(screen.getByRole("radio", { name: "일정 없음" }));
    await userEvent.click(screen.getByRole("radio", { name: "매일" }));

    expect(screen.getByText("보내는 표현식: 0 9 * * *")).toBeTruthy();
  });
});

describe("직접 쓰기", () => {
  test("고르면 표현식 칸이 서고 적은 글이 그대로 표현식이 된다", async () => {
    render(<Harness initial={DAILY} />);
    expect(screen.queryByRole("textbox", { name: "cron 표현식" })).toBeNull();

    await userEvent.click(screen.getByRole("radio", { name: "직접 쓰기(cron 표현식)" }));
    await userEvent.type(screen.getByRole("textbox", { name: "cron 표현식" }), "*/30 8-18 * * 1-5");

    expect(screen.getByText("보내는 표현식: */30 8-18 * * 1-5")).toBeTruthy();
    expect(screen.getByText("분, 시, 일, 월, 요일 다섯 칸을 띄어 씁니다.")).toBeTruthy();
  });

  test("서버가 거절한 말은 표현식 칸 아래에 선다", () => {
    render(
      <Harness
        initial={{ ...DAILY, kind: "cron", cron: "99 * * * *" }}
        error="일정 표현식이 맞지 않습니다."
      />,
    );

    expect(screen.getByText("일정 표현식이 맞지 않습니다.")).toBeTruthy();
    expect(screen.getByRole("textbox", { name: "cron 표현식" }).getAttribute("aria-invalid")).toBe(
      "true",
    );
  });
});

describe("백업 예약의 일정 고르기", () => {
  test("일정 없음 틀을 빼면 나머지 넷만 서고 시간대 안내 대신 넘긴 칸이 선다", () => {
    render(
      <SchedulePicker
        draft={DAILY}
        onChange={() => undefined}
        error={null}
        disabled={false}
        allowNone={false}
        footer={<p>풀이와 다음 실행 자리</p>}
      />,
    );

    expect(screen.queryByRole("radio", { name: "일정 없음" })).toBeNull();
    expect(screen.getAllByRole("radio")).toHaveLength(4);
    expect(screen.getByText("풀이와 다음 실행 자리")).toBeTruthy();
    expect(screen.queryByText(/RAG_SCHEDULE_TIMEZONE/)).toBeNull();
  });

  test("옵션을 주지 않으면 원천과 같이 일정 없음과 시간대 안내가 선다", () => {
    render(<Harness initial={DAILY} />);

    expect(screen.getByRole("radio", { name: "일정 없음" })).toBeTruthy();
    expect(screen.getByText(/RAG_SCHEDULE_TIMEZONE/)).toBeTruthy();
  });
});

test("막으면 모든 칸을 고칠 수 없다", () => {
  render(<Harness initial={DAILY} disabled />);

  for (const radio of screen.getAllByRole("radio")) {
    expect(radio).toHaveProperty("disabled", true);
  }
  for (const select of screen.getAllByRole("combobox")) {
    expect(select).toHaveProperty("disabled", true);
  }
});
