// LLM 관련성 판정의 화면이 짓는 글(eval-screen 티켓 24, 명세 "화면"의 "LLM 판정과 빠진 정답 후보"). 상태 여덟, 건수, 실패의
// 까닭마다의 문장, 참고 숫자가 비었을 때의 까닭, 잠긴 까닭, "그때의 설정"의 줄을 본다.

import { describe, expect, test } from "vitest";
import type { EvaluationRun } from "../api/evaluations/runs";
import {
  agreementText,
  isActiveJudgment,
  judgeCheckboxHelp,
  judgeConfirmCount,
  judgeFailureSentence,
  judgeLockOf,
  judgeSettingText,
  judgmentCancelledSentence,
  judgmentStoppedSentence,
  judgmentSkippedSentence,
  judgeToggleText,
  lockAfterRead,
  lockNotice,
  relevantText,
} from "./evaluationJudgments";

type Judgment = EvaluationRun["judgment"];

/** 화면 시간대의 시각을 서버가 주는 꼴로 쓴다. */
const at = (month: number, day: number, hour: number, minute: number): string =>
  new Date(2026, month - 1, day, hour, minute).toISOString();

function aJudgment(overrides: Partial<Judgment> = {}): Judgment {
  return {
    status: "none",
    progress: { measured: 1140, total: 3060 },
    reason: null,
    failure_category: null,
    model: null,
    finished_at: null,
    relevant_rate: null,
    agreement_rate: null,
    candidate_count: null,
    ...overrides,
  };
}

const SAME = "평가의 지표는 그대로이고, 판정의 숫자와 빠진 정답 후보는 내지 않았습니다.";

describe("판정이 아직 끝나지 않았는지", () => {
  test("대기와 판정 중만 아직 끝나지 않았다", () => {
    const active = (
      [
        "none",
        "queued",
        "running",
        "completed",
        "failed",
        "skipped",
        "stopped",
        "cancelled",
      ] as const
    ).filter(isActiveJudgment);
    expect(active).toEqual(["queued", "running"]);
  });
});

describe("잠긴 까닭", () => {
  test("허용하지 않음이 판정기 없음보다 먼저다", () => {
    expect(judgeLockOf(false, false)).toBe("not_allowed");
    expect(judgeLockOf(false, true)).toBe("not_allowed");
    expect(judgeLockOf(true, false)).toBe("not_configured");
    expect(judgeLockOf(true, true)).toBeNull();
  });

  test("아직 읽지 못했으면 읽는 중이다", () => {
    expect(judgeLockOf(null, true)).toBe("reading");
    expect(judgeLockOf(true, null)).toBe("reading");
    // 허용하지 않는 것을 이미 알면 판정기를 기다리지 않는다.
    expect(judgeLockOf(false, null)).toBe("not_allowed");
  });

  test("결과 화면의 알림은 까닭마다 다르다", () => {
    expect(lockNotice("not_allowed", "전사 지식")).toEqual({
      title: "전사 지식 지식베이스는 LLM으로 내보내기를 허용하지 않습니다",
      body: "판정하려면 질의와 조각의 글을 설치 밖의 LLM으로 보내야 합니다. 지식베이스 설정에서 허용을 켜면 판정할 수 있습니다.",
    });
    expect(lockNotice("not_configured", "전사 지식")).toEqual({
      title: "이 설치에는 판정기가 설정되지 않았습니다",
      body: "LLM 판정에 쓸 모델과 API 키는 설치의 설정 파일이 정합니다. 설정한 뒤 서버와 작업자를 다시 띄우면 판정할 수 있습니다.",
    });
  });
});

describe("확인 창의 건수", () => {
  test("잰 질의의 수에 10을 곱한 많아야의 건수다", () => {
    expect(judgeConfirmCount(306)).toBe("많아야 3,060건(질의 306건에 10건씩)");
  });
});

describe("시작 창과 일정 창의 판정 칸의 도움말", () => {
  test("세트의 질의 수에 10을 곱한 수를 적고 예상 비용은 적지 않는다", () => {
    expect(judgeCheckboxHelp("start", null, "전사 지식", 310)).toBe(
      "위쪽 10개 조각이 질의와 관련 있는지 LLM이 봅니다. 켜면 많아야 3,100건의 질의와 조각의 글이 설치 밖의 LLM으로 나갑니다.",
    );
    expect(judgeCheckboxHelp("schedule", null, "전사 지식", 310)).toBe(
      "켜면 회차마다 많아야 3,100건의 질의와 조각의 글이 설치 밖의 LLM으로 나갑니다.",
    );
  });

  test("잠긴 까닭을 적는다", () => {
    expect(judgeCheckboxHelp("start", "not_allowed", "영업 지원", 310)).toBe(
      "영업 지원 지식베이스가 LLM으로 내보내기를 허용하지 않아 고를 수 없습니다.",
    );
    expect(judgeCheckboxHelp("start", "not_configured", "영업 지원", 310)).toBe(
      "이 설치에는 판정기가 설정되지 않아 고를 수 없습니다.",
    );
    expect(judgeCheckboxHelp("start", "unread", "영업 지원", 310)).toBe(
      "판정을 걸 수 있는지 읽지 못해 고를 수 없습니다.",
    );
  });

  test("켜져 있는 일정의 칸은 고를 수 없다는 말 대신 회차마다 건너뛴다고 적는다", () => {
    expect(judgeCheckboxHelp("schedule_on", "not_allowed", "영업 지원", 310)).toBe(
      "영업 지원 지식베이스가 LLM으로 내보내기를 허용하지 않아 회차마다 판정을 건너뜁니다.",
    );
    expect(judgeCheckboxHelp("schedule_on", "not_configured", "영업 지원", 310)).toBe(
      "이 설치에는 판정기가 설정되지 않아 회차마다 판정을 건너뜁니다.",
    );
    expect(judgeCheckboxHelp("schedule_on", "unread", "영업 지원", 310)).toBe(
      "판정을 걸 수 있는지 읽지 못했습니다.",
    );
  });
});

describe("읽기의 실패", () => {
  test("읽는 중으로 남은 것이 실패 때문이면 읽지 못한 것이다", () => {
    expect(lockAfterRead("reading", new Error("서버"))).toBe("unread");
    expect(lockAfterRead("reading", null)).toBe("reading");
    // 앞서 읽은 값이 있으면 다시 읽기가 실패해도 그 값을 쓴다.
    expect(lockAfterRead("not_allowed", new Error("서버"))).toBe("not_allowed");
    expect(lockAfterRead(null, new Error("서버"))).toBeNull();
  });
});

describe("끝나지 않고 남은 판정의 문장", () => {
  test("멈춤은 허용이 꺼진 것과 판정한 수를 적는다", () => {
    expect(judgmentStoppedSentence({ measured: 1140, total: 3060 })).toBe(
      "LLM으로 내보내기 허용이 꺼져 판정을 멈췄습니다. 3,060건 중 1,140건을 판정했고, 받은 판정은 남아 있습니다.",
    );
  });

  test("취소됨은 판정한 수를 적는다", () => {
    expect(judgmentCancelledSentence({ measured: 1140, total: 3060 })).toBe(
      "판정을 취소했습니다. 3,060건 중 1,140건을 판정했고, 받은 판정은 남아 있습니다.",
    );
  });

  test("건너뜀은 누가 걸어 두었는지와 까닭을 적는다", () => {
    expect(judgmentSkippedSentence("llm_export_not_allowed", "schedule", "전사 지식")).toBe(
      "일정은 판정까지 하도록 정해져 있지만, 평가가 끝났을 때 전사 지식 지식베이스의 LLM으로 내보내기 허용이 꺼져 있었습니다. 평가의 지표는 그대로입니다.",
    );
    expect(judgmentSkippedSentence("judge_not_configured", "account", "전사 지식")).toBe(
      "평가를 시작할 때 판정까지 걸었지만, 평가가 끝났을 때 판정기가 설정되어 있지 않았습니다. 평가의 지표는 그대로입니다.",
    );
  });
});

describe("판정 실패의 까닭마다의 문장", () => {
  const sentence = (
    reason: Judgment["reason"],
    failure_category: Judgment["failure_category"] = null,
  ): string => judgeFailureSentence(aJudgment({ status: "failed", reason, failure_category }));

  test.each([
    ["judge_unavailable", "no_response", "LLM이 답하지 않았습니다."],
    ["judge_rejected", "authentication", "LLM이 요청을 거절했습니다(인증 실패)."],
    ["judge_rejected", "usage_limit", "LLM이 요청을 거절했습니다(사용 한도 초과)."],
    ["judge_rejected", "other_rejection", "LLM이 요청을 거절했습니다."],
    ["judge_not_configured", null, "판정기가 설정되어 있지 않습니다."],
    [
      "evaluation_settings_changed",
      null,
      "판정기의 모델이나 지시문의 버전 번호가 판정을 걸 때와 다릅니다.",
    ],
    ["worker_lost", null, "작업자가 멈춰 판정을 마치지 못했습니다."],
    ["restore_cancelled", null, "백업 파일로 복원하면서 판정이 닫혔습니다."],
    [
      "internal_error",
      null,
      "오류로 멈췄습니다(오류 코드 internal_error). 서버 로그를 확인하세요.",
    ],
  ] as const)("%s(갈래 %s)는 그 까닭을 앞에 적고 뒤 문장은 같다", (reason, category, first) => {
    expect(sentence(reason, category)).toBe(`${first} ${SAME}`);
  });

  test("까닭마다 앞 문장이 서로 다르다", () => {
    const firsts = [
      sentence("judge_unavailable", "no_response"),
      sentence("judge_rejected", "authentication"),
      sentence("judge_rejected", "usage_limit"),
      sentence("judge_rejected", "other_rejection"),
      sentence("judge_not_configured"),
      sentence("evaluation_settings_changed"),
      sentence("worker_lost"),
      sentence("restore_cancelled"),
      sentence("internal_error"),
    ];
    expect(new Set(firsts).size).toBe(firsts.length);
  });
});

describe("참고 숫자 둘", () => {
  test("값이 있으면 셋째 자리까지 적는다", () => {
    const judged = aJudgment({ status: "completed", relevant_rate: 0.1944, agreement_rate: 0.948 });
    expect(relevantText(judged)).toEqual({ value: "0.194", reason: null });
    expect(agreementText(judged)).toEqual({ value: "0.948", reason: null });
  });

  test("값이 0이면 0%라는 값이지 비어 있는 것이 아니다", () => {
    const judged = aJudgment({ status: "completed", relevant_rate: 0, agreement_rate: 0 });
    expect(relevantText(judged)).toEqual({ value: "0.000", reason: null });
    expect(agreementText(judged)).toEqual({ value: "0.000", reason: null });
  });

  test("판정한 조각이 없으면 두 자리 모두 그렇게 적는다", () => {
    const judged = aJudgment({ status: "completed" });
    const reason = "판정한 조각이 없습니다";
    expect(relevantText(judged)).toEqual({ value: null, reason });
    expect(agreementText(judged)).toEqual({ value: null, reason });
  });

  test("판정한 조각은 있는데 기대 근거에 닿은 것이 없으면 같은 판단의 자리만 다르다", () => {
    const judged = aJudgment({ status: "completed", relevant_rate: 0.2 });
    expect(agreementText(judged)).toEqual({
      value: null,
      reason: "판정한 조각 가운데 기대 근거에 닿은 것이 없습니다",
    });
  });
});

describe("그때의 설정의 LLM 판정 줄", () => {
  const line = (judge: boolean, overrides: Partial<Judgment>): string =>
    judgeSettingText({ judge, judgment: aJudgment(overrides) });

  test("걸지 않았으면 걸지 않음이다", () => {
    expect(line(false, {})).toBe("걸지 않음");
  });

  test("걸어 둔 것과 나중에 건 것을 가린다", () => {
    expect(
      line(true, { status: "completed", model: "claude-test", finished_at: at(12, 21, 3, 50) }),
    ).toBe("걸어 둠, 판정 끝남(claude-test, 12-21 03:50)");
    expect(line(false, { status: "completed" })).toBe("나중에 걸어 판정 끝남");
    expect(line(true, { status: "skipped", reason: "llm_export_not_allowed" })).toBe(
      "걸어 둠, 건너뜀(지식베이스가 허용하지 않음)",
    );
    expect(line(true, { status: "skipped", reason: "judge_not_configured" })).toBe(
      "걸어 둠, 건너뜀(판정기가 설정되어 있지 않음)",
    );
  });

  test.each([
    ["queued", "판정 대기"],
    ["running", "판정 중"],
    ["failed", "판정 실패"],
    ["stopped", "판정 멈춤"],
    ["cancelled", "판정 취소됨"],
  ] as const)("%s 판정은 걸어 둔 것과 나중에 건 것을 가려 적는다", (status, text) => {
    expect(line(true, { status })).toBe(`걸어 둠, ${text}`);
    expect(line(false, { status })).toBe(`나중에 걸어 ${text}`);
  });

  test("짝 화면과 조건의 줄은 걸었는지만 적는다", () => {
    expect(judgeToggleText(true)).toBe("끝나면 판정");
    expect(judgeToggleText(false)).toBe("하지 않음");
  });
});
