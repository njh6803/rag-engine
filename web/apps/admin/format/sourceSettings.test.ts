import { describe, expect, test } from "vitest";
import { aSource } from "../testing/sources";
import { draftOf } from "./schedule";
import { changeOf, patternsOf, settingsOf } from "./sourceSettings";

describe("제외 패턴을 줄로 나눈다", () => {
  test("한 줄에 하나씩이고 빈 줄과 앞뒤 공백은 버린다", () => {
    expect(patternsOf("**/~$*\n  **/임시/**  \n\n*.tmp\n")).toEqual([
      "**/~$*",
      "**/임시/**",
      "*.tmp",
    ]);
  });

  test("윈도우 줄바꿈도 같다", () => {
    expect(patternsOf("a\r\nb")).toEqual(["a", "b"]);
  });

  test("비었으면 패턴이 없다", () => {
    expect(patternsOf("")).toEqual([]);
    expect(patternsOf("  \n \n")).toEqual([]);
  });
});

describe("원천의 설정을 양식의 값으로 바꾼다", () => {
  test("폴더, 제외 패턴 글, 일정의 틀이 채워진다", () => {
    const value = settingsOf(
      aSource({
        config: { folder: "manuals" },
        exclude_patterns: ["a", "b"],
        schedule: "0 2 * * *",
      }),
    );
    expect(value.folder).toBe("manuals");
    expect(value.excludeText).toBe("a\nb");
    expect(value.schedule).toEqual(draftOf("0 2 * * *"));
  });

  test("값이 없는 칸은 비어 있다", () => {
    const value = settingsOf(aSource({ config: null, exclude_patterns: null, schedule: null }));
    expect(value.folder).toBe("");
    expect(value.excludeText).toBe("");
    expect(value.schedule.kind).toBe("none");
  });
});

describe("바뀐 칸만 보낸다", () => {
  const source = aSource({
    config: { folder: "manuals" },
    exclude_patterns: ["a"],
    schedule: "0 2 * * *",
  });

  test("아무것도 바꾸지 않았으면 바뀐 칸이 없다", () => {
    expect(changeOf(source, settingsOf(source))).toEqual({});
  });

  test("폴더만 바꾸면 폴더만 보낸다", () => {
    expect(changeOf(source, { ...settingsOf(source), folder: "handbook" })).toEqual({
      folder: "handbook",
    });
  });

  test("제외 패턴만 바꾸면 그 목록만 보낸다", () => {
    expect(changeOf(source, { ...settingsOf(source), excludeText: "a\nb" })).toEqual({
      excludePatterns: ["a", "b"],
    });
  });

  test("제외 패턴을 모두 지우면 빈 목록을 보낸다", () => {
    expect(changeOf(source, { ...settingsOf(source), excludeText: "" })).toEqual({
      excludePatterns: [],
    });
  });

  test("일정을 없애면 null 을 보낸다", () => {
    const value = settingsOf(source);
    expect(changeOf(source, { ...value, schedule: { ...value.schedule, kind: "none" } })).toEqual({
      schedule: null,
    });
  });

  test("일정을 바꾸면 새 표현식을 보낸다", () => {
    const value = settingsOf(source);
    expect(
      changeOf(source, { ...value, schedule: { ...value.schedule, kind: "daily", dailyHour: 4 } }),
    ).toEqual({ schedule: "0 4 * * *" });
  });

  test("직접 쓴 표현식이 저장된 것과 같으면 바뀐 칸이 아니다", () => {
    const custom = aSource({ schedule: "30 2 * * *" });
    expect(changeOf(custom, settingsOf(custom))).toEqual({});
  });

  test("틀에서 고른 일정이 저장된 표현식과 같은 글이 되면 바뀐 칸이 아니다", () => {
    const value = settingsOf(source);
    expect(
      changeOf(source, {
        ...value,
        schedule: { ...value.schedule, kind: "cron", cron: "0 2 * * *" },
      }),
    ).toEqual({});
  });

  test("일정이 없던 원천에서 일정 없음을 그대로 두면 바뀐 칸이 아니다", () => {
    const none = aSource({ schedule: null });
    expect(changeOf(none, settingsOf(none))).toEqual({});
  });
});
