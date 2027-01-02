import { describe, expect, test } from "vitest";
import {
  withCompanionParticle,
  withInstrumentParticle,
  withObjectParticle,
  withPastCopula,
  withSubjectParticle,
  withTopicParticle,
} from "./korean";

describe("이름 뒤에 함께 조사를 붙인다", () => {
  test.each([
    // 받침이 있으면 과, 없으면 와다.
    ["그룹", "그룹과"],
    ["영업 지원", "영업 지원과"],
    ["지식베이스", "지식베이스와"],
    ["개발 문서", "개발 문서와"],
  ])("%s 는 %s", (name, expected) => {
    expect(withCompanionParticle(name)).toBe(expected);
  });
});

describe("이름 뒤에 주격 조사를 붙인다", () => {
  test.each([
    // 끝소리가 받침으로 나는 영문 이름(그려 둔 보드의 보기).
    ["nas-handbook", "nas-handbook이"],
    ["shared-map", "shared-map이"],
    ["nas-admin", "nas-admin이"],
    // 끝소리가 모음으로 나는 영문 이름.
    ["nas-manuals", "nas-manuals가"],
    ["nas-policies", "nas-policies가"],
    ["nas-core", "nas-core가"],
    // 끝의 `-` 와 `_` 는 건너뛰고 그 앞의 글자로 가른다.
    ["nas-book-", "nas-book-이"],
    ["nas-core_", "nas-core_가"],
    ["nas-book_", "nas-book_이"],
    ["nas-book-_", "nas-book-_이"],
    // 숫자는 읽는 소리의 끝(0 영, 1 일, 3 삼, 6 육, 7 칠, 8 팔은 받침)으로 가른다.
    ["docs1", "docs1이"],
    ["docs2", "docs2가"],
    ["docs3", "docs3이"],
    ["docs4", "docs4가"],
    ["docs5", "docs5가"],
    ["docs6", "docs6이"],
    ["docs9", "docs9가"],
    // 한글은 끝 글자의 받침으로 가른다.
    ["규정집", "규정집이"],
    ["사내", "사내가"],
  ])("%s 는 %s", (name, expected) => {
    expect(withSubjectParticle(name)).toBe(expected);
  });
});

describe("이름 뒤에 목적격 조사를 붙인다", () => {
  test.each([
    // 받침이 있는 끝소리는 을, 없으면 를이다(계정 이름의 보기).
    ["kim.dev", "kim.dev를"],
    ["park.sre", "park.sre를"],
    ["lee.admin", "lee.admin을"],
    ["ops-team_", "ops-team_을"],
    ["e2e-a1", "e2e-a1을"],
    ["e2e-a2", "e2e-a2를"],
    ["김관리", "김관리를"],
    ["규정집", "규정집을"],
  ])("%s 는 %s", (name, expected) => {
    expect(withObjectParticle(name)).toBe(expected);
  });
});

describe("이름 뒤에 방편 조사를 붙인다", () => {
  test.each([
    // 받침이 없으면 로, 받침이 있으면 으로, ㄹ 받침은 로다.
    ["색인 버전 2", "색인 버전 2로"],
    ["색인 버전 3", "색인 버전 3으로"],
    ["색인 버전 1", "색인 버전 1로"],
    ["색인 버전 7", "색인 버전 7로"],
    ["색인 버전 8", "색인 버전 8로"],
    ["색인 버전 6", "색인 버전 6으로"],
    ["서울", "서울로"],
    ["규정집", "규정집으로"],
    ["사내", "사내로"],
    ["nas-hall", "nas-hall로"],
    ["nas-book", "nas-book으로"],
  ])("%s 는 %s", (name, expected) => {
    expect(withInstrumentParticle(name)).toBe(expected);
  });
});

describe("이름 뒤에 보조사 은(는)을 붙인다", () => {
  test.each([
    // 받침이 있으면 은, 없으면 는이다. 숫자는 읽는 소리의 끝으로 가른다.
    ["문장", "문장은"],
    ["십이", "십이는"],
    ["0", "0은"],
    ["12", "12는"],
    ["qurey", "qurey는"],
    ["col", "col은"],
  ])("%s 는 %s", (name, expected) => {
    expect(withTopicParticle(name)).toBe(expected);
  });
});

describe("이름 뒤에 지난 일의 서술(이었, 였)을 붙인다", () => {
  test.each([
    // 끝 숫자를 읽은 소리에 받침이 있으면 이었, 없으면 였이다. ㄹ 받침(1, 7, 8)도 이었이다.
    ["0.860", "0.860이었"],
    ["0.861", "0.861이었"],
    ["0.866", "0.866이었"],
    ["0.868", "0.868이었"],
    ["0.854", "0.854였"],
    ["0.862", "0.862였"],
    ["0.875", "0.875였"],
  ])("%s 는 %s", (name, expected) => {
    expect(withPastCopula(name)).toBe(expected);
  });
});
