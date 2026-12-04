// 원천 목록 화면(`/sources`, admin 명세 "화면", 티켓 19). 화면을 jsdom 에 그리고 HTTP 만 MSW 가 받는다. 종류 글자, 상태, 일정,
// 읽는 중과 빈 목록과 읽지 못함의 갈래, 지우거나 복구하는 중의 표시, 지운 원천의 복구, 거르기, 5초 주기를 본다.

import { act, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, test, vi } from "vitest";
import { api, network, problem } from "../../testing/network";
import { renderPage } from "../../testing/render";
import { signedIn } from "../../testing/session";
import { serveSources } from "../../testing/sourceServer";
import { aPushSource, aRecord, aSource, at } from "../../testing/sources";
import { SourcesPage } from "./SourcesPage";

function rowOf(name: string): HTMLElement {
  const table = screen.getByRole("table", { name: "원천" });
  const link = within(table).getByRole("link", { name });
  const row = link.closest("tr");
  if (row === null) {
    throw new Error(`${name} 의 줄이 없다`);
  }
  return row;
}

const SCENE = [
  aSource({
    name: "nas-manuals",
    last_sync: aRecord({ status: "failed", failure_code: "source_unreadable" }),
  }),
  aSource({
    name: "nas-handbook",
    schedule: "0 */6 * * *",
    last_sync: aRecord({ status: "running", started_at: at(11, 26, 19, 26), finished_at: null }),
  }),
  aSource({ name: "nas-policies", schedule: "0 3 * * 1", paused: true, next_run_at: null }),
  aPushSource("groupware-push"),
  aPushSource("upload", 12),
];

describe("원천 목록", () => {
  test("표의 머리 칸 일곱과 원천마다 한 줄이 선다", async () => {
    signedIn();
    serveSources({ sources: SCENE });

    renderPage(<SourcesPage />);

    const table = await screen.findByRole("table", { name: "원천" });
    const heads = within(table)
      .getAllByRole("columnheader")
      .map((head) => head.textContent);
    expect(heads).toEqual(["이름", "종류", "상태", "일정", "마지막 동기화", "다음 실행", "문서"]);
    expect(within(table).getAllByRole("row")).toHaveLength(1 + SCENE.length);
  });

  test("종류는 서버 폴더, 수집 API, 파일 올리기로 보인다", async () => {
    signedIn();
    serveSources({ sources: SCENE });

    renderPage(<SourcesPage />);
    await screen.findByRole("table", { name: "원천" });

    expect(within(rowOf("nas-manuals")).getByText("서버 폴더")).toBeTruthy();
    expect(within(rowOf("groupware-push")).getByText("수집 API")).toBeTruthy();
    expect(within(rowOf("upload")).getByText("파일 올리기")).toBeTruthy();
  });

  test("가져오는 원천은 상태와 일정과 마지막 동기화와 다음 실행과 문서 수를 보인다", async () => {
    signedIn();
    serveSources({ sources: SCENE });

    renderPage(<SourcesPage />);
    await screen.findByRole("table", { name: "원천" });

    const manuals = within(rowOf("nas-manuals"));
    expect(manuals.getByText("실패")).toBeTruthy();
    expect(manuals.getByText("매일 02:00")).toBeTruthy();
    expect(manuals.getByText("11-26 17:36")).toBeTruthy();
    expect(manuals.getByText("11-27 02:00")).toBeTruthy();
    expect(manuals.getByText("1,104")).toBeTruthy();
    expect(within(rowOf("nas-handbook")).getByText("6시간마다")).toBeTruthy();
    expect(within(rowOf("nas-policies")).getByText("일시 중지")).toBeTruthy();
    expect(within(rowOf("nas-policies")).getByText("매주 월요일 03:00")).toBeTruthy();
  });

  test("밀어 넣는 원천은 동기화 없음과 없음이 선다", async () => {
    signedIn();
    serveSources({ sources: SCENE });

    renderPage(<SourcesPage />);
    await screen.findByRole("table", { name: "원천" });

    const upload = within(rowOf("upload"));
    expect(upload.getByText("동기화 없음")).toBeTruthy();
    expect(upload.getAllByText("없음")).toHaveLength(3);
    expect(upload.getByText("12")).toBeTruthy();
  });

  test("돌고 있는 동기화는 몇 분째인지 보인다", async () => {
    signedIn();
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(2026, 10, 26, 19, 38, 30));
    serveSources({ sources: SCENE });

    renderPage(<SourcesPage />);
    await screen.findByRole("table", { name: "원천" });

    expect(within(rowOf("nas-handbook")).getByText("동기화 중")).toBeTruthy();
    expect(within(rowOf("nas-handbook")).getByText("12분째 동기화 중")).toBeTruthy();
    vi.useRealTimers();
  });

  test("원천의 이름은 그 원천의 화면으로 가는 링크다", async () => {
    signedIn();
    serveSources({ sources: SCENE });

    renderPage(<SourcesPage />);
    await screen.findByRole("table", { name: "원천" });

    expect(within(rowOf("nas-manuals")).getByRole("link").getAttribute("href")).toBe(
      "/sources/nas-manuals",
    );
  });
});

describe("취소하는 중과 취소됨", () => {
  test("취소 표시가 있고 도는 동기화는 취소하는 중이다", async () => {
    signedIn();
    serveSources({
      sources: [
        aSource({
          last_sync: aRecord({
            status: "running",
            finished_at: null,
            cancel_requested_at: at(11, 26, 19, 30),
          }),
        }),
      ],
    });

    renderPage(<SourcesPage />);
    await screen.findByRole("table", { name: "원천" });

    expect(within(rowOf("nas-manuals")).getByText("취소하는 중")).toBeTruthy();
  });

  test("취소한 동기화가 마지막이면 취소됨이다", async () => {
    signedIn();
    serveSources({
      sources: [
        aSource({ last_sync: aRecord({ status: "failed", failure_code: "sync_cancelled" }) }),
      ],
    });

    renderPage(<SourcesPage />);
    await screen.findByRole("table", { name: "원천" });

    expect(within(rowOf("nas-manuals")).getByText("취소됨")).toBeTruthy();
  });
});

describe("읽는 동안과 읽은 뒤의 갈래", () => {
  test("읽는 동안에는 읽는 중을 보이고 표는 없다", async () => {
    signedIn();
    let release: () => void = () => undefined;
    const held = new Promise<void>((resolve) => {
      release = resolve;
    });
    network.use(
      http.get(api("/admin/sources"), async () => {
        await held;
        return HttpResponse.json({ sources: SCENE });
      }),
    );

    renderPage(<SourcesPage />);

    expect(await screen.findByRole("progressbar", { name: "원천을 읽는 중" })).toBeTruthy();
    expect(screen.queryByRole("table", { name: "원천" })).toBeNull();
    release();
    expect(await screen.findByRole("table", { name: "원천" })).toBeTruthy();
  });

  test("원천이 하나도 없으면 빈 목록의 말을 보인다", async () => {
    signedIn();
    serveSources({ sources: [] });

    renderPage(<SourcesPage />);

    expect(await screen.findByText("아직 원천이 없습니다.")).toBeTruthy();
    expect(screen.queryByRole("table", { name: "원천" })).toBeNull();
  });

  test("한 번도 읽지 못한 채 실패하면 까닭을 알리고 표는 없다", async () => {
    signedIn();
    network.use(
      http.get(api("/admin/sources"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }),
      ),
    );

    renderPage(<SourcesPage />);

    const alert = await screen.findByRole("status");
    expect(alert.textContent).toContain("값을 새로 읽지 못했습니다");
    expect(alert.textContent).toContain("서버에 문제가 생겼습니다.");
    expect(screen.queryByRole("table", { name: "원천" })).toBeNull();
    expect(screen.queryByRole("progressbar")).toBeNull();
  });
});

describe("지우는 중과 복구하는 중", () => {
  // 지우기를 요청하면 지운 표시가 붙고, 복구를 요청하면 지운 표시가 걷힌다(서버의 실제 모양).
  const deleting = aSource({
    name: "nas-manuals",
    deleted_at: at(11, 26, 9, 0),
    change: {
      kind: "delete",
      job_id: "0190f2c1-0000-7000-8000-0000000000c1",
      status: "running",
      remaining_documents: 412,
    },
  });
  const restoring = aSource({
    name: "nas-archive",
    change: {
      kind: "restore",
      job_id: "0190f2c1-0000-7000-8000-0000000000c2",
      status: "queued",
      remaining_documents: 87,
    },
  });

  test("지우는 중이면 지우는 중 배지와 남은 문서 수를 보인다", async () => {
    signedIn();
    serveSources({ sources: [deleting] });

    renderPage(<SourcesPage />);
    await screen.findByRole("table", { name: "원천" });

    const row = within(rowOf("nas-manuals"));
    expect(row.getByText("지우는 중")).toBeTruthy();
    expect(row.getByText("남은 문서 412건")).toBeTruthy();
    expect(
      screen.getByRole("progressbar", { name: "nas-manuals: 지우는 중, 남은 문서 412건" }),
    ).toBeTruthy();
  });

  test("지운 원천이라도 복구하는 중이면 스위치를 켜지 않아도 보인다", async () => {
    signedIn();
    serveSources({ sources: [restoring] });

    renderPage(<SourcesPage />);
    await screen.findByRole("table", { name: "원천" });

    const row = within(rowOf("nas-archive"));
    expect(row.getByText("복구하는 중")).toBeTruthy();
    expect(row.getByText("남은 문서 87건")).toBeTruthy();
    expect(
      screen.getByRole("progressbar", { name: "nas-archive: 복구하는 중, 남은 문서 87건" }),
    ).toBeTruthy();
  });
});

describe("지운 원천", () => {
  const gone = aSource({
    name: "nas-archive",
    deleted_at: at(11, 12, 9, 0),
    documents: { total: 87, failed: 0, skipped: 0 },
  });

  test("스위치를 켜야 보이고 지운 날과 복구 단추가 선다", async () => {
    signedIn();
    serveSources({ sources: [aSource(), gone] });
    const user = userEvent.setup();
    renderPage(<SourcesPage />);
    await screen.findByRole("table", { name: "원천" });
    expect(screen.queryByRole("link", { name: "nas-archive" })).toBeNull();

    await user.click(screen.getByRole("switch", { name: "지운 원천도 보기" }));

    const row = within(rowOf("nas-archive"));
    expect(row.getByText("임시 삭제")).toBeTruthy();
    expect(row.getByText(/11-12에\s*지웠습니다/)).toBeTruthy();
    expect(row.getByRole("button", { name: "nas-archive 복구" })).toBeTruthy();
  });

  test("복구를 누르면 복구 요청을 보내고 다시 읽는다", async () => {
    signedIn();
    const server = serveSources({ sources: [aSource(), gone] });
    const user = userEvent.setup();
    renderPage(<SourcesPage />);
    await screen.findByRole("table", { name: "원천" });
    await user.click(screen.getByRole("switch", { name: "지운 원천도 보기" }));
    const readsBefore = server.reads();

    await user.click(screen.getByRole("button", { name: "nas-archive 복구" }));

    await expect
      .poll(() => server.calls)
      .toEqual([{ method: "POST", path: "/api/v1/admin/sources/nas-archive/restore", body: null }]);
    await expect.poll(() => server.reads()).toBeGreaterThan(readsBefore);
  });

  test("복구가 거절되면 사람의 말로 알린다", async () => {
    signedIn();
    serveSources({ sources: [gone] });
    network.use(
      http.post(api("/admin/sources/:name/restore"), () =>
        HttpResponse.json(problem("source_retention_expired", "기간", 409), { status: 409 }),
      ),
    );
    const user = userEvent.setup();
    renderPage(<SourcesPage />);
    await user.click(await screen.findByRole("switch", { name: "지운 원천도 보기" }));

    await user.click(screen.getByRole("button", { name: "nas-archive 복구" }));

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("원천을 복구하지 못했습니다");
    expect(alert.textContent).toContain("보관 기간이 지나 복구할 수 없습니다.");
  });
});

describe("거르기", () => {
  test("이름으로 거른다", async () => {
    signedIn();
    serveSources({ sources: SCENE });
    const user = userEvent.setup();
    renderPage(<SourcesPage />);
    await screen.findByRole("table", { name: "원천" });

    await user.type(screen.getByRole("textbox", { name: "이름" }), "hand");

    expect(screen.getByRole("link", { name: "nas-handbook" })).toBeTruthy();
    expect(screen.queryByRole("link", { name: "nas-manuals" })).toBeNull();
  });

  test("종류와 상태로 거른다", async () => {
    signedIn();
    serveSources({ sources: SCENE });
    const user = userEvent.setup();
    renderPage(<SourcesPage />);
    await screen.findByRole("table", { name: "원천" });

    await user.selectOptions(screen.getByRole("combobox", { name: "종류" }), "수집 API");
    expect(screen.getAllByRole("link").map((link) => link.textContent)).toContain("groupware-push");
    expect(screen.queryByRole("link", { name: "nas-manuals" })).toBeNull();

    await user.selectOptions(screen.getByRole("combobox", { name: "종류" }), "모든 종류");
    await user.selectOptions(screen.getByRole("combobox", { name: "상태" }), "실패");
    expect(screen.getByRole("link", { name: "nas-manuals" })).toBeTruthy();
    expect(screen.queryByRole("link", { name: "nas-handbook" })).toBeNull();
  });

  test("맞는 원천이 없으면 그렇게 알린다", async () => {
    signedIn();
    serveSources({ sources: SCENE });
    const user = userEvent.setup();
    renderPage(<SourcesPage />);
    await screen.findByRole("table", { name: "원천" });

    await user.type(screen.getByRole("textbox", { name: "이름" }), "zzz");

    expect(screen.getByText("조건에 맞는 원천이 없습니다.")).toBeTruthy();
  });
});

describe("다시 읽는 주기", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  async function elapse(ms: number): Promise<void> {
    await act(async () => {
      await vi.advanceTimersByTimeAsync(ms);
    });
  }

  test("도는 동기화가 있으면 5초마다 읽는다", async () => {
    vi.useFakeTimers({
      toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval", "Date"],
    });
    signedIn();
    const server = serveSources({ sources: SCENE });
    renderPage(<SourcesPage />);
    await elapse(100);
    const first = server.reads();

    await elapse(5_000);

    expect(server.reads()).toBe(first + 1);
  });

  test("지우는 작업이 있어도 5초마다 읽는다", async () => {
    vi.useFakeTimers({
      toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval", "Date"],
    });
    signedIn();
    const server = serveSources({
      sources: [
        aSource({
          deleted_at: at(11, 26, 9, 0),
          change: {
            kind: "delete",
            job_id: "0190f2c1-0000-7000-8000-0000000000c1",
            status: "queued",
            remaining_documents: 3,
          },
        }),
      ],
    });
    renderPage(<SourcesPage />);
    await elapse(100);
    const first = server.reads();

    await elapse(5_000);

    expect(server.reads()).toBe(first + 1);
  });

  test("도는 것이 없으면 5초가 지나도 읽지 않는다", async () => {
    vi.useFakeTimers({
      toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval", "Date"],
    });
    signedIn();
    const server = serveSources({ sources: [aSource()] });
    renderPage(<SourcesPage />);
    await elapse(100);
    const first = server.reads();

    await elapse(5_000);

    expect(server.reads()).toBe(first);
  });
});
