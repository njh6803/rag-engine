import { describe, expect, test } from "vitest";
import { aDropItem, aFailureItem, aSchedule } from "../testing/evaluationSchedules";
import {
  attentionBody,
  attentionLink,
  attentionTitle,
  dropAlert,
  evaluationScheduleSentence,
  scheduleCadence,
  schedulesToDeleteText,
  thresholdHelp,
  thresholdOf,
} from "./evaluationSchedules";

describe("일정을 평가의 말로 쓴다", () => {
  test.each([
    ["0 4 * * *", "매일 04:00에 평가합니다."],
    ["0 3 * * 1", "매주 월요일 03:00에 평가합니다."],
    ["0 */12 * * *", "12시간마다 평가합니다."],
    ["0 4 1 * *", "매달 1일 04:00에 평가합니다."],
  ])("%s 의 풀이", (expression, sentence) => {
    expect(evaluationScheduleSentence(expression)).toBe(sentence);
  });

  test("말로 풀 수 없는 표현식은 풀이가 없다", () => {
    expect(evaluationScheduleSentence("*/7 1-5 * * *")).toBeNull();
  });

  test.each([
    ["0 4 * * *", "매일", false],
    ["0 3 * * 1", "매주 월요일", false],
    ["0 */6 * * *", "6시간마다", false],
    ["0 4 1 * *", "매달 1일", false],
    ["*/7 1-5 * * *", "*/7 1-5 * * *", true],
  ])("%s 의 되풀이", (expression, text, raw) => {
    expect(scheduleCadence(expression)).toEqual({ text, raw });
  });
});

describe("알리는 하락 폭", () => {
  test.each([
    ["0.02", 0.02],
    [" 0.015 ", 0.015],
    ["1", 1],
    ["0.001", 0.001],
    [".5", 0.5],
  ])("%s 는 폭이다", (text, value) => {
    expect(thresholdOf(text)).toBe(value);
  });

  test.each(["", "0", "-0.1", "1.001", "0.0001", "abc", "0.02.1", "2e-2"])(
    "%s 는 폭이 아니다",
    (text) => {
      expect(thresholdOf(text)).toBeNull();
    },
  );

  test("기준 실행의 적중률@5로 예를 든다", () => {
    expect(thresholdHelp(0.02, 0.915)).toBe(
      "적중률@5나 MRR이 기준 실행보다 이 폭 넘게 내려가면 대시보드와 이 화면에 알립니다. 폭이 0.02이고 기준 실행의 적중률@5가 0.915이면, 0.895보다 낮아졌을 때 알립니다.",
    );
  });

  test("기준 실행이 없으면 예시의 수로 같은 문장을 적는다", () => {
    expect(thresholdHelp(0.05, null)).toContain(
      "폭이 0.05이고 기준 실행의 적중률@5가 0.915이면, 0.865보다 낮아졌을 때 알립니다.",
    );
  });

  test("부동소수의 오차 없이 뺀다", () => {
    expect(thresholdHelp(0.1, 0.3)).toContain("0.200보다 낮아졌을 때");
  });

  test("기준의 값보다 폭이 크면 적중률@5로는 알리지 못한다고 적는다", () => {
    expect(thresholdHelp(0.5, 0.3)).toContain("적중률@5로는 알리지 않습니다.");
  });
});

describe("확인 필요의 두 문장", () => {
  test("떨어짐은 적중률@5가 폭을 넘게 내려갔으면 그 지표를 말한다", () => {
    const item = aDropItem();

    expect(attentionTitle(item)).toBe(
      "영업 문의 질의의 적중률@5가 기준 실행보다 0.049 떨어졌습니다",
    );
    expect(attentionBody(item, "evaluations")).toBe(
      "영업 지원 지식베이스에서 12-23 04:00에 일정으로 돌린 평가입니다. 적중률@5가 0.854에서 0.805로 내려갔고, 이 일정이 정한 폭 0.02를 넘었습니다. 합친 뒤 단계로 견줬습니다.",
    );
    expect(attentionLink(item)).toEqual({
      text: "결과 보기",
      href: `/evaluations/pairs/${item.evaluation_set_id}/${item.knowledge_base_id}`,
    });
  });

  test("대시보드의 떨어짐 문장은 두 값까지만 적는다", () => {
    expect(attentionBody(aDropItem(), "dashboard")).toBe(
      "영업 지원 지식베이스에서 12-23 04:00에 일정으로 돌린 평가입니다. 적중률@5가 0.854에서 0.805로 내려갔습니다.",
    );
  });

  test("MRR만 폭을 넘었으면 MRR을 말하고, 조사가 값의 끝소리를 따른다", () => {
    const item = aDropItem({
      stage: "rerank",
      hit_at_5: { baseline: 0.915, current: 0.895 },
      mrr: { baseline: 0.8, current: 0.72 },
    });

    expect(attentionTitle(item)).toBe("영업 문의 질의의 MRR이 기준 실행보다 0.080 떨어졌습니다");
    expect(attentionBody(item, "evaluations")).toContain(
      "MRR이 0.800에서 0.720으로 내려갔고, 이 일정이 정한 폭 0.02를 넘었습니다. 리랭크 뒤 단계로 견줬습니다.",
    );
  });

  test("실패는 몇 건에서 멈췄는지를 적고 그 실행의 화면으로 간다", () => {
    const item = aFailureItem();

    expect(attentionTitle(item)).toBe("영업 문의 질의의 평가가 실패했습니다");
    expect(attentionBody(item, "evaluations")).toBe(
      "영업 지원 지식베이스에서 12-23 04:00에 일정으로 돌린 평가입니다. 임베딩 서버가 답하지 않아 84건 중 31건에서 멈췄습니다. 다음 회차가 끝까지 돌면 이 표시가 사라집니다.",
    );
    expect(attentionBody(item, "dashboard")).toBe(attentionBody(item, "evaluations"));
    expect(attentionLink(item)).toEqual({
      text: "자세히 보기",
      href: `/evaluations/runs/${item.run_id}`,
    });
  });

  test.each([
    ["evaluation_set_empty", "평가 세트에 질의가 없어 시작하지 못했습니다."],
    ["knowledge_base_not_indexed", "색인된 버전이 없어 시작하지 못했습니다."],
    ["reranker_not_installed", "리랭커 서버가 없어 시작하지 못했습니다."],
  ] as const)("시작 확인에 걸린 회차 %s 는 건수를 적지 않는다", (code, sentence) => {
    const item = aFailureItem({ code, progress: { measured: 0, total: 0 } });

    const body = attentionBody(item, "evaluations");
    expect(body).toContain(sentence);
    expect(body).not.toContain("건에서 멈췄습니다");
  });

  test.each([
    ["reranker_unavailable", "리랭커 서버가 답하지 않아"],
    ["reranker_rejected", "리랭커 서버가 요청을 거절해"],
    ["search_copy_unavailable", "검색에 쓰는 Qdrant를 쓸 수 없어"],
    ["worker_lost", "작업자가 멈춰"],
    ["index_version_changed", "도는 사이에 색인 버전이 바뀌어"],
    ["evaluation_settings_changed", "도는 사이에 검색 설정이 바뀌어"],
    ["restore_cancelled", "백업 파일로 복원하면서 닫혀"],
    ["internal_error", "오류(internal_error)가 나서"],
  ] as const)("실패 코드 %s 의 말", (code, words) => {
    expect(attentionBody(aFailureItem({ code }), "evaluations")).toContain(
      `${words} 84건 중 31건에서 멈췄습니다.`,
    );
  });
});

/** 리랭크를 재지 않는 일정이고 그 실행은 읽은 줄에 없다. */
const ONCE_FUSED = { run: { rerank: false }, schedule: aSchedule({ rerank: false }) };

describe("떨어진 짝의 화면 알림", () => {
  test("회차 뒤에 일정을 리랭크까지 재게 고쳤으면 그 회차의 이야기로 적는다", () => {
    const measured = { run: { rerank: false }, schedule: aSchedule({ rerank: true }) };

    expect(dropAlert(aDropItem(), measured)?.body).toContain(
      "이 회차는 리랭크를 재지 않아 합친 뒤 단계로 견줬습니다.",
    );
  });

  test("떨어진 실행을 읽지 못했으면 지금 일정으로 까닭을 어림하지 않고 견준 단계만 적는다", () => {
    for (const rerank of [true, false]) {
      const body = dropAlert(aDropItem(), {
        run: undefined,
        schedule: aSchedule({ rerank }),
      })?.body;

      expect(body).toContain("합친 뒤 단계로 견줬습니다.");
      expect(body).not.toContain("리랭크를 재지 않아");
    }
  });

  test("폭을 넘은 지표를 제목에, 내려간 다른 지표를 본문에 적는다", () => {
    const item = aDropItem();

    expect(dropAlert(item, ONCE_FUSED)).toEqual({
      title: "적중률@5가 기준 실행보다 0.049 떨어졌습니다",
      body: "0.854에서 0.805로 내려가 이 일정이 정한 폭 0.02를 넘었습니다. MRR도 0.712에서 0.668로 0.044 내려갔습니다. 이 일정은 리랭크를 재지 않아 합친 뒤 단계로 견줬습니다. 다음 회차가 회복하거나 기준을 새로 정하면 이 표시가 사라집니다.",
    });
  });

  test("다른 지표가 내려가지 않았으면 그 문장이 없다", () => {
    const item = aDropItem({ mrr: { baseline: 0.712, current: 0.712 } });

    expect(dropAlert(item, ONCE_FUSED)?.body).not.toContain("MRR");
  });

  test("일정이 리랭크를 재는데 합친 뒤 단계로 견줬으면 기준 실행의 탓이다", () => {
    expect(
      dropAlert(aDropItem(), { run: { rerank: true }, schedule: aSchedule() })?.body,
    ).toContain("기준 실행이 리랭크를 재지 않아 합친 뒤 단계로 견줬습니다.");
    expect(
      dropAlert(aDropItem({ stage: "rerank" }), { run: { rerank: true }, schedule: aSchedule() })
        ?.body,
    ).toContain("리랭크 뒤 단계로 견줬습니다.");
  });

  test("실패 항목에는 떨어짐 알림이 없다", () => {
    expect(dropAlert(aFailureItem(), ONCE_FUSED)).toBeNull();
  });
});

describe("삭제 창의 함께 삭제되는 일정", () => {
  test.each([
    [{ count: 0, schedule: null }, "0건"],
    [{ count: 1, schedule: "0 3 * * 1" }, "1건, 매주 월요일 03:00"],
    [{ count: 1, schedule: "*/7 1-5 * * *" }, "1건, */7 1-5 * * *"],
    [{ count: 3, schedule: null }, "3건"],
  ])("%o", (schedules, text) => {
    expect(schedulesToDeleteText(schedules)).toBe(text);
  });
});
