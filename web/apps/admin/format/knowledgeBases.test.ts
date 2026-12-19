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
  groupsText,
  initialForm,
  isEmbeddingChanged,
  isGone,
  issuesOf,
  knowledgeBaseHref,
  MAX_TOKENS_RULE,
  minScoreOf,
  minScoreText,
  MIN_SCORE_NEEDS_RERANKER,
  MIN_SCORE_RULE,
  NAME_TAKEN,
  OVERLAP_RULE,
  RERANKER_NOT_INSTALLED,
  reindexWarningText,
  requestOf,
  type KnowledgeBaseForm,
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

describe("minScoreText와 currentVersionText", () => {
  test("최소 점수가 비면 비어 있음, 현재 판이 없으면 아직 없음이다", () => {
    expect(minScoreText(null)).toBe("비어 있음");
    expect(minScoreText(0.3)).toBe("0.3");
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
    expect(text).toContain("설치의 임베딩 모델이 바뀌었습니다");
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

  test("현재 판이 없으면 지금의 색인 버전 문장이 붙지 않는다", () => {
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
