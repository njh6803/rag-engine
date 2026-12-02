import { describe, expect, test } from "vitest";
import {
  describeSchedule,
  draftOf,
  expressionOf,
  HOUR_CHOICES,
  INTERVAL_CHOICES,
  WEEKDAY_CHOICES,
  type ScheduleDraft,
} from "./schedule";

function drafted(changes: Partial<ScheduleDraft>): ScheduleDraft {
  return { ...draftOf(null), ...changes };
}

describe("일정 표현식을 사람의 말로 바꾼다", () => {
  test("일정이 없으면 null 이다", () => {
    expect(describeSchedule(null)).toBeNull();
  });

  test.each([
    ["0 2 * * *", "매일 02:00", "매일 02:00에"],
    ["0 0 * * *", "매일 00:00", "매일 00:00에"],
    ["0 23 * * *", "매일 23:00", "매일 23:00에"],
    ["0 3 * * 1", "매주 월요일 03:00", "매주 월요일 03:00에"],
    ["0 18 * * 0", "매주 일요일 18:00", "매주 일요일 18:00에"],
    ["*/30 * * * *", "30분마다", "30분마다"],
    ["*/5 * * * *", "5분마다", "5분마다"],
    ["0 */6 * * *", "6시간마다", "6시간마다"],
    ["0 */1 * * *", "1시간마다", "1시간마다"],
  ])("%s 는 틀의 말이다", (expression, text, phrase) => {
    expect(describeSchedule(expression)).toEqual({ text, phrase, raw: false });
  });

  test.each([
    // 앞의 0 을 뗀 꼴만 틀이다.
    "0 02 * * *",
    "00 2 * * *",
    // 분이 0 이 아니면 정시가 아니다.
    "30 2 * * *",
    "0 * * * *",
    // 요일 범위와 목록은 틀에 없다.
    "0 2 * * 1-5",
    "0 2 * * 1,3",
    "0 2 * * 7",
    // 목록에 없는 간격과 시각.
    "*/40 * * * *",
    "0 */5 * * *",
    "0 24 * * *",
    // 일이나 월을 정한 표현식.
    "0 2 1 * *",
    "0 2 * 1 *",
    // 칸 수가 다섯이 아니다.
    "0 2 * *",
    "",
  ])("%j 는 표현식 그대로 보인다", (expression) => {
    expect(describeSchedule(expression)).toEqual({
      text: expression,
      phrase: expression,
      raw: true,
    });
  });
});

describe("고른 것을 표현식으로 바꾼다", () => {
  test.each([
    [{ kind: "daily", dailyHour: 2 }, "0 2 * * *"],
    [{ kind: "daily", dailyHour: 0 }, "0 0 * * *"],
    [{ kind: "daily", dailyHour: 23 }, "0 23 * * *"],
    [{ kind: "weekly", weekday: 1, weeklyHour: 3 }, "0 3 * * 1"],
    [{ kind: "weekly", weekday: 0, weeklyHour: 18 }, "0 18 * * 0"],
    [{ kind: "interval", interval: { unit: "minutes", step: 30 } }, "*/30 * * * *"],
    [{ kind: "interval", interval: { unit: "minutes", step: 5 } }, "*/5 * * * *"],
    [{ kind: "interval", interval: { unit: "hours", step: 6 } }, "0 */6 * * *"],
    [{ kind: "interval", interval: { unit: "hours", step: 1 } }, "0 */1 * * *"],
    [{ kind: "cron", cron: "*/30 8-18 * * 1-5" }, "*/30 8-18 * * 1-5"],
    [{ kind: "none" }, null],
  ] satisfies readonly [Partial<ScheduleDraft>, string | null][])(
    "%j 는 %j 로 보낸다",
    (changes, expression) => {
      expect(expressionOf(drafted(changes))).toBe(expression);
    },
  );

  test("직접 쓴 표현식은 앞뒤 공백을 떼고 보낸다", () => {
    expect(expressionOf(drafted({ kind: "cron", cron: "  0 2 * * 1-5 " }))).toBe("0 2 * * 1-5");
  });

  test("다른 틀에 고른 값이 남아 있어도 고른 틀의 값만 쓴다", () => {
    const draft = drafted({ kind: "daily", dailyHour: 4, weekday: 3, cron: "0 1 1 * *" });
    expect(expressionOf(draft)).toBe("0 4 * * *");
  });
});

describe("저장된 표현식을 틀로 되돌린다", () => {
  test("일정이 없으면 일정 없음이다", () => {
    expect(draftOf(null).kind).toBe("none");
  });

  test.each([
    ["0 2 * * *", { kind: "daily", dailyHour: 2 }],
    ["0 3 * * 1", { kind: "weekly", weekday: 1, weeklyHour: 3 }],
    ["0 18 * * 0", { kind: "weekly", weekday: 0, weeklyHour: 18 }],
    ["*/30 * * * *", { kind: "interval", interval: { unit: "minutes", step: 30 } }],
    ["0 */6 * * *", { kind: "interval", interval: { unit: "hours", step: 6 } }],
  ] satisfies readonly [string, Partial<ScheduleDraft>][])(
    "%s 는 틀로 보인다",
    (expression, changes) => {
      expect(draftOf(expression)).toMatchObject(changes);
    },
  );

  test.each([
    // 명세가 든 보기. 틀의 꼴이 아니라 직접 쓰기로 보인다.
    "30 2 * * *",
    "0 2 * * 1-5",
    "0 * * * *",
    // 값이 화면의 목록에 없다.
    "*/40 * * * *",
    "0 */5 * * *",
    "0 24 * * *",
    // 앞의 0 이 붙은 꼴, 칸 수가 다른 꼴.
    "0 02 * * *",
    "0 2 * *",
    "",
  ])("%j 는 직접 쓰기로 그 글자 그대로 보인다", (expression) => {
    const draft = draftOf(expression);
    expect(draft.kind).toBe("cron");
    expect(draft.cron).toBe(expression);
    expect(expressionOf(draft)).toBe(expression.trim());
  });

  test("틀이 가진 모든 값은 표현식을 거쳐 같은 값으로 돌아온다", () => {
    for (const { value } of HOUR_CHOICES) {
      const daily = drafted({ kind: "daily", dailyHour: value });
      expect(draftOf(expressionOf(daily))).toMatchObject({ kind: "daily", dailyHour: value });
      for (const day of WEEKDAY_CHOICES) {
        const weekly = drafted({ kind: "weekly", weekday: day.value, weeklyHour: value });
        expect(draftOf(expressionOf(weekly))).toMatchObject({
          kind: "weekly",
          weekday: day.value,
          weeklyHour: value,
        });
      }
    }
    for (const interval of INTERVAL_CHOICES) {
      const draft = drafted({ kind: "interval", interval });
      expect(draftOf(expressionOf(draft))).toMatchObject({ kind: "interval", interval });
    }
  });
});

describe("고르는 목록", () => {
  test("시각은 정시 스물넷이다", () => {
    expect(HOUR_CHOICES).toHaveLength(24);
    expect(HOUR_CHOICES[0]).toEqual({ value: 0, label: "00:00" });
    expect(HOUR_CHOICES[23]).toEqual({ value: 23, label: "23:00" });
  });

  test("요일은 일곱이고 월요일부터 일요일까지 보이며 일요일의 값은 0이다", () => {
    expect(WEEKDAY_CHOICES.map((day) => day.label)).toEqual([
      "월요일",
      "화요일",
      "수요일",
      "목요일",
      "금요일",
      "토요일",
      "일요일",
    ]);
    expect(WEEKDAY_CHOICES.map((day) => day.value)).toEqual([1, 2, 3, 4, 5, 6, 0]);
  });

  test("간격은 한 시간이나 하루를 똑같이 나누는 값뿐이다", () => {
    expect(INTERVAL_CHOICES.map((interval) => `${String(interval.step)}${interval.unit}`)).toEqual([
      "5minutes",
      "10minutes",
      "15minutes",
      "20minutes",
      "30minutes",
      "1hours",
      "2hours",
      "3hours",
      "4hours",
      "6hours",
      "8hours",
      "12hours",
    ]);
  });
});
