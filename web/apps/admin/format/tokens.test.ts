// 토큰 화면의 값 규칙 시험(admin 명세 "토큰", 티켓 12). 만료됨 판정, 회수한 토큰 거르기, 지식베이스 범위의 글, 발급 창의 만료
// 시각 읽기를 본다.

import { describe, expect, test } from "vitest";
import { aDeletedScope, aScope, aToken } from "../testing/tokens";
import { expiryOf, isExpired, liveTokens, pointsOnlyAtDeleted, scopeOf, scopeText } from "./tokens";

const NOW = new Date(2026, 11, 2, 12, 0, 0);

describe("isExpired", () => {
  test("만료 시각이 없으면 만료되지 않았다", () => {
    expect(isExpired(aToken({ expires_at: null }), NOW)).toBe(false);
  });

  test("만료 시각이 지났으면 만료됐다", () => {
    expect(
      isExpired(aToken({ expires_at: new Date(2026, 11, 2, 11, 59).toISOString() }), NOW),
    ).toBe(true);
  });

  test("만료 시각이 지금과 같으면 만료됐다(서버도 같은 때부터 거부한다)", () => {
    expect(isExpired(aToken({ expires_at: NOW.toISOString() }), NOW)).toBe(true);
  });

  test("만료 시각이 앞이면 만료되지 않았다", () => {
    expect(isExpired(aToken({ expires_at: new Date(2026, 11, 2, 12, 1).toISOString() }), NOW)).toBe(
      false,
    );
  });
});

describe("liveTokens", () => {
  test("회수한 토큰은 빼고 만료된 토큰은 남긴다", () => {
    const live = aToken({ name: "live" });
    const expired = aToken({ name: "expired", expires_at: new Date(2026, 0, 1).toISOString() });
    const revoked = aToken({ name: "revoked", revoked_at: new Date(2026, 10, 1).toISOString() });

    expect(liveTokens([live, revoked, expired]).map((token) => token.name)).toEqual([
      "live",
      "expired",
    ]);
  });
});

describe("scopeText", () => {
  test("범위가 비면 전부이고 있으면 이름을 쉼표로 잇는다", () => {
    expect(scopeText(aToken({ knowledge_bases: [] }))).toBe("전부");
    expect(scopeText(aToken({ knowledge_bases: [aScope("default"), aScope("wiki")] }))).toBe(
      "default, wiki",
    );
  });

  test("삭제된 지식베이스가 하나뿐이면 UUID 앞부분을 적고 다른 것과 섞이면 개수로 센다", () => {
    const gone = aDeletedScope("0193c4a3-5b24-7000-8000-000000000001");
    const other = aDeletedScope("0193c4a3-5b24-7000-8000-000000000002");

    expect(scopeText(aToken({ knowledge_bases: [gone] }))).toBe("삭제된 지식베이스 0193c4a3-5b24…");
    expect(scopeText(aToken({ knowledge_bases: [aScope("dev"), gone] }))).toBe(
      "dev, 삭제된 지식베이스 1개",
    );
    expect(scopeText(aToken({ knowledge_bases: [gone, other] }))).toBe("삭제된 지식베이스 2개");
  });
});

describe("삭제된 지식베이스만 가리키게 된 토큰", () => {
  test("범위가 빈 토큰처럼 전부로 보이지 않는다(삭제가 권한을 넓히지 않는다)", () => {
    const gone = aDeletedScope("0193c4a3-5b24-7000-8000-000000000001");
    const other = aDeletedScope("0193c4a3-5b24-7000-8000-000000000002");

    for (const scope of [[gone], [gone, other]]) {
      expect(scopeText(aToken({ knowledge_bases: scope }))).not.toContain("전부");
      expect(scopeText(aToken({ knowledge_bases: scope }))).toContain("삭제된 지식베이스");
    }
  });
});

describe("scopeOf와 pointsOnlyAtDeleted", () => {
  test("이름이 null 인 것은 삭제된 지식베이스의 UUID 로 가른다", () => {
    const gone = aDeletedScope("0193c4a3-5b24-7000-8000-000000000001");
    const token = aToken({ knowledge_bases: [aScope("dev"), gone] });

    expect(scopeOf(token)).toEqual({ names: ["dev"], deleted: [gone.id] });
    expect(pointsOnlyAtDeleted(token)).toBe(false);
  });

  test("삭제된 것만 가리키는 토큰만 아무것도 찾지 못한다고 가른다", () => {
    const gone = aDeletedScope("0193c4a3-5b24-7000-8000-000000000001");

    expect(pointsOnlyAtDeleted(aToken({ knowledge_bases: [gone] }))).toBe(true);
    expect(pointsOnlyAtDeleted(aToken({ knowledge_bases: [] }))).toBe(false);
  });
});

describe("expiryOf", () => {
  test("비어 있으면 만료 없음이다", () => {
    expect(expiryOf("", NOW)).toEqual({ kind: "none" });
    expect(expiryOf("   ", NOW)).toEqual({ kind: "none" });
  });

  test("날짜와 시각을 화면 시간대로 읽어 서버가 받는 시각으로 바꾼다", () => {
    expect(expiryOf("2027-05-31 09:30", NOW)).toEqual({
      kind: "at",
      iso: new Date(2027, 4, 31, 9, 30).toISOString(),
    });
  });

  test("날짜만 적으면 그날 00:00 이다", () => {
    expect(expiryOf("2027-05-31", NOW)).toEqual({
      kind: "at",
      iso: new Date(2027, 4, 31, 0, 0).toISOString(),
    });
  });

  test("꼴이 맞지 않으면 맞는 꼴을 알린다", () => {
    for (const text of ["내일", "2027/05/31", "2027-5-31 9:30", "2027-05-31 09:30:00"]) {
      expect(expiryOf(text, NOW)).toEqual({
        kind: "invalid",
        message: "만료 시각을 2027-05-31 00:00 꼴로 적으세요.",
      });
    }
  });

  test("없는 날짜나 시각이면 꼴이 맞지 않다고 본다", () => {
    for (const text of [
      "2027-02-31 00:00",
      "2027-13-01 00:00",
      "2027-05-00 00:00",
      "2027-05-31 24:00",
      "2027-05-31 12:60",
    ]) {
      expect(expiryOf(text, NOW).kind).toBe("invalid");
    }
  });

  test("이미 지난 시각이면 앞날을 적으라고 알린다", () => {
    expect(expiryOf("2026-12-02 11:59", NOW)).toEqual({
      kind: "invalid",
      message: "이미 지난 시각입니다. 앞날의 시각을 적으세요.",
    });
  });

  test("지금과 같은 시각도 지난 것이다(서버가 같은 때부터 거부한다)", () => {
    expect(expiryOf("2026-12-02 12:00", NOW)).toEqual({
      kind: "invalid",
      message: "이미 지난 시각입니다. 앞날의 시각을 적으세요.",
    });
  });
});
