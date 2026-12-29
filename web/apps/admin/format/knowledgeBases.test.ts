// 지식베이스 화면의 글을 정하는 규칙의 시험(group-kb 명세 "화면"의 오류 문장 표와 "리랭커와 최소 점수", 티켓 06). 서버의 거절이
// 칸마다의 화면 문장이 되는지, 생성 창의 칸이 요청 본문이 되는 경계(조각 최대 크기 64와 8192, 겹침은 그 절반까지, 최소 점수
// 0과 1), 재색인 경고의 문장과 든 그룹 칸의 글을 본다.

import { describe, expect, test } from "vitest";
import { failureOf, unreachable } from "../api/failure";
import {
  anInstallation,
  anInstallationWithoutReranker,
  aKnowledgeBaseDetail,
  aKnowledgeBaseGroup,
} from "../testing/knowledgeBases";
import {
  chunkingChanges,
  currentVersionText,
  editsOf,
  fixFieldsText,
  groupsText,
  initialForm,
  isDeletionOf,
  isEdited,
  isEmbeddingChanged,
  isGone,
  issuesOf,
  knowledgeBaseHref,
  MAX_TOKENS_RULE,
  minScoreEntryOf,
  minScoreFieldText,
  minScoreOf,
  MIN_SCORE_BLOCKS_SEARCH,
  MIN_SCORE_NEEDS_RERANKER,
  MIN_SCORE_RULE,
  NAME_TAKEN,
  OVERLAP_RULE,
  RERANKER_NOT_INSTALLED,
  RERANKER_ON_BUT_NOT_INSTALLED,
  reindexWarningText,
  removeGroupMessage,
  requestOf,
  rerankerSwitchOf,
  settingsFormOf,
  shownForm,
  updateRequestOf,
  type KnowledgeBaseForm,
  type SettingsForm,
} from "./knowledgeBases";
import { GROUP_DELETED, NAME_RULE } from "./groups";

const BASE = {
  type: "about:blank",
  title: "문제",
  request_id: "0190f2c1-0000-7000-8000-000000000001",
} as const;

function invalid(...locs: string[][]) {
  return failureOf(422, {
    ...BASE,
    status: 422,
    code: "validation_error",
    errors: locs.map((loc) => ({ loc: ["body", ...loc], type: "int_parsing", msg: "영어 문구" })),
  });
}

function coded(status: number, code: string) {
  return failureOf(status, { ...BASE, status, code });
}

/** 설치의 처음 값에 `overrides` 를 덮은 칸. 이름은 맞는 값을 채워 둔다. */
function form(overrides: Partial<KnowledgeBaseForm> = {}): KnowledgeBaseForm {
  return { ...initialForm(anInstallation()), name: "설비", ...overrides };
}

function issuesOfRequest(overrides: Partial<KnowledgeBaseForm>) {
  const request = requestOf(form(overrides));
  return "issues" in request ? request.issues : null;
}

describe("issuesOf", () => {
  test("칸마다의 422 는 그 칸의 규칙 문장이 되고 서버의 영어 글은 쓰지 않는다", () => {
    expect(issuesOf(invalid(["name"]))).toEqual({ name: NAME_RULE });
    expect(issuesOf(invalid(["chunking", "max_tokens"]))).toEqual({ maxTokens: MAX_TOKENS_RULE });
    expect(issuesOf(invalid(["chunking", "overlap_tokens"]))).toEqual({
      overlapTokens: OVERLAP_RULE,
    });
    expect(issuesOf(invalid(["min_score"]))).toEqual({ minScore: MIN_SCORE_RULE });
  });

  test("여러 칸이 함께 거절되면 칸마다 문장이 선다", () => {
    expect(issuesOf(invalid(["chunking", "max_tokens"], ["min_score"]))).toEqual({
      maxTokens: MAX_TOKENS_RULE,
      minScore: MIN_SCORE_RULE,
    });
  });

  test("이 화면이 모르는 칸의 422 는 칸을 가리지 못한 실패다", () => {
    expect(issuesOf(invalid(["color"]))).toEqual({
      rest: "입력한 값이 맞지 않습니다. 고쳐서 다시 하세요.",
    });
  });

  test("이름이 겹치는 409 는 이름 칸의 문장이 된다", () => {
    expect(issuesOf(coded(409, "knowledge_base_name_taken"))).toEqual({ name: NAME_TAKEN });
    expect(NAME_TAKEN).toBe("같은 이름의 지식베이스가 이미 있습니다.");
  });

  test("최소 점수가 있는데 리랭커를 끈 422 는 스위치 아래의 문장이 된다", () => {
    expect(issuesOf(coded(422, "min_score_requires_reranker"))).toEqual({
      reranker: MIN_SCORE_NEEDS_RERANKER,
    });
    expect(MIN_SCORE_NEEDS_RERANKER).toBe(
      "최소 점수 기본값이 있는 지식베이스는 리랭커를 끌 수 없습니다. 최소 점수 기본값을 비우거나 리랭커를 켜 두세요.",
    );
  });

  test("리랭커 서버가 없는 설치에서 리랭커를 쓰려는 422 는 스위치 아래의 문장이 된다", () => {
    expect(issuesOf(coded(422, "reranker_not_installed"))).toEqual({
      reranker: RERANKER_NOT_INSTALLED,
    });
    expect(RERANKER_NOT_INSTALLED).toBe("설치에 리랭커 서버가 없습니다.");
  });

  test("넣으려던 그룹이 사라진 404 는 그룹 칸의 문장이 된다", () => {
    expect(issuesOf(coded(404, "group_not_found"))).toEqual({ groups: GROUP_DELETED });
  });

  test("창을 연 사이 지식베이스가 삭제된 404 는 칸을 가리지 못한 실패다", () => {
    expect(issuesOf(coded(404, "knowledge_base_not_found"))).toEqual({
      rest: "이 지식베이스가 삭제되었습니다. 목록을 다시 확인하세요.",
    });
  });

  test("그 밖의 실패는 칸을 가리지 못한 실패로 서버의 요청 문장을 쓴다", () => {
    const issues = issuesOf(unreachable(new Error("network")));
    expect(Object.keys(issues)).toEqual(["rest"]);
  });
});

describe("removeGroupMessage", () => {
  test("창을 연 사이 지식베이스가 삭제된 404 는 정해 둔 문장이다", () => {
    expect(removeGroupMessage(coded(404, "knowledge_base_not_found"))).toBe(
      "이 지식베이스가 삭제되었습니다. 목록을 다시 확인하세요.",
    );
  });

  test("그 밖의 실패는 오류 코드마다 정해 둔 문장이고, 응답이 없었으면 서버에 닿지 못했다는 문장이다", () => {
    expect(removeGroupMessage(coded(500, "internal_error"))).toBe(
      "서버에 문제가 생겼습니다. 잠시 뒤에 다시 하세요.",
    );
    expect(removeGroupMessage(unreachable(new Error("network")))).toBe(
      "서버에 닿지 못했습니다. 잠시 뒤에 다시 하세요.",
    );
  });
});

describe("isGone", () => {
  test("없는 지식베이스의 404 만 참이다", () => {
    expect(isGone(coded(404, "knowledge_base_not_found"))).toBe(true);
    expect(isGone(coded(404, "group_not_found"))).toBe(false);
    expect(isGone(coded(500, "internal_error"))).toBe(false);
    expect(isGone(null)).toBe(false);
  });
});

describe("knowledgeBaseHref", () => {
  test("UUID 로 짠 지식베이스 하나 화면의 주소다", () => {
    expect(knowledgeBaseHref("0190f2c1-0000-7000-8000-000000000001")).toBe(
      "/knowledge-bases/0190f2c1-0000-7000-8000-000000000001",
    );
  });
});

describe("initialForm", () => {
  test("청킹의 처음 값은 설치가 정한 값이고 리랭커 서버가 있으면 스위치가 켜져 있다", () => {
    expect(initialForm(anInstallation())).toEqual({
      name: "",
      description: "",
      groups: [],
      strategy: "structure_first",
      maxTokens: "512",
      overlapTokens: "64",
      rerankerEnabled: true,
      minScore: "",
    });
  });

  test("리랭커 서버가 없는 설치에서는 스위치가 꺼져 있다", () => {
    expect(initialForm(anInstallationWithoutReranker()).rerankerEnabled).toBe(false);
  });
});

describe("minScoreOf", () => {
  test("비어 있으면 값 없음이고 0 이상 1 이하의 수는 그 수다", () => {
    expect(minScoreOf("")).toBeNull();
    expect(minScoreOf("  ")).toBeNull();
    expect(minScoreOf("0")).toBe(0);
    expect(minScoreOf("1")).toBe(1);
    expect(minScoreOf("0.3")).toBe(0.3);
    expect(minScoreOf(".5")).toBe(0.5);
  });

  test("범위를 벗어나거나 수가 아니면 맞지 않는다", () => {
    expect(minScoreOf("1.01")).toBeUndefined();
    expect(minScoreOf("2")).toBeUndefined();
    expect(minScoreOf("-0.1")).toBeUndefined();
    expect(minScoreOf("abc")).toBeUndefined();
    expect(minScoreOf("0.3.1")).toBeUndefined();
  });
});

describe("requestOf", () => {
  test("맞는 칸은 요청 본문이 된다. 이름은 앞뒤 공백을 뗀다", () => {
    expect(
      requestOf(
        form({
          name: "  설비  ",
          description: "점검",
          groups: ["g1", "g2"],
          minScore: "0.3",
        }),
      ),
    ).toEqual({
      body: {
        name: "설비",
        description: "점검",
        groups: ["g1", "g2"],
        chunking: { strategy: "structure_first", max_tokens: 512, overlap_tokens: 64 },
        reranker_enabled: true,
        min_score: 0.3,
      },
    });
  });

  test("최소 점수가 비면 본문의 값은 null 이다", () => {
    const request = requestOf(form());
    expect("body" in request && request.body.min_score).toBeNull();
  });

  test("이름이 비면 이름 규칙 문장이 선다", () => {
    expect(issuesOfRequest({ name: "   " })).toEqual({ name: NAME_RULE });
  });

  test("조각 최대 크기는 64 이상 8192 이하다", () => {
    expect(issuesOfRequest({ maxTokens: "63", overlapTokens: "0" })).toEqual({
      maxTokens: MAX_TOKENS_RULE,
    });
    expect(issuesOfRequest({ maxTokens: "64", overlapTokens: "0" })).toBeNull();
    expect(issuesOfRequest({ maxTokens: "8192", overlapTokens: "0" })).toBeNull();
    expect(issuesOfRequest({ maxTokens: "8193", overlapTokens: "0" })).toEqual({
      maxTokens: MAX_TOKENS_RULE,
    });
  });

  test("조각 최대 크기가 숫자가 아니면 맞지 않는다", () => {
    expect(issuesOfRequest({ maxTokens: "크게" })).toEqual({ maxTokens: MAX_TOKENS_RULE });
    expect(issuesOfRequest({ maxTokens: "" })).toEqual({ maxTokens: MAX_TOKENS_RULE });
    expect(issuesOfRequest({ maxTokens: "512.5" })).toEqual({ maxTokens: MAX_TOKENS_RULE });
  });

  test("겹침은 0 이상이고 조각 최대 크기의 절반 이하다", () => {
    expect(issuesOfRequest({ maxTokens: "512", overlapTokens: "256" })).toBeNull();
    expect(issuesOfRequest({ maxTokens: "512", overlapTokens: "257" })).toEqual({
      overlapTokens: OVERLAP_RULE,
    });
    expect(issuesOfRequest({ maxTokens: "513", overlapTokens: "256" })).toBeNull();
    expect(issuesOfRequest({ maxTokens: "513", overlapTokens: "257" })).toEqual({
      overlapTokens: OVERLAP_RULE,
    });
    expect(issuesOfRequest({ overlapTokens: "-1" })).toEqual({ overlapTokens: OVERLAP_RULE });
    expect(issuesOfRequest({ overlapTokens: "" })).toEqual({ overlapTokens: OVERLAP_RULE });
  });

  test("조각 최대 크기가 맞지 않으면 겹침은 숫자인지만 본다", () => {
    expect(issuesOfRequest({ maxTokens: "10", overlapTokens: "900" })).toEqual({
      maxTokens: MAX_TOKENS_RULE,
    });
  });

  test("최소 점수는 0 이상 1 이하의 수이거나 비어 있어야 한다", () => {
    expect(issuesOfRequest({ minScore: "0" })).toBeNull();
    expect(issuesOfRequest({ minScore: "1" })).toBeNull();
    expect(issuesOfRequest({ minScore: "1.5" })).toEqual({ minScore: MIN_SCORE_RULE });
    expect(issuesOfRequest({ minScore: "높음" })).toEqual({ minScore: MIN_SCORE_RULE });
  });

  test("여러 칸이 맞지 않으면 칸마다 문장이 선다", () => {
    expect(issuesOfRequest({ name: "", maxTokens: "10", minScore: "2" })).toEqual({
      name: NAME_RULE,
      maxTokens: MAX_TOKENS_RULE,
      minScore: MIN_SCORE_RULE,
    });
  });
});

describe("groupsText", () => {
  test("둘까지는 이름을 쉼표로 잇고 그 넘는 것은 외 N 으로 줄인다", () => {
    const names = (...list: string[]) => list.map((name) => aKnowledgeBaseGroup(name));
    expect(groupsText(names())).toBe("");
    expect(groupsText(names("기본"))).toBe("기본");
    expect(groupsText(names("기본", "설비"))).toBe("기본, 설비");
    expect(groupsText(names("기본", "설비", "인사"))).toBe("기본, 설비 외 1");
    expect(groupsText(names("기본", "설비", "인사", "복지", "보안"))).toBe("기본, 설비 외 3");
  });
});

describe("currentVersionText", () => {
  test("현재 버전이 없으면 아직 없음이다", () => {
    const base = aKnowledgeBaseDetail("설비");
    expect(currentVersionText(base)).toBe("3");
    expect(currentVersionText({ ...base, current_index_version: null })).toBe("아직 없음");
  });
});

describe("재색인 경고", () => {
  const base = aKnowledgeBaseDetail("설비");

  test("까닭이 없으면 경고가 없다", () => {
    expect(reindexWarningText(base)).toBeNull();
  });

  test("청킹을 바꾼 까닭에는 바뀐 값이 괄호로 붙고 지금의 색인 버전으로 답한다는 문장이 이어진다", () => {
    const changed = {
      ...base,
      reindex_reasons: ["chunking_settings_changed" as const],
      settings: {
        ...base.settings,
        chunking: { strategy: "heading", max_tokens: 768, overlap_tokens: 96 },
      },
    };
    expect(chunkingChanges(changed)).toBe("조각 최대 크기 512 → 768, 겹침 64 → 96");
    expect(reindexWarningText(changed)).toBe(
      "청킹 설정을 바꿨습니다(조각 최대 크기 512 → 768, 겹침 64 → 96). 재색인하는 동안 검색은 지금의 색인 버전 3으로 답합니다.",
    );
  });

  test("임베딩 모델이 바뀐 까닭은 검색이 어떻게 되는지까지 말하므로 지금의 색인 버전 문장이 붙지 않는다", () => {
    const text = reindexWarningText({ ...base, reindex_reasons: ["embedding_changed"] });
    expect(text).toBe(
      "설치의 임베딩 모델이 바뀌었습니다. 재색인이 끝날 때까지 이 지식베이스의 검색이 오류로 답할 수 있습니다.",
    );
    expect(text).not.toContain("지금의 색인 버전");
  });

  test("까닭이 여럿이면 정해진 차례로 이어 쓴다", () => {
    const text = reindexWarningText({
      ...base,
      reindex_reasons: ["tokenizer_changed", "embedding_changed"],
    });
    expect(text?.indexOf("임베딩 모델")).toBeLessThan(text?.indexOf("낱말 분석기") ?? -1);
  });

  test("검색이 멈춘 지식베이스는 지금의 색인 버전으로 답한다는 문장이 붙지 않는다", () => {
    const text = reindexWarningText({
      ...base,
      search_blocked: true,
      reindex_reasons: ["chunker_changed"],
    });
    expect(text).toContain("조각 나누기");
    expect(text).not.toContain("지금의 색인 버전");
  });

  test("현재 버전이 없으면 지금의 색인 버전 문장이 붙지 않는다", () => {
    const text = reindexWarningText({
      ...base,
      current_index_version: null,
      reindex_reasons: ["no_current_version"],
    });
    expect(text).toBe("아직 색인 버전이 없습니다.");
  });

  test("임베딩 모델이 바뀐 까닭을 가려낸다", () => {
    expect(isEmbeddingChanged({ reindex_reasons: ["embedding_changed"] })).toBe(true);
    expect(isEmbeddingChanged({ reindex_reasons: ["chunker_changed"] })).toBe(false);
  });
});

// ---- 설정 절(티켓 07) ----

const KNOWLEDGE_BASE = aKnowledgeBaseDetail("설비", {
  description: "설비 매뉴얼",
  settings: {
    ...aKnowledgeBaseDetail("설비").settings,
    chunking: { strategy: "structure_first", max_tokens: 512, overlap_tokens: 64 },
    reranker_enabled: true,
    min_score: 0.3,
  },
});
const BASELINE = settingsFormOf(KNOWLEDGE_BASE);

/** 읽은 값에서 `change` 만 고친 칸이 요청이 되는 결과. */
function updateOf(change: Partial<SettingsForm>) {
  return updateRequestOf(BASELINE, editsOf(BASELINE, { ...BASELINE, ...change }));
}

describe("settingsFormOf와 editsOf", () => {
  test("읽은 지식베이스가 칸의 글이 된다. 최소 점수가 없으면 빈 글이다", () => {
    expect(BASELINE).toEqual({
      name: "설비",
      description: "설비 매뉴얼",
      strategy: "structure_first",
      maxTokens: "512",
      overlapTokens: "64",
      rerankerEnabled: true,
      minScore: "0.3",
      llmExportAllowed: false,
    });
    expect(settingsFormOf({ ...KNOWLEDGE_BASE, llm_export_allowed: true }).llmExportAllowed).toBe(
      true,
    );
    expect(
      settingsFormOf({
        ...KNOWLEDGE_BASE,
        settings: { ...KNOWLEDGE_BASE.settings, min_score: null },
      }).minScore,
    ).toBe("");
  });

  test("읽은 값과 다른 칸만 고친 칸으로 담는다", () => {
    expect(editsOf(BASELINE, BASELINE)).toEqual({});
    expect(editsOf(BASELINE, { ...BASELINE, name: "설비 통합", rerankerEnabled: false })).toEqual({
      name: "설비 통합",
      rerankerEnabled: false,
    });
  });

  test("고치지 않은 칸은 마지막으로 읽은 값이 보인다. 읽은 값이 바뀌면 그 칸은 새 값이 된다", () => {
    const edits = editsOf(BASELINE, { ...BASELINE, name: "설비 통합" });
    const reread = { ...BASELINE, description: "다른 운영자가 고친 설명", name: "설비" };

    expect(shownForm(reread, edits)).toEqual({
      ...reread,
      name: "설비 통합",
    });
    expect(isEdited(edits)).toBe(true);
    expect(isEdited({})).toBe(false);
  });
});

describe("updateRequestOf", () => {
  test("고친 칸만 본문에 싣는다", () => {
    expect(updateOf({ name: "  설비 통합  " })).toEqual({ body: { name: "설비 통합" } });
    expect(updateOf({ description: "" })).toEqual({ body: { description: "" } });
    expect(updateOf({ rerankerEnabled: false })).toEqual({ body: { reranker_enabled: false } });
    expect(updateOf({ llmExportAllowed: true })).toEqual({ body: { llm_export_allowed: true } });
  });

  test("청킹은 한 값만 고쳐도 세 값을 한 묶음으로 싣는다", () => {
    expect(updateOf({ maxTokens: "768" })).toEqual({
      body: { chunking: { strategy: "structure_first", max_tokens: 768, overlap_tokens: 64 } },
    });
    expect(updateOf({ overlapTokens: "96" })).toEqual({
      body: { chunking: { strategy: "structure_first", max_tokens: 512, overlap_tokens: 96 } },
    });
  });

  test("최소 점수는 수로 싣고 비우면 null 로 싣는다", () => {
    expect(updateOf({ minScore: "0.5" })).toEqual({ body: { min_score: 0.5 } });
    expect(updateOf({ minScore: "" })).toEqual({ body: { min_score: null } });
  });

  test("고친 값이 읽은 값과 같은 수이면 싣지 않아 본문이 빈다", () => {
    expect(updateOf({ minScore: "0.30" })).toEqual({ body: {} });
    expect(updateOf({ maxTokens: "0512" })).toEqual({ body: {} });
    expect(updateOf({ name: "설비" })).toEqual({ body: {} });
  });

  test("이름이 비면 이름 규칙 문장이 서고 청킹과 최소 점수는 고친 칸만 본다", () => {
    expect(updateOf({ name: "  " })).toEqual({ issues: { name: NAME_RULE } });
    expect(updateOf({ maxTokens: "10" })).toEqual({ issues: { maxTokens: MAX_TOKENS_RULE } });
    expect(updateOf({ overlapTokens: "300" })).toEqual({ issues: { overlapTokens: OVERLAP_RULE } });
    expect(updateOf({ minScore: "2" })).toEqual({ issues: { minScore: MIN_SCORE_RULE } });
  });

  test("고치지 않은 칸의 값이 맞지 않아도 거르지 않는다(서버에서 읽은 값은 그대로 두는 값이다)", () => {
    const odd = { ...BASELINE, maxTokens: "10" };

    expect(updateRequestOf(odd, editsOf(odd, { ...odd, name: "설비 통합" }))).toEqual({
      body: { name: "설비 통합" },
    });
  });
});

describe("minScoreFieldText", () => {
  test("지수 꼴이 되는 아주 작은 값도 minScoreOf가 읽는 소수로 쓴다", () => {
    expect(minScoreFieldText(0.35)).toBe("0.35");
    expect(minScoreFieldText(0)).toBe("0");
    expect(minScoreFieldText(1e-7)).toBe("0.0000001");
    expect(minScoreOf(minScoreFieldText(1e-7))).toBe(1e-7);
  });
});

describe("isDeletionOf", () => {
  test("글자를 지우기만 한 글은 받고 다른 글을 더하거나 바꾼 글은 받지 않는다", () => {
    expect(isDeletionOf("0.3", "0.35")).toBe(true);
    expect(isDeletionOf("0.5", "0.35")).toBe(true);
    expect(isDeletionOf("", "0.35")).toBe(true);
    expect(isDeletionOf("0.35", "0.35")).toBe(true);
    expect(isDeletionOf("0.355", "0.35")).toBe(false);
    expect(isDeletionOf("0.4", "0.35")).toBe(false);
    expect(isDeletionOf("1", "0.35")).toBe(false);
  });
});

describe("리랭커 서버가 없는 설치의 칸", () => {
  test("서버가 있으면 스위치는 언제나 눌리고 글이 없다", () => {
    const installation = anInstallation();

    expect(rerankerSwitchOf(installation, true)).toEqual({ disabled: false, note: null });
    expect(rerankerSwitchOf(installation, false)).toEqual({ disabled: false, note: null });
    expect(minScoreEntryOf(installation, "0.3")).toEqual({
      disabled: false,
      clearOnly: false,
      note: null,
    });
  });

  test("꺼진 지식베이스는 꺼진 채 눌리지 않고 서버가 없다는 글이 선다", () => {
    expect(rerankerSwitchOf(anInstallationWithoutReranker(), false)).toEqual({
      disabled: true,
      note: RERANKER_NOT_INSTALLED,
    });
  });

  test("켜진 채 기억된 지식베이스는 끌 수 있고 지금은 리랭커 없이 검색한다는 글이 선다", () => {
    expect(rerankerSwitchOf(anInstallationWithoutReranker(), true)).toEqual({
      disabled: false,
      note: RERANKER_ON_BUT_NOT_INSTALLED,
    });
    expect(RERANKER_ON_BUT_NOT_INSTALLED).toBe(
      "설치에 리랭커 서버가 없어 지금은 리랭커 없이 검색합니다. 리랭커 서버를 다시 띄우면 이 설정대로 쓰입니다.",
    );
  });

  test("최소 점수가 남았으면 비울 수만 있고 검색이 멈춘 이유가 선다. 비우면 칸이 막힌다", () => {
    const installation = anInstallationWithoutReranker();

    expect(minScoreEntryOf(installation, "0.3")).toEqual({
      disabled: false,
      clearOnly: true,
      note: MIN_SCORE_BLOCKS_SEARCH,
    });
    expect(MIN_SCORE_BLOCKS_SEARCH).toBe(
      "설치에 리랭커 서버가 없어 이 값 때문에 검색이 멈춰 있습니다. 비우면 검색이 돌아옵니다.",
    );
    expect(minScoreEntryOf(installation, "")).toEqual({
      disabled: true,
      clearOnly: false,
      note: null,
    });
  });
});

describe("fixFieldsText", () => {
  test("고칠 칸의 수를 말한다. 다섯을 넘으면 숫자로 쓴다", () => {
    expect(fixFieldsText(1)).toBe("고칠 칸 하나가 있습니다.");
    expect(fixFieldsText(2)).toBe("고칠 칸 둘이 있습니다.");
    expect(fixFieldsText(5)).toBe("고칠 칸 다섯이 있습니다.");
    expect(fixFieldsText(6)).toBe("고칠 칸이 6개 있습니다.");
  });
});
