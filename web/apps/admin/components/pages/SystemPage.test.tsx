// 시스템 화면(`/system`, diag-bundle 명세 "화면", 티켓 13). 시스템 관리자만 열고, 이 화면은 스스로 다시 읽지 않으며, 삭제는 응답 뒤에
// 목록을 다시 읽는다. 묶음을 만드는 단추와 명령 절은 티켓 14의 몫이라 여기서 보지 않는다. 화면을 jsdom 에 그리고 HTTP 만 MSW 가 받는다.

import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, test } from "vitest";
import {
  aBundle,
  aBundleList,
  aCheck,
  aCommandBundle,
  aLatest,
  allOkChecks,
  aRelease,
  databaseDownChecks,
  problemChecks,
} from "../../testing/diagnostics";
import {
  type DiagnosticServer,
  refusingBundleGone,
  type Served,
  serveDiagnostics,
  withoutDiagnosticFolder,
} from "../../testing/diagnosticServer";
import { api, network, problem } from "../../testing/network";
import { renderPage } from "../../testing/render";
import { signedIn } from "../../testing/session";
import { SystemPage } from "./SystemPage";

/** 시스템 관리자로 로그인하고 진단 서버를 세운다. */
function serving(served?: Served): DiagnosticServer {
  signedIn({ name: "ops-lead" });
  return serveDiagnostics(served);
}

/** 시스템 화면을 열고 머리가 서기를 기다린다. 로그인과 서버는 미리 `serving` 으로 정해 둔다. */
async function open() {
  renderPage(<SystemPage />);
  await screen.findByRole("heading", { level: 1, name: "시스템" });
}

/** 묶음 목록 표가 서기를 기다린다. */
function table(): Promise<HTMLElement> {
  return screen.findByRole("table", { name: "진단 묶음, 최근 것부터" });
}

/** 줄의 글자(생성 시각이 든 줄). */
function rowWith(list: HTMLElement, text: string): HTMLElement {
  const row = within(list)
    .getAllByRole("row")
    .find((candidate) => candidate.textContent.includes(text));
  if (row === undefined) {
    throw new Error(`줄이 없습니다: ${text}`);
  }
  return row;
}

describe("누가 여는가", () => {
  test("시스템 관리자의 탐색 맨 끝에 시스템이 있고 지금 화면으로 표시된다", async () => {
    serving();
    await open();

    const link = screen.getByRole("link", { name: "시스템" });
    expect(link.getAttribute("href")).toBe("/system");
    expect(link.getAttribute("aria-current")).toBe("page");
    const names = screen
      .getAllByRole("link")
      .filter((one) => !one.hasAttribute("download"))
      .map((one) => one.textContent);
    expect(names.at(-1)).toBe("시스템");
    expect(names.at(-2)).toBe("계정");
  });

  test("관리자가 주소로 열면 안내만 보이고 시스템 경로를 부르지 않는다", async () => {
    const server = serving();
    signedIn({ tier: "admin", name: "kim.dev" });

    renderPage(<SystemPage />);

    expect(await screen.findByRole("heading", { level: 1, name: "시스템" })).toBeTruthy();
    expect(screen.getByText("이 계정으로는 볼 수 없습니다")).toBeTruthy();
    expect(
      screen.getByText(
        "시스템 화면은 시스템 관리자만 다룹니다. 진단 묶음이 필요하면 시스템 관리자에게 알리세요.",
      ),
    ).toBeTruthy();
    expect(screen.queryByRole("link", { name: "시스템" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "릴리스" })).toBeNull();
    expect(server.reads()).toEqual({ list: 0, release: 0 });
  });
});

describe("머리와 목록", () => {
  test("설명 끝에 시간대가 붙고 묶음의 수가 절 제목 옆에 보인다", async () => {
    serving();
    await open();
    await table();

    expect(screen.getByText(/시각은 Asia\/Seoul입니다\.$/)).toBeTruthy();
    expect(screen.getByRole("heading", { level: 2, name: "진단 묶음" })).toBeTruthy();
    expect(screen.getByText("2개")).toBeTruthy();
  });

  test("줄마다 생성 시각, 생성 방법, 크기, 파일이 최근 것부터 보인다", async () => {
    serving();
    await open();
    const list = await table();

    const first = rowWith(list, "12-13 10:20");
    expect(first.textContent).toContain("화면");
    expect(first.textContent).toContain("96.0 KB");
    expect(first.textContent).toContain("rag-engine-diag-20261213-0120.json");
    const second = rowWith(list, "12-12 22:10");
    expect(second.textContent).toContain("명령");
    expect(second.textContent).toContain("14.0 KB");
    expect(second.textContent).toContain("rag-engine-diag-20261212-1310.json");
    const rows = within(list).getAllByRole("row");
    expect(rows.indexOf(first)).toBeLessThan(rows.indexOf(second));
  });

  test("내려받기는 생성 시각이 든 이름으로 그 묶음의 경로를 가리킨다", async () => {
    serving();
    await open();
    await table();

    const link = screen.getByRole("link", { name: "12-13 10:20 진단 묶음 내려받기" });
    expect(link.textContent).toBe("내려받기");
    expect(link.getAttribute("href")).toBe(
      "/api/v1/admin/diagnostic-bundles/rag-engine-diag-20261213-0120.json",
    );
    expect(link.getAttribute("download")).toBe("rag-engine-diag-20261213-0120.json");
  });

  test("목록 아래에 남길 개수와 묶음을 보내기 전의 알림이 선다", async () => {
    serving({ list: aBundleList([aBundle()], { retention: 7 }) });
    await open();
    await table();

    expect(
      screen.getByText(
        "최근 7개까지 남깁니다. 새로 생성하면 가장 오래된 것부터 삭제합니다. 명령으로 생성한 묶음도 함께 셉니다.",
      ),
    ).toBeTruthy();
    expect(screen.getByText("묶음을 보내기 전에")).toBeTruthy();
    expect(
      screen.getByText(
        "진단 묶음에는 점검 결과, 릴리스 번호와 계약 버전, 색인 상태, 원천의 동기화 기록, 검색 지연, 비밀이 아닌 설정, 작업 대기열의 집계와 최근 30일의 로그인 기록(계정 이름과 접속 주소)이 담깁니다. 질문 내용, 문서 본문, 원천의 설정, 비밀번호와 토큰과 서명 키는 담지 않습니다. 묶음을 다른 사람에게 보내면 계정 이름과 접속 주소도 함께 나갑니다.",
      ),
    ).toBeTruthy();
  });
});

describe("가장 최근 묶음의 점검 결과", () => {
  test("문제가 있으면 표지에 개수가 붙고 문제인 점검이 결과 코드와 원인 문장과 함께 점검의 차례로 선다", async () => {
    serving({ list: aBundleList(undefined, { latest: aLatest(problemChecks()) }) });
    await open();
    await table();

    expect(screen.getByText("가장 최근 묶음의 점검 결과")).toBeTruthy();
    expect(screen.getByText("문제 2")).toBeTruthy();
    expect(screen.getByText("가장 최근 묶음의 점검 결과").parentElement?.textContent).toContain(
      "12-13 10:20 생성",
    );
    const problems = screen.getByRole("list", { name: "문제가 있는 점검" });
    const items = within(problems).getAllByRole("listitem");
    expect(items).toHaveLength(2);
    expect(items[0]?.textContent).toContain("임베딩 서버");
    expect(items[0]?.textContent).toContain("embedding_unreachable");
    expect(items[1]?.textContent).toContain("원천 폴더");
    expect(items[1]?.textContent).toContain("source_unreadable");
    expect(
      screen.getByText(
        "데이터베이스 연결, 마이그레이션, 색인, 관리자 페이지 컨테이너는 정상입니다. 리랭커는 쓰지 않습니다.",
      ),
    ).toBeTruthy();
  });

  test("원인 문장에서 백틱으로 싼 부분만 고정폭 글자가 되고 백틱은 보이지 않는다", async () => {
    serving({ list: aBundleList(undefined, { latest: aLatest(problemChecks()) }) });
    await open();
    await table();

    const problems = screen.getByRole("list", { name: "문제가 있는 점검" });
    const code = within(problems).getByText("models/embedding/");
    expect(code.tagName).toBe("CODE");
    expect(problems.textContent).not.toContain("`");
  });

  test("확인 못 함인 줄은 표지에 따로 세지 않고 문제 표지 뒤에 그 줄이 선다", async () => {
    serving({ list: aBundleList(undefined, { latest: aLatest(databaseDownChecks()) }) });
    await open();
    await table();

    expect(screen.getByText("문제 1")).toBeTruthy();
    const items = within(screen.getByRole("list", { name: "문제가 있는 점검" })).getAllByRole(
      "listitem",
    );
    expect(items).toHaveLength(4);
    expect(items[0]?.textContent).toContain("데이터베이스 연결");
    expect(items[1]?.textContent).toContain("마이그레이션");
    expect(items[1]?.textContent).toContain("확인 못 함");
    expect(items[1]?.textContent).toContain("데이터베이스에 연결하지 못해 확인하지 못했습니다.");
    expect(items[2]?.textContent).toContain("색인");
    expect(items[3]?.textContent).toContain("원천 폴더");
  });

  test("문제가 없고 확인 못 함만 있으면 표지는 확인 못 함 개수다", async () => {
    const checks = allOkChecks().map((check) =>
      check.name === "index"
        ? aCheck("index", {
            status: "unchecked",
            code: "unchecked",
            message: "확인하지 못했습니다.",
          })
        : check,
    );
    serving({ list: aBundleList(undefined, { latest: aLatest(checks) }) });
    await open();
    await table();

    expect(screen.getByText("확인 못 함 1")).toBeTruthy();
  });

  test("모두 정상이면 한 문장이고 쓰지 않는 점검이 이어 붙는다", async () => {
    serving();
    await open();
    await table();

    expect(screen.queryByText("가장 최근 묶음의 점검 결과")).toBeNull();
    const sentence = screen.getByText(/점검이 모두 정상입니다\./);
    expect(sentence.textContent).toBe(
      "가장 최근 묶음(12-13 10:20)은 점검이 모두 정상입니다. 리랭커는 쓰지 않습니다.",
    );
    expect(screen.queryByRole("list", { name: "문제가 있는 점검" })).toBeNull();
  });

  test("묶음에 결과가 빠진 점검은 확인 못 함으로 세고 모두 정상의 문장을 내지 않는다", async () => {
    const checks = allOkChecks().filter((check) => check.name !== "embedding");
    serving({ list: aBundleList(undefined, { latest: aLatest(checks) }) });
    await open();
    await table();

    expect(screen.getByText("확인 못 함 1")).toBeTruthy();
    expect(screen.getByText("이 묶음에는 이 점검의 결과가 없습니다.")).toBeTruthy();
    expect(screen.queryByText(/점검이 모두 정상입니다/)).toBeNull();
  });

  test("점검 결과를 읽지 못했으면 안내가 서고 목록과 내려받기는 그대로 된다", async () => {
    serving({ list: aBundleList(undefined, { latest: aLatest(null) }) });
    await open();
    await table();

    expect(
      screen.getByText(
        "가장 최근 묶음의 점검 결과를 읽지 못했습니다. 파일을 내려받아 직접 여세요.",
      ),
    ).toBeTruthy();
    expect(screen.getByRole("link", { name: "12-13 10:20 진단 묶음 내려받기" })).toBeTruthy();
  });
});

describe("묶음이 없는 설치", () => {
  test("빈 상태가 서고 점검 결과 상자와 표는 없다", async () => {
    serving({ list: aBundleList([]) });
    await open();

    expect(await screen.findByText("아직 진단 묶음이 없습니다")).toBeTruthy();
    // 절 제목 옆의 묶음 수는 목록이 있을 때만 보인다(보드 Main).
    expect(screen.queryByText("0개")).toBeNull();
    expect(
      screen.getByText(
        "진단 묶음을 생성하면 지금 설치를 점검한 결과와 상태를 파일 하나로 묶어 여기에 남깁니다. 문제를 알리거나 물을 때 이 파일을 함께 보내세요.",
      ),
    ).toBeTruthy();
    expect(screen.queryByText("가장 최근 묶음의 점검 결과")).toBeNull();
    expect(screen.queryByRole("table")).toBeNull();
  });
});

describe("릴리스", () => {
  test("릴리스 번호가 첫 줄이고 계약마다 이름과 버전이 한 줄씩 선다", async () => {
    serving({ release: aRelease() });
    await open();

    const heading = await screen.findByRole("heading", { level: 2, name: "릴리스" });
    // 제목은 응답 전에도 그려지므로, 값이 그려질 때까지 기다린 뒤에 용어와 값을 읽는다.
    await screen.findByText("릴리스 번호");
    const section = heading.closest("section");
    expect(section).not.toBeNull();
    if (section === null) {
      return;
    }
    const terms = within(section)
      .getAllByRole("term")
      .map((one) => one.textContent);
    expect(terms).toEqual(["릴리스 번호", "검색 도구", "수집 API", "커넥터", "색인 형식"]);
    const values = within(section)
      .getAllByRole("definition")
      .map((one) => one.textContent);
    expect(values).toEqual(["1.4.0", "1", "1", "1", "2"]);
    expect(section.textContent).toContain(
      "서버에서 rag-engine --version을 친 것과 같습니다. 문제를 알릴 때 릴리스 번호를 함께 적으세요.",
    );
  });
});

describe("묶음 폴더가 없는 설치", () => {
  test("진단 묶음 절에 경고 하나가 서고 릴리스는 그대로 보인다", async () => {
    serving();
    withoutDiagnosticFolder();
    await open();

    expect(await screen.findByText("진단 묶음을 둘 폴더가 없습니다")).toBeTruthy();
    expect(
      screen.getByText(
        "compose.yaml을 새 배포 파일 묶음의 것으로 바꾸세요. 이미 바꿨다면 서버가 진단 묶음 볼륨에 쓸 수 있는지 보세요.",
      ),
    ).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
    expect(screen.queryByText("가장 최근 묶음의 점검 결과")).toBeNull();
    expect(await screen.findByText("릴리스 번호")).toBeTruthy();
    // 폴더가 없다는 경고와 별개로 "읽지 못했다"는 알림은 띄우지 않는다.
    expect(screen.queryByText(/읽지 못했습니다/)).toBeNull();
  });
});

describe("새로 고침", () => {
  test("처음에 한 번 읽고 새로 고침을 눌러야 목록과 릴리스를 다시 읽는다", async () => {
    const server = serving();
    const user = userEvent.setup();
    await open();
    await table();
    await screen.findByText("릴리스 번호");

    expect(server.reads()).toEqual({ list: 1, release: 1 });

    await user.click(screen.getByRole("button", { name: "새로 고침" }));

    await waitFor(() => {
      expect(server.reads()).toEqual({ list: 2, release: 2 });
    });
  });

  test("읽기가 실패하면 마지막으로 읽은 목록을 둔 채 알림을 보인다", async () => {
    serving();
    const user = userEvent.setup();
    await open();
    await table();
    network.use(
      http.get(api("/admin/diagnostic-bundles"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }),
      ),
    );

    await user.click(screen.getByRole("button", { name: "새로 고침" }));

    expect(await screen.findByText(/읽지 못했습니다/)).toBeTruthy();
    expect(screen.getByRole("table", { name: "진단 묶음, 최근 것부터" })).toBeTruthy();
  });
});

describe("삭제", () => {
  async function openDelete(user: ReturnType<typeof userEvent.setup>, when: string) {
    const list = await table();
    await user.click(
      within(rowWith(list, when)).getByRole("button", { name: `${when} 진단 묶음의 동작` }),
    );
    await user.click(screen.getByRole("menuitem", { name: "삭제" }));
    return screen.findByRole("dialog", { name: "진단 묶음을 삭제합니다" });
  }

  test("확인 창이 그 묶음의 값을 보이고 삭제하면 창이 닫히고 목록에서 빠진다", async () => {
    const server = serving({ list: aBundleList([aBundle(), aCommandBundle()]) });
    const user = userEvent.setup();
    await open();
    const dialog = await openDelete(user, "12-12 22:10");

    expect(screen.queryByRole("menu")).toBeNull();
    expect(dialog.textContent).toContain("12-12 22:10");
    expect(dialog.textContent).toContain("명령");
    expect(dialog.textContent).toContain("14.0 KB");
    expect(dialog.textContent).toContain("rag-engine-diag-20261212-1310.json");
    expect(dialog.textContent).toContain(
      "묶음 볼륨에서 이 파일을 삭제합니다. 되돌릴 수 없습니다. 내려받은 사본은 그대로입니다.",
    );

    await user.click(within(dialog).getByRole("button", { name: "진단 묶음 삭제" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    expect(server.writes).toEqual([
      "DELETE /diagnostic-bundles/rag-engine-diag-20261212-1310.json",
    ]);
    await waitFor(() => {
      expect(screen.queryByText("12-12 22:10")).toBeNull();
    });
    expect(screen.getByText("1개")).toBeTruthy();
  });

  test("취소하면 지우지 않고 창만 닫힌다", async () => {
    const server = serving();
    const user = userEvent.setup();
    await open();
    const dialog = await openDelete(user, "12-12 22:10");

    await user.click(within(dialog).getByRole("button", { name: "취소" }));

    expect(screen.queryByRole("dialog")).toBeNull();
    expect(server.writes).toEqual([]);
  });

  test("이미 없는 묶음이어도 성공으로 보고 창을 닫고 목록을 다시 읽는다", async () => {
    const server = serving();
    const user = userEvent.setup();
    await open();
    const dialog = await openDelete(user, "12-12 22:10");
    refusingBundleGone();
    const before = server.reads().list;

    await user.click(within(dialog).getByRole("button", { name: "진단 묶음 삭제" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    await waitFor(() => {
      expect(server.reads().list).toBe(before + 1);
    });
  });

  test("다른 이유로 지우지 못하면 창 안에 알리고 닫지 않는다", async () => {
    serving();
    const user = userEvent.setup();
    await open();
    const dialog = await openDelete(user, "12-12 22:10");
    network.use(
      http.delete(api("/admin/diagnostic-bundles/:name"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }),
      ),
    );

    await user.click(within(dialog).getByRole("button", { name: "진단 묶음 삭제" }));

    expect(await within(dialog).findByText("진단 묶음을 삭제하지 못했습니다")).toBeTruthy();
    expect(screen.getByRole("dialog", { name: "진단 묶음을 삭제합니다" })).toBeTruthy();
  });
});
