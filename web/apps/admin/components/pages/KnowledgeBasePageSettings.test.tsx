// 지식베이스 하나 화면의 설정 절(group-kb 티켓 07, 화면 20, 21, 31). 이름, 설명, 청킹, 리랭커 사용, 최소 점수 기본값을 고쳐 저장하는
// 흐름을 본다. 저장은 고친 칸만 요청에 싣고, 거절은 그 칸 아래에 서며, 리랭커 서버가 없는 설치는 명세 "리랭커와 최소 점수"대로
// 막힌다. 화면을 jsdom 에 그리고 HTTP 만 MSW 가 받는다.

import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, test } from "vitest";
import { aKnowledgeBaseId } from "../../testing/ids";
import { serveKnowledgeBasesApi } from "../../testing/knowledgeBaseServer";
import {
  aKnowledgeBaseDetail,
  anInstallation,
  anInstallationWithoutReranker,
} from "../../testing/knowledgeBases";
import { api, network, problem } from "../../testing/network";
import { renderPage } from "../../testing/render";
import { signedIn } from "../../testing/session";
import { KnowledgeBasePage } from "./KnowledgeBasePage";

const BASE = aKnowledgeBaseDetail("설비 지식베이스", { description: "설비 매뉴얼과 점검 기록" });
// 현재 버전의 청킹(견본의 처음 값)과 설정의 청킹을 같게 두어 재색인이 필요 없는 지식베이스다. 전략은 설치가 고르게 하는 것이다.
const FILLED = {
  ...BASE,
  settings: {
    ...BASE.settings,
    chunking: { strategy: "structure_first", max_tokens: 512, overlap_tokens: 64 },
  },
};
const OTHER = aKnowledgeBaseDetail("영업 지식베이스");
const WITH_MIN_SCORE = {
  ...FILLED,
  settings: { ...FILLED.settings, min_score: 0.3 },
};
const PATH = `/api/v1/admin/knowledge-bases/${aKnowledgeBaseId("설비 지식베이스")}`;
const LLM_EXPORT_HELP =
  "켜면 검색 평가의 LLM 판정이 이 지식베이스의 조각과 질의의 글을 설치 밖의 LLM으로 보낼 수 있습니다. 끄면 새 판정을 시작할 수 없고 돌던 판정도 멈춥니다. 검색과 색인은 그대로입니다.";

function open(knowledgeBases = [FILLED, OTHER], installation = anInstallation()) {
  signedIn();
  const server = serveKnowledgeBasesApi(knowledgeBases, { installation });
  renderPage(<KnowledgeBasePage id={aKnowledgeBaseId("설비 지식베이스")} />);
  return server;
}

/** 입력 요소로 좁힌다. 타입 단언을 쓰지 않는다(헌법 원칙 II). */
function inputOf(element: HTMLElement): HTMLInputElement {
  if (!(element instanceof HTMLInputElement)) {
    throw new Error("입력 요소가 아니다");
  }
  return element;
}

function selectOf(element: HTMLElement): HTMLSelectElement {
  if (!(element instanceof HTMLSelectElement)) {
    throw new Error("고르기 요소가 아니다");
  }
  return element;
}

/** 설정 절. 읽을 때까지 기다린다. */
async function settingsSection(): Promise<HTMLElement> {
  const heading = await screen.findByRole("heading", { name: "설정" });
  const section = heading.closest("section");
  if (section === null) {
    throw new Error("설정 절이 없다");
  }
  return section;
}

describe("고치는 칸", () => {
  test("서버에서 읽은 값으로 서 있고 고치기 전에는 저장과 되돌리기를 누를 수 없다", async () => {
    open([WITH_MIN_SCORE, OTHER]);

    const section = within(await settingsSection());
    expect(inputOf(section.getByRole("textbox", { name: "이름" })).value).toBe("설비 지식베이스");
    expect(inputOf(section.getByRole("textbox", { name: /^설명/u })).value).toBe(
      "설비 매뉴얼과 점검 기록",
    );
    expect(selectOf(section.getByRole("combobox", { name: "청킹 전략" })).value).toBe(
      "structure_first",
    );
    expect(inputOf(section.getByRole("textbox", { name: "조각 최대 크기(토큰)" })).value).toBe(
      "512",
    );
    expect(inputOf(section.getByRole("textbox", { name: "겹침(토큰)" })).value).toBe("64");
    expect(inputOf(section.getByRole("switch", { name: "리랭커 사용" })).checked).toBe(true);
    expect(inputOf(section.getByRole("textbox", { name: /^최소 점수 기본값/u })).value).toBe("0.3");
    expect(inputOf(section.getByRole("switch", { name: "LLM으로 내보내기 허용" })).checked).toBe(
      false,
    );
    expect(section.getByRole("button", { name: "저장" }).hasAttribute("disabled")).toBe(true);
    expect(section.getByRole("button", { name: "되돌리기" }).hasAttribute("disabled")).toBe(true);
  });
});

describe("저장", () => {
  test("이름만 고치면 요청 본문에 이름만 싣고, 성공하면 서버가 돌려준 값을 보인다", async () => {
    const server = open();
    const user = userEvent.setup();
    const section = within(await settingsSection());

    await user.clear(section.getByRole("textbox", { name: "이름" }));
    await user.type(section.getByRole("textbox", { name: "이름" }), "설비 통합 지식베이스");
    await user.click(section.getByRole("button", { name: "저장" }));

    expect(
      await screen.findByRole("heading", { level: 1, name: "설비 통합 지식베이스" }),
    ).toBeTruthy();
    expect(server.calls).toEqual([
      { method: "PATCH", path: PATH, body: { name: "설비 통합 지식베이스" } },
    ]);
    await waitFor(() => {
      expect(section.getByRole("button", { name: "저장" }).hasAttribute("disabled")).toBe(true);
    });
  });

  test("청킹은 한 값만 고쳐도 세 값을 한 묶음으로 보내고, 저장하면 재색인 경고가 선다", async () => {
    const server = open();
    const user = userEvent.setup();
    const section = within(await settingsSection());

    await user.clear(section.getByRole("textbox", { name: "조각 최대 크기(토큰)" }));
    await user.type(section.getByRole("textbox", { name: "조각 최대 크기(토큰)" }), "768");
    expect(
      screen.getByText(/청킹을 바꾸면 조각을 다시 만들어야 합니다\. 재색인을 시작할 때까지/u),
    ).toBeTruthy();
    await user.click(section.getByRole("button", { name: "저장" }));

    expect(await screen.findByText("다시 색인해야 합니다")).toBeTruthy();
    expect(server.calls).toEqual([
      {
        method: "PATCH",
        path: PATH,
        body: { chunking: { strategy: "structure_first", max_tokens: 768, overlap_tokens: 64 } },
      },
    ]);
    expect(screen.queryByText(/저장하면 재색인 필요가 뜹니다/u)).toBeNull();
  });

  test("최소 점수 기본값을 비우고 저장하면 min_score 에 null 을 실어 값을 지운다", async () => {
    const server = open([WITH_MIN_SCORE, OTHER]);
    const user = userEvent.setup();
    const section = within(await settingsSection());

    await user.clear(section.getByRole("textbox", { name: /^최소 점수 기본값/u }));
    await user.click(section.getByRole("button", { name: "저장" }));

    await waitFor(() => {
      expect(server.calls).toEqual([{ method: "PATCH", path: PATH, body: { min_score: null } }]);
    });
    await waitFor(() => {
      expect(inputOf(section.getByRole("textbox", { name: /^최소 점수 기본값/u })).value).toBe("");
    });
  });

  test("리랭커 사용만 끄면 reranker_enabled 만 싣는다", async () => {
    const server = open();
    const user = userEvent.setup();
    const section = within(await settingsSection());

    await user.click(section.getByRole("switch", { name: "리랭커 사용" }));
    await user.click(section.getByRole("button", { name: "저장" }));

    await waitFor(() => {
      expect(server.calls).toEqual([
        { method: "PATCH", path: PATH, body: { reranker_enabled: false } },
      ]);
    });
  });

  test("LLM으로 내보내기 허용만 켜면 그 칸만 싣고 재색인이 필요하다는 안내가 서지 않는다", async () => {
    const server = open();
    const user = userEvent.setup();
    const section = within(await settingsSection());

    await user.click(section.getByRole("switch", { name: "LLM으로 내보내기 허용" }));
    expect(screen.queryByText("저장하면 재색인 필요가 뜹니다")).toBeNull();
    await user.click(section.getByRole("button", { name: "저장" }));

    await waitFor(() => {
      expect(server.calls).toEqual([
        { method: "PATCH", path: PATH, body: { llm_export_allowed: true } },
      ]);
    });
    await waitFor(() => {
      expect(section.getByRole("button", { name: "저장" }).hasAttribute("disabled")).toBe(true);
    });
    expect(inputOf(section.getByRole("switch", { name: "LLM으로 내보내기 허용" })).checked).toBe(
      true,
    );
    expect(screen.queryByText("다시 색인해야 합니다")).toBeNull();
  });

  test("켜져 있던 LLM으로 내보내기 허용을 끄면 끈 값을 싣는다", async () => {
    const server = open([{ ...FILLED, llm_export_allowed: true }, OTHER]);
    const user = userEvent.setup();
    const section = within(await settingsSection());

    const toggle = section.getByRole("switch", { name: "LLM으로 내보내기 허용" });
    expect(inputOf(toggle).checked).toBe(true);
    await user.click(toggle);
    await user.click(section.getByRole("button", { name: "저장" }));

    await waitFor(() => {
      expect(server.calls).toEqual([
        { method: "PATCH", path: PATH, body: { llm_export_allowed: false } },
      ]);
    });
  });

  test("LLM으로 내보내기 허용 스위치는 켜면 무엇이 나가는지의 글이 설명한다", async () => {
    open();
    const section = within(await settingsSection());

    const sentence = section.getByText(LLM_EXPORT_HELP);
    expect(
      section
        .getByRole("switch", { name: "LLM으로 내보내기 허용" })
        .getAttribute("aria-describedby"),
    ).toBe(sentence.id);
  });

  test("고친 값이 읽은 값과 같은 수이면 서버에 보내지 않는다(0.30 과 0.3)", async () => {
    const server = open([WITH_MIN_SCORE, OTHER]);
    const user = userEvent.setup();
    const section = within(await settingsSection());

    await user.clear(section.getByRole("textbox", { name: /^최소 점수 기본값/u }));
    await user.type(section.getByRole("textbox", { name: /^최소 점수 기본값/u }), "0.30");
    await user.click(section.getByRole("button", { name: "저장" }));

    await waitFor(() => {
      expect(section.getByRole("button", { name: "저장" }).hasAttribute("disabled")).toBe(true);
    });
    expect(server.calls).toEqual([]);
  });
});

describe("되돌리기", () => {
  test("고친 칸을 버리고 마지막으로 읽은 값으로 돌아간다. 요청은 가지 않는다", async () => {
    const server = open();
    const user = userEvent.setup();
    const section = within(await settingsSection());

    await user.type(section.getByRole("textbox", { name: "이름" }), " 고침");
    await user.click(section.getByRole("switch", { name: "리랭커 사용" }));
    await user.click(section.getByRole("button", { name: "되돌리기" }));

    expect(inputOf(section.getByRole("textbox", { name: "이름" })).value).toBe("설비 지식베이스");
    expect(inputOf(section.getByRole("switch", { name: "리랭커 사용" })).checked).toBe(true);
    expect(section.getByRole("button", { name: "저장" }).hasAttribute("disabled")).toBe(true);
    expect(server.calls).toEqual([]);
  });
});

describe("거절", () => {
  test("값이 범위를 벗어나면 보내기 전에 그 칸 아래에 말을 보이고 요청하지 않는다", async () => {
    const server = open();
    const user = userEvent.setup();
    const section = within(await settingsSection());

    await user.clear(section.getByRole("textbox", { name: "조각 최대 크기(토큰)" }));
    await user.type(section.getByRole("textbox", { name: "조각 최대 크기(토큰)" }), "10");
    await user.click(section.getByRole("button", { name: "저장" }));

    expect(await section.findByText("64 이상 8192 이하의 숫자로 적습니다.")).toBeTruthy();
    expect(section.getByText("고칠 칸 하나가 있습니다.")).toBeTruthy();
    expect(server.calls).toEqual([]);
  });

  test("이름이 겹치면 이름 칸 아래에 말을 보이고 고친 값을 그대로 둔다", async () => {
    const server = open();
    const user = userEvent.setup();
    const section = within(await settingsSection());

    await user.clear(section.getByRole("textbox", { name: "이름" }));
    await user.type(section.getByRole("textbox", { name: "이름" }), "영업 지식베이스");
    await user.click(section.getByRole("button", { name: "저장" }));

    const name = section.getByRole("textbox", { name: "이름" });
    expect(await section.findByText("같은 이름의 지식베이스가 이미 있습니다.")).toBeTruthy();
    expect(name.getAttribute("aria-invalid")).toBe("true");
    expect(inputOf(name).value).toBe("영업 지식베이스");
    expect(section.getByText("저장하지 못했습니다")).toBeTruthy();
    expect(server.calls).toHaveLength(1);
  });

  test("최소 점수 기본값이 있는데 리랭커를 끄면 스위치 아래에 말을 보이고 최소 점수 칸에 위험 테두리를 두른다", async () => {
    open([WITH_MIN_SCORE, OTHER]);
    const user = userEvent.setup();
    const section = within(await settingsSection());

    await user.click(section.getByRole("switch", { name: "리랭커 사용" }));
    await user.click(section.getByRole("button", { name: "저장" }));

    const sentence =
      "최소 점수 기본값이 있는 지식베이스는 리랭커를 끌 수 없습니다. 최소 점수 기본값을 비우거나 리랭커를 켜 두세요.";
    const message = await section.findByText(sentence);
    const toggle = section.getByRole("switch", { name: "리랭커 사용" });
    expect(toggle.getAttribute("aria-describedby")).toBe(message.closest("p")?.id);
    expect(
      section.getByRole("textbox", { name: /^최소 점수 기본값/u }).getAttribute("aria-invalid"),
    ).toBe("true");
    // 고친 값은 그대로 두어 운영자가 칸을 고쳐 다시 저장할 수 있다.
    expect(inputOf(toggle).checked).toBe(false);
  });

  test("서버가 리랭커 서버가 없다고 거절하면 스위치 아래에 그 말을 보인다", async () => {
    open();
    network.use(
      http.patch(api("/admin/knowledge-bases/:id"), () =>
        HttpResponse.json(problem("reranker_not_installed", "리랭커 서버가 없습니다", 422), {
          status: 422,
        }),
      ),
    );
    const user = userEvent.setup();
    const section = within(await settingsSection());

    await user.type(section.getByRole("textbox", { name: /^최소 점수 기본값/u }), "0.5");
    await user.click(section.getByRole("button", { name: "저장" }));

    expect(await section.findByText("설치에 리랭커 서버가 없습니다.")).toBeTruthy();
    expect(
      section.getByRole("textbox", { name: /^최소 점수 기본값/u }).getAttribute("aria-invalid"),
    ).toBe("true");
  });

  test("그사이 지식베이스가 삭제되었으면 삭제되었다고 알린다", async () => {
    open();
    network.use(
      http.patch(api("/admin/knowledge-bases/:id"), () =>
        HttpResponse.json(problem("knowledge_base_not_found", "지식베이스가 없습니다", 404), {
          status: 404,
        }),
      ),
    );
    const user = userEvent.setup();
    const section = within(await settingsSection());

    await user.type(section.getByRole("textbox", { name: "이름" }), " 고침");
    await user.click(section.getByRole("button", { name: "저장" }));

    expect(
      await section.findByText("이 지식베이스가 삭제되었습니다. 목록을 다시 확인하세요."),
    ).toBeTruthy();
  });
});

describe("리랭커 서버가 없는 설치", () => {
  const WITHOUT = anInstallationWithoutReranker();

  test("리랭커 사용이 꺼진 지식베이스는 스위치가 꺼진 채 눌리지 않고 그 사실을 보인다", async () => {
    open(
      [{ ...FILLED, settings: { ...FILLED.settings, reranker_enabled: false } }, OTHER],
      WITHOUT,
    );

    const section = within(await settingsSection());
    const toggle = inputOf(section.getByRole("switch", { name: "리랭커 사용" }));
    expect(toggle.checked).toBe(false);
    expect(toggle.disabled).toBe(true);
    expect(section.getByText("설치에 리랭커 서버가 없습니다.")).toBeTruthy();
  });

  test("리랭커 사용이 켜진 채 기억된 지식베이스는 켜진 모양으로 두고 끌 수만 있다", async () => {
    const server = open([FILLED, OTHER], WITHOUT);
    const user = userEvent.setup();
    const section = within(await settingsSection());

    const toggle = inputOf(section.getByRole("switch", { name: "리랭커 사용" }));
    expect(toggle.checked).toBe(true);
    expect(toggle.disabled).toBe(false);
    expect(
      section.getByText(
        "설치에 리랭커 서버가 없어 지금은 리랭커 없이 검색합니다. 리랭커 서버를 다시 띄우면 이 설정대로 쓰입니다.",
      ),
    ).toBeTruthy();

    await user.click(toggle);
    // 끈 뒤에는 꺼진 채 눌리지 않는다(다시 켜는 길은 되돌리기뿐이다).
    expect(toggle.checked).toBe(false);
    expect(toggle.disabled).toBe(true);
    expect(section.getByText("설치에 리랭커 서버가 없습니다.")).toBeTruthy();
    await user.click(section.getByRole("button", { name: "저장" }));

    await waitFor(() => {
      expect(server.calls).toEqual([
        { method: "PATCH", path: PATH, body: { reranker_enabled: false } },
      ]);
    });
  });

  test("최소 점수 기본값이 남았으면 비울 수만 있고 칸 아래에 검색이 멈춘 이유를 위험색으로 보인다", async () => {
    const server = open([{ ...WITH_MIN_SCORE, search_blocked: true }, OTHER], WITHOUT);
    const user = userEvent.setup();
    const section = within(await settingsSection());

    const field = inputOf(section.getByRole("textbox", { name: /^최소 점수 기본값/u }));
    const sentence = section.getByText(
      "설치에 리랭커 서버가 없어 이 값 때문에 검색이 멈춰 있습니다. 비우면 검색이 돌아옵니다.",
    );
    expect(sentence.closest("p")?.className).toContain("text-danger");
    expect(field.getAttribute("aria-invalid")).toBe("true");

    // 값을 더하는 글자는 받지 않고 지우는 글자만 받는다.
    await user.type(field, "9");
    expect(field.value).toBe("0.3");
    await user.type(field, "{Backspace}{Backspace}{Backspace}");
    expect(field.value).toBe("");
    // 비운 뒤에는 새로 적을 수 없고 위험색 글도 사라진다.
    expect(field.disabled).toBe(true);
    expect(
      section.queryByText(
        "설치에 리랭커 서버가 없어 이 값 때문에 검색이 멈춰 있습니다. 비우면 검색이 돌아옵니다.",
      ),
    ).toBeNull();

    await user.click(section.getByRole("button", { name: "저장" }));
    await waitFor(() => {
      expect(server.calls).toEqual([{ method: "PATCH", path: PATH, body: { min_score: null } }]);
    });
  });

  test("값이 남지 않은 지식베이스의 최소 점수 칸은 비어 있고 눌리지 않는다", async () => {
    open([FILLED, OTHER], WITHOUT);

    const section = within(await settingsSection());
    const field = inputOf(section.getByRole("textbox", { name: /^최소 점수 기본값/u }));
    expect(field.value).toBe("");
    expect(field.disabled).toBe(true);
  });
});
