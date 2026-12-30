// 평가 세트를 CSV 로 올리고 내려받는 화면(eval-screen 티켓 08). 첫 화면과 세트 화면의 CSV 단추, 올리는 창, 올린 뒤의 화면,
// 저장하지 않은 까닭의 화면, 내려받기를 본다. 화면을 jsdom 에 그리고 HTTP 만 MSW 가 받는다. 틀린 곳의 문장은
// `format/evaluationCsv.test.ts` 가 까닭마다 본다.

import { screen, waitFor, within } from "@testing-library/react";
import userEvent, { type UserEvent } from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, test, vi } from "vitest";
import { TEMPLATE_CSV, TEMPLATE_FILE_NAME } from "../../format/evaluationCsv";
import {
  serveEvaluations,
  type EvaluationScene,
  type ImportCounts,
} from "../../testing/evaluationServer";
import { aQuery, aSetDetail } from "../../testing/evaluations";
import { anEvaluationId } from "../../testing/ids";
import { useNodeMultipart } from "../../testing/multipart";
import { api, network, problem } from "../../testing/network";
import { renderPage } from "../../testing/render";
import { signedIn, visited } from "../../testing/session";
import { EvaluationSetPage } from "./EvaluationSetPage";
import { EvaluationsPage } from "./EvaluationsPage";

useNodeMultipart();

const SET_NAME = "사내 규정 질의";
const SET_ID = anEvaluationId("set", SET_NAME);
const EXPORT_PATH = `/api/v1/admin/evaluation-sets/${SET_ID}/export`;
const SCENE: EvaluationScene = {
  detail: aSetDetail(SET_NAME, { query_count: 310 }),
  queries: [aQuery("연차는 입사 첫해에 며칠 생기나요?")],
};

/** 그림 set-csv-done 의 수. */
const COUNTS: ImportCounts = {
  received_line_count: 356,
  query_count: 324,
  evidence_count: 356,
  document_only_evidence_count: 21,
  estimated_style_count: 118,
  needs_check: {
    query_count: 3,
    problems: [{ problem: "document_not_found", query_count: 3 }],
    knowledge_base: null,
  },
};

/** 그림 set-csv-bad 의 틀린 곳. 줄은 넷이고 틀린 곳은 다섯이다(52번 줄에 둘). */
const BAD_LINES = [
  { line: 14, column: "source", reason: "required", value: null, cells: null },
  { line: 52, column: "style", reason: "style_unknown", value: "문장", cells: null },
  { line: 52, column: "page", reason: "page_not_a_number", value: "십이", cells: null },
  { line: 118, column: "passage", reason: "passage_and_page", value: null, cells: null },
  { line: 207, column: null, reason: "cell_count_mismatch", value: null, cells: 9 },
];

const HEADER = "query,group,style,tags,source,key,passage,page\r\n";

function csv(
  name = "사내 규정 질의.csv",
  content: string | Uint8Array<ArrayBuffer> = HEADER,
): File {
  return new File([content], name, { type: "text/csv" });
}

function openList(scenes: readonly EvaluationScene[] = [SCENE], counts?: ImportCounts) {
  signedIn();
  history.replaceState(null, "", "/evaluations?tab=sets");
  const server = serveEvaluations(scenes, undefined, counts);
  renderPage(<EvaluationsPage />);
  return server;
}

function openSet(counts?: ImportCounts) {
  signedIn();
  history.replaceState(null, "", `/evaluations/sets/${SET_ID}`);
  const server = serveEvaluations([SCENE], undefined, counts);
  renderPage(<EvaluationSetPage id={SET_ID} />);
  return server;
}

/** 목록의 "CSV 올리기" 로 새 세트의 올리는 창을 연다. */
async function openNew(user: UserEvent): Promise<HTMLElement> {
  await user.click(await screen.findByRole("button", { name: "CSV 올리기" }));
  return screen.getByRole("dialog", { name: "CSV로 평가 세트 생성" });
}

/** 세트 화면의 "CSV 다시 올리기" 로 올리는 창을 연다. */
async function openAgain(user: UserEvent): Promise<HTMLElement> {
  await user.click(await screen.findByRole("button", { name: "CSV 다시 올리기" }));
  return screen.getByRole("dialog", { name: `${SET_NAME}에 CSV 올리기` });
}

async function choose(user: UserEvent, dialog: HTMLElement, file: File): Promise<void> {
  await user.upload(within(dialog).getByLabelText("올릴 CSV 파일"), file);
}

async function press(user: UserEvent, dialog: HTMLElement, name: string): Promise<void> {
  await user.click(within(dialog).getByRole("button", { name }));
}

/** 이름과 파일을 채워 새 세트를 올린다. */
async function uploadNew(user: UserEvent, file: File = csv(), name = "인사 규정"): Promise<void> {
  const dialog = await openNew(user);
  await user.type(within(dialog).getByRole("textbox", { name: "평가 세트 이름" }), name);
  await choose(user, dialog, file);
  await press(user, dialog, "올리기");
}

async function uploadAgain(user: UserEvent, file: File = csv()): Promise<void> {
  const dialog = await openAgain(user);
  await choose(user, dialog, file);
  await press(user, dialog, "올리기");
}

/** 올리기에 이 상태와 본문으로 답한다. */
function refuseImports(status: number, body: object): void {
  const answer = () => HttpResponse.json(body, { status });
  network.use(
    http.post(api("/admin/evaluation-sets/imports"), answer),
    http.post(api("/admin/evaluation-sets/:set_id/imports"), answer),
  );
}

function csvInvalid(errorCount = 5, badLineCount = 4): object {
  return {
    ...problem("csv_invalid", "CSV에 틀린 줄이 있습니다", 422),
    line_errors: BAD_LINES,
    error_count: errorCount,
    bad_line_count: badLineCount,
  };
}

/** 링크를 누른 것처럼 만든 내려받기를 받아 둔다. */
function downloads(): { readonly href: string; readonly fileName: string }[] {
  const clicked: { href: string; fileName: string }[] = [];
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (
    this: HTMLAnchorElement,
  ) {
    clicked.push({ href: this.getAttribute("href") ?? "", fileName: this.download });
  });
  return clicked;
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("첫 화면의 CSV 단추", () => {
  test("머리에 CSV 올리기가 있고, 줄의 메뉴에 내려받기와 다시 올리기가 있다", async () => {
    const clicked = downloads();
    openList();
    const user = userEvent.setup();

    expect(await screen.findByRole("button", { name: "CSV 올리기" })).toBeTruthy();
    await user.click(await screen.findByRole("button", { name: `${SET_NAME} 동작` }));
    expect(screen.getAllByRole("menuitem").map((item) => item.textContent)).toEqual([
      "이 세트로 평가 시작",
      "CSV로 내려받기",
      "CSV 다시 올리기",
      "평가 세트 삭제",
    ]);
    await user.click(screen.getByRole("menuitem", { name: "CSV로 내려받기" }));

    expect(clicked).toEqual([{ href: EXPORT_PATH, fileName: `${SET_NAME}.csv` }]);
  });

  test("줄의 메뉴에서 다시 올리면 질의 수를 적은 올리는 창이 선다", async () => {
    openList();
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: `${SET_NAME} 동작` }));
    await user.click(screen.getByRole("menuitem", { name: "CSV 다시 올리기" }));

    const dialog = screen.getByRole("dialog", { name: `${SET_NAME}에 CSV 올리기` });
    expect(within(dialog).getByRole("group", { name: "지금 있는 질의 310건을" })).toBeTruthy();
  });

  test("목록에서 연 창의 답을 받지 못하면 다시 읽은 질의 수를 적는다", async () => {
    openList();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: `${SET_NAME} 동작` }));
    await user.click(screen.getByRole("menuitem", { name: "CSV 다시 올리기" }));
    const dialog = screen.getByRole("dialog", { name: `${SET_NAME}에 CSV 올리기` });
    // 서버는 저장을 마쳤는데 답이 끊겼다. 그 뒤의 목록은 늘어난 수를 낸다.
    const { detail } = SCENE;
    network.use(
      http.post(api("/admin/evaluation-sets/:set_id/imports"), () => HttpResponse.error()),
      http.get(api("/admin/evaluation-sets"), () =>
        HttpResponse.json({
          total: 1,
          evaluation_sets: [
            {
              id: detail.id,
              name: detail.name,
              description: detail.description,
              modified_at: detail.modified_at,
              created_at: detail.created_at,
              query_count: 634,
              needs_check_count: 0,
              evaluated_knowledge_bases: [],
            },
          ],
        }),
      ),
    );
    await user.click(within(dialog).getByRole("radio", { name: "덧붙이기" }));
    await choose(user, dialog, csv());

    await press(user, dialog, "올리기");

    expect(
      await within(dialog).findByRole("group", { name: "지금 있는 질의 634건을" }),
    ).toBeTruthy();
  });

  test("삭제 창에서 먼저 CSV로 내려받을 수 있다", async () => {
    openList();
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: `${SET_NAME} 동작` }));
    await user.click(screen.getByRole("menuitem", { name: "평가 세트 삭제" }));

    const link = screen.getByRole("link", { name: "먼저 CSV로 내려받기" });
    expect(link.getAttribute("href")).toBe(EXPORT_PATH);
    expect(link.getAttribute("download")).toBe(`${SET_NAME}.csv`);
  });

  test("세트가 없으면 CSV 올리기와 CSV 양식 내려받기가 있다", async () => {
    openList([]);
    const user = userEvent.setup();

    const link = await screen.findByRole("link", { name: "CSV 양식 내려받기" });
    expect(link.getAttribute("download")).toBe(TEMPLATE_FILE_NAME);
    expect(link.getAttribute("href")).toBe(
      `data:text/csv;charset=utf-8,${encodeURIComponent(TEMPLATE_CSV)}`,
    );
    expect(screen.getByRole("button", { name: "화면에서 한 건씩 입력하기" })).toBeTruthy();
    expect(await openNew(user)).toBeTruthy();
  });
});

describe("새 세트의 올리는 창", () => {
  test("이름과 설명, 파일, 칸의 표, 양식 내려받기, 질의의 상한을 보인다", async () => {
    openList();
    const dialog = await openNew(userEvent.setup());

    expect(within(dialog).getByRole("textbox", { name: "평가 세트 이름" })).toBeTruthy();
    expect(within(dialog).getByRole("textbox", { name: /설명/u })).toBeTruthy();
    expect(within(dialog).getByText("고른 파일이 없습니다.")).toBeTruthy();
    const table = within(dialog).getByRole("table", { name: "CSV의 칸" });
    expect(within(table).getAllByRole("row")).toHaveLength(9);
    expect(
      within(dialog).getByRole("link", { name: "양식 내려받기" }).getAttribute("download"),
    ).toBe(TEMPLATE_FILE_NAME);
    expect(await within(dialog).findByText(/질의는 1,000건까지 올릴 수 있습니다/u)).toBeTruthy();
  });

  test("이름이 비면 보내지 않고 칸에 알린다", async () => {
    const server = openList();
    const user = userEvent.setup();
    const dialog = await openNew(user);
    await choose(user, dialog, csv());

    await press(user, dialog, "올리기");

    expect(
      within(dialog).getByText("이름은 1자 이상 100자 이하로 적습니다. 줄 바꿈은 쓸 수 없습니다."),
    ).toBeTruthy();
    expect(server.uploads).toEqual([]);
  });

  test("파일을 고르지 않으면 보내지 않고 알린다", async () => {
    const server = openList();
    const user = userEvent.setup();
    const dialog = await openNew(user);
    await user.type(within(dialog).getByRole("textbox", { name: "평가 세트 이름" }), "인사 규정");

    await press(user, dialog, "올리기");

    expect(within(dialog).getByRole("alert").textContent).toBe("올릴 CSV 파일을 고르세요.");
    expect(server.uploads).toEqual([]);
  });

  test("같은 이름이 있으면 이름 칸에 알린다", async () => {
    openList();
    const user = userEvent.setup();

    await uploadNew(user, csv(), SET_NAME);

    expect(await screen.findByText("같은 이름의 평가 세트가 이미 있습니다.")).toBeTruthy();
    expect(screen.getByRole("dialog", { name: "CSV로 평가 세트 생성" })).toBeTruthy();
  });

  test("서버의 답을 받지 못하면 저장됐을 수 있다고 알린다", async () => {
    openList();
    network.use(http.post(api("/admin/evaluation-sets/imports"), () => HttpResponse.error()));
    const user = userEvent.setup();

    await uploadNew(user);

    expect(
      await screen.findByText(/서버의 답을 받지 못했습니다. 저장됐을 수 있으니/u),
    ).toBeTruthy();
    expect(screen.getByRole("dialog", { name: "CSV로 평가 세트 생성" })).toBeTruthy();
  });
});

describe("올린 뒤의 화면", () => {
  test("이름과 설명과 파일을 보내고 받은 줄과 수를 보인다", async () => {
    const server = openList([SCENE], COUNTS);
    const user = userEvent.setup();
    const form = await openNew(user);
    await user.type(within(form).getByRole("textbox", { name: "평가 세트 이름" }), " 인사 규정 ");
    await user.type(within(form).getByRole("textbox", { name: /설명/u }), "인사팀");
    await choose(user, form, csv("인사.csv", `${HEADER}질의,,,,upload,a.pdf,,\r\n`));
    await press(user, form, "올리기");

    const dialog = await screen.findByRole("dialog", { name: "올렸습니다" });
    expect(server.uploads).toEqual([
      {
        path: "/api/v1/admin/evaluation-sets/imports",
        fields: { name: "인사 규정", description: "인사팀" },
        fileName: "인사.csv",
        text: `${HEADER}질의,,,,upload,a.pdf,,\r\n`,
      },
    ]);
    expect(
      within(dialog)
        .getAllByRole("term")
        .map((term) => term.textContent),
    ).toEqual(["받은 줄", "질의", "기대 근거", "서버가 채운 문체", "확인 필요"]);
    expect(
      within(dialog)
        .getAllByRole("definition")
        .map((term) => term.textContent),
    ).toEqual([
      "356줄",
      "324건",
      "356건, 그 가운데 문서만 적은 것 21건",
      "118건",
      "3건, 문서를 찾지 못함",
    ]);
    expect(
      within(dialog).getByText(
        "문서를 찾지 못한 질의도 저장했습니다. 그 문서가 들어오고 적은 글귀나 쪽이 문서에 있으면 표시가 사라집니다.",
      ),
    ).toBeTruthy();
  });

  test("닫으면 만든 세트의 화면으로 간다", async () => {
    openList([SCENE], COUNTS);
    const user = userEvent.setup();
    await uploadNew(user);

    await press(user, await screen.findByRole("dialog", { name: "올렸습니다" }), "닫기");

    expect(visited()).toEqual([`/evaluations/sets/${anEvaluationId("set", "인사 규정")}`]);
  });

  test("확인 필요 보기는 확인 필요만 거른 세트 화면으로 간다", async () => {
    openList([SCENE], COUNTS);
    const user = userEvent.setup();
    await uploadNew(user);

    await press(
      user,
      await screen.findByRole("dialog", { name: "올렸습니다" }),
      "확인 필요 3건 보기",
    );

    expect(visited()).toEqual([
      `/evaluations/sets/${anEvaluationId("set", "인사 규정")}?needs_check=true`,
    ]);
  });

  test("확인할 것이 없으면 보기 단추가 없다", async () => {
    openList();
    const user = userEvent.setup();

    await uploadNew(user);

    const dialog = await screen.findByRole("dialog", { name: "올렸습니다" });
    expect(within(dialog).queryByRole("button", { name: /보기/u })).toBeNull();
    expect(within(dialog).getAllByRole("definition").at(-1)?.textContent).toBe("0건");
  });
});

describe("있는 세트에 다시 올리기", () => {
  test("처음 고른 값은 모두 바꾸기이고 지금 질의가 삭제된다고 알린다", async () => {
    const server = openSet();
    const user = userEvent.setup();
    const form = await openAgain(user);

    const replace = within(form).getByRole("radio", { name: "모두 바꾸기" });
    expect(replace).toHaveProperty("checked", true);
    expect(
      within(form).getByText("지금 있는 질의를 삭제하고 파일의 질의만 남깁니다."),
    ).toBeTruthy();
    expect(within(form).getByText("앞의 평가와 그대로 견주기 어려워집니다")).toBeTruthy();
    await choose(user, form, csv());
    await press(user, form, "올리기");

    await screen.findByRole("dialog", { name: "올렸습니다" });
    expect(server.uploads.map((upload) => [upload.path, upload.fields])).toEqual([
      [`/api/v1/admin/evaluation-sets/${SET_ID}/imports`, { mode: "replace" }],
    ]);
  });

  test("덧붙이기를 고르면 그 값을 보낸다", async () => {
    const server = openSet();
    const user = userEvent.setup();
    const form = await openAgain(user);

    await user.click(within(form).getByRole("radio", { name: "덧붙이기" }));
    await choose(user, form, csv());
    await press(user, form, "올리기");

    await screen.findByRole("dialog", { name: "올렸습니다" });
    expect(server.uploads.map((upload) => upload.fields)).toEqual([{ mode: "append" }]);
  });

  test("닫으면 세트와 질의를 다시 읽는다", async () => {
    const server = openSet();
    const user = userEvent.setup();
    await uploadAgain(user);
    const before = server.queryReads.length;

    await press(user, await screen.findByRole("dialog", { name: "올렸습니다" }), "닫기");

    expect(screen.queryByRole("dialog")).toBeNull();
    await waitFor(() => {
      expect(server.queryReads.length).toBeGreaterThan(before);
    });
    expect(visited()).toEqual([]);
  });

  test("확인 필요 보기는 화면을 옮기지 않고 확인 필요만 거른다", async () => {
    const server = openSet(COUNTS);
    const user = userEvent.setup();
    await uploadAgain(user);

    await press(
      user,
      await screen.findByRole("dialog", { name: "올렸습니다" }),
      "확인 필요 3건 보기",
    );

    expect(screen.queryByRole("dialog")).toBeNull();
    expect(new URL(location.href).searchParams.get("needs_check")).toBe("true");
    await waitFor(() => {
      expect(server.queryReads.at(-1)?.get("needs_check")).toBe("true");
    });
  });

  test("덧붙인 뒤의 보기 단추는 수를 적지 않는다", async () => {
    openSet(COUNTS);
    const user = userEvent.setup();
    const form = await openAgain(user);
    await user.click(within(form).getByRole("radio", { name: "덧붙이기" }));
    await choose(user, form, csv());
    await press(user, form, "올리기");

    const dialog = await screen.findByRole("dialog", { name: "올렸습니다" });
    expect(within(dialog).getByRole("button", { name: "확인 필요한 질의 보기" })).toBeTruthy();
  });

  test("세트 화면의 내려받기는 세트의 이름으로 받는다", async () => {
    openSet();

    const link = await screen.findByRole("link", { name: "CSV로 내려받기" });
    expect(link.getAttribute("href")).toBe(EXPORT_PATH);
    expect(link.getAttribute("download")).toBe(`${SET_NAME}.csv`);
  });
});

describe("저장하지 않았을 때", () => {
  test("틀린 줄의 수를 머리에 적고, 틀린 곳마다 한 줄을 보인다", async () => {
    openSet();
    refuseImports(422, csvInvalid());
    const user = userEvent.setup();

    await uploadAgain(user);

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("저장하지 않았습니다. 틀린 줄이 4개 있습니다");
    expect(alert.textContent).toContain("평가 세트는 올리기 전 그대로입니다.");
    const dialog = screen.getByRole("dialog", { name: `${SET_NAME}에 CSV 올리기` });
    const table = within(dialog).getByRole("table", { name: "틀린 줄" });
    const rows = within(table)
      .getAllByRole("row")
      .slice(1)
      .map((row) =>
        within(row)
          .getAllByRole("cell")
          .map((cell) => cell.textContent),
      );
    expect(rows).toEqual([
      ["14", "source", "비어 있습니다. 원천 이름을 적으세요."],
      ["52", "style", "문장은 쓸 수 없습니다. 문장형이나 키워드형을 적거나 비우세요."],
      ["52", "page", "십이는 숫자가 아닙니다."],
      ["118", "passage", "글귀와 쪽을 함께 적었습니다. 하나만 적으세요."],
      ["207", "줄 전체", "칸이 9개입니다. 8개여야 합니다. 글귀에 쉼표가 있으면 따옴표로 감싸세요."],
    ]);
    expect(within(dialog).queryByRole("radio")).toBeNull();
    expect(within(dialog).queryByText(/처음 100곳만 보입니다/u)).toBeNull();
  });

  test("새 세트라면 생성하지 않았다고 알린다", async () => {
    openList();
    refuseImports(422, csvInvalid());

    await uploadNew(userEvent.setup());

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("평가 세트는 생성하지 않았습니다.");
  });

  test("틀린 곳이 100곳을 넘으면 모두 몇 곳인지 보인다", async () => {
    openSet();
    refuseImports(422, csvInvalid(240, 230));

    await uploadAgain(userEvent.setup());

    expect(await screen.findByText("틀린 곳이 240곳입니다. 처음 100곳만 보입니다.")).toBeTruthy();
    expect(screen.getByRole("alert").textContent).toContain("틀린 줄이 230개 있습니다");
  });

  test("고친 파일을 골라 다시 올리면 고른 방식 그대로 보낸다", async () => {
    const server = openSet();
    network.use(
      http.post(
        api("/admin/evaluation-sets/:set_id/imports"),
        () => HttpResponse.json(csvInvalid(), { status: 422 }),
        { once: true },
      ),
    );
    const user = userEvent.setup();
    const form = await openAgain(user);
    await user.click(within(form).getByRole("radio", { name: "덧붙이기" }));
    await choose(user, form, csv());
    await press(user, form, "올리기");
    await screen.findByRole("table", { name: "틀린 줄" });
    const rejected = screen.getByRole("dialog", { name: `${SET_NAME}에 CSV 올리기` });
    await choose(user, rejected, csv("고친 질의.csv"));
    expect(within(rejected).getByText("고친 질의.csv")).toBeTruthy();

    await press(user, rejected, "다시 올리기");

    await screen.findByRole("dialog", { name: "올렸습니다" });
    expect(server.uploads.map((upload) => [upload.fileName, upload.fields])).toEqual([
      ["고친 질의.csv", { mode: "append" }],
    ]);
  });

  test("상한을 넘으면 몇 건이 되는지와 상한을 보인다", async () => {
    openSet();
    refuseImports(422, {
      ...problem("too_many_queries", "질의가 너무 많습니다", 422),
      max_queries: 1000,
      excess: 240,
    });

    await uploadAgain(userEvent.setup());

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("저장하지 않았습니다. 올리면 질의가 1,240건이 됩니다");
    expect(alert.textContent).toContain("평가 세트 하나에 1,000건까지 넣을 수 있습니다.");
    expect(screen.queryByRole("table", { name: "틀린 줄" })).toBeNull();
  });

  test("글자를 읽지 못한 파일은 UTF-8 로 저장해 다시 올리라고 알린다", async () => {
    openSet();
    refuseImports(422, problem("csv_not_decodable", "글자를 읽지 못했습니다", 422));

    await uploadAgain(userEvent.setup());

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("저장하지 않았습니다. 파일의 글자를 읽지 못했습니다");
    expect(alert.textContent).toContain("엑셀에서 'CSV UTF-8'로 저장해 다시 올리세요.");
  });

  test("10MiB 를 넘는 파일은 보내지 않고 크다고 알린다", async () => {
    const server = openSet();

    await uploadAgain(userEvent.setup(), csv("큰 질의.csv", new Uint8Array(10 * 1024 * 1024 + 1)));

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("파일이 너무 커서 올릴 수 없습니다.");
    expect(server.uploads).toEqual([]);
  });

  test("서버가 크다고 거절해도 같은 문장이다", async () => {
    openSet();
    refuseImports(413, problem("upload_too_large", "파일이 큽니다", 413));

    await uploadAgain(userEvent.setup());

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("파일이 너무 커서 올릴 수 없습니다.");
  });

  test("고른 뒤에 파일이 바뀌어 읽지 못하면 다시 고르라고 알린다", async () => {
    const server = openSet();
    const changed = csv();
    Object.defineProperty(changed, "slice", {
      value: () => ({
        arrayBuffer: () => Promise.reject(new DOMException("바뀐 파일", "NotReadableError")),
      }),
    });

    await uploadAgain(userEvent.setup(), changed);

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("고른 파일을 읽지 못했습니다");
    expect(alert.textContent).toContain("'다른 파일 고르기'로 다시 고른 뒤 올리세요.");
    expect(server.uploads).toEqual([]);
  });

  test("읽지 못한 뒤에 다른 파일을 골라 다시 올리면 보낸다", async () => {
    const server = openSet();
    const changed = csv();
    Object.defineProperty(changed, "slice", {
      value: () => ({
        arrayBuffer: () => Promise.reject(new DOMException("바뀐 파일", "NotReadableError")),
      }),
    });
    const user = userEvent.setup();
    await uploadAgain(user, changed);
    await screen.findByRole("alert");
    const rejected = screen.getByRole("dialog", { name: `${SET_NAME}에 CSV 올리기` });
    await choose(user, rejected, csv("고친 질의.csv"));

    await press(user, rejected, "다시 올리기");

    await screen.findByRole("dialog", { name: "올렸습니다" });
    expect(server.uploads.map((upload) => upload.fileName)).toEqual(["고친 질의.csv"]);
  });

  test("서버의 답을 받지 못하면 세트의 질의를 다시 읽는다", async () => {
    const server = openSet();
    network.use(
      http.post(api("/admin/evaluation-sets/:set_id/imports"), () => HttpResponse.error()),
    );
    const user = userEvent.setup();
    const form = await openAgain(user);
    await choose(user, form, csv());
    const before = server.queryReads.length;

    await press(user, form, "올리기");

    expect(await within(form).findByText(/저장됐을 수 있으니/u)).toBeTruthy();
    await waitFor(() => {
      expect(server.queryReads.length).toBeGreaterThan(before);
    });
  });

  test("서버가 500을 내면 저장됐을 수 있다고 알리고 질의를 다시 읽는다", async () => {
    const server = openSet();
    network.use(
      http.post(api("/admin/evaluation-sets/:set_id/imports"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500, "req-csv1"), { status: 500 }),
      ),
    );
    const user = userEvent.setup();
    const form = await openAgain(user);
    await choose(user, form, csv());
    const before = server.queryReads.length;

    await press(user, form, "올리기");

    const alert = await within(form).findByRole("alert");
    expect(alert.textContent).toContain(
      "서버에 문제가 생겨 저장됐는지 알 수 없습니다. 평가 세트의 질의를 확인한 뒤 다시 올리세요.",
    );
    expect(alert.textContent).toContain("req-csv1");
    expect(alert.textContent).not.toContain("잠시 뒤에 다시 하세요");
    await waitFor(() => {
      expect(server.queryReads.length).toBeGreaterThan(before);
    });
  });

  test("닫으면 창이 사라진다", async () => {
    openSet();
    refuseImports(422, csvInvalid());
    const user = userEvent.setup();
    await uploadAgain(user);
    await screen.findByRole("table", { name: "틀린 줄" });

    await press(user, screen.getByRole("dialog"), "닫기");

    expect(screen.queryByRole("dialog")).toBeNull();
  });
});
