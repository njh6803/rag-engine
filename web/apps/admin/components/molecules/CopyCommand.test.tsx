// 복사할 수 있는 명령 한 줄(backup-upgrade 티켓 13). 복사한 뒤 새로 고침으로 명령이 바뀌면, 클립보드에는 앞 명령이 있으므로
// 새 명령 아래에 "복사했습니다"를 보이지 않아야 한다.

import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, test } from "vitest";
import { CopyCommand } from "./CopyCommand";

describe("명령 복사", () => {
  test("누르면 복사했다고 알린다", async () => {
    const user = userEvent.setup();
    render(<CopyCommand command="docker compose cp server:/backups/a.backup ./" />);

    await user.click(screen.getByRole("button", { name: "명령 복사" }));

    expect(await screen.findByText("복사했습니다")).toBeTruthy();
    expect(await navigator.clipboard.readText()).toBe(
      "docker compose cp server:/backups/a.backup ./",
    );
  });

  test("명령이 바뀌면 앞 명령의 복사 결과를 새 명령 아래에 보이지 않는다", async () => {
    const user = userEvent.setup();
    const view = render(<CopyCommand command="docker compose cp server:/backups/a.backup ./" />);
    await user.click(screen.getByRole("button", { name: "명령 복사" }));
    expect(await screen.findByText("복사했습니다")).toBeTruthy();

    view.rerender(<CopyCommand command="docker compose cp server:/backups/b.backup ./" />);

    expect(screen.queryByText("복사했습니다")).toBeNull();
  });

  test("앞 명령으로 돌아오면 그 명령의 복사 결과가 다시 보인다", async () => {
    const user = userEvent.setup();
    const view = render(<CopyCommand command="docker compose cp server:/backups/a.backup ./" />);
    await user.click(screen.getByRole("button", { name: "명령 복사" }));
    view.rerender(<CopyCommand command="docker compose cp server:/backups/b.backup ./" />);

    view.rerender(<CopyCommand command="docker compose cp server:/backups/a.backup ./" />);

    expect(screen.getByText("복사했습니다")).toBeTruthy();
  });
});
