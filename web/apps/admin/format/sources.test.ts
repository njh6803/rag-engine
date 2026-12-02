import { describe, expect, test } from "vitest";
import { aPushSource, aRecord, aSource, at } from "../testing/sources";
import {
  activeOf,
  filterSources,
  folderOf,
  isActive,
  progressOf,
  recordStateOf,
  sourceKindLabel,
  sourceStateOf,
  sumOf,
} from "./sources";

describe("원천의 종류 글자", () => {
  test("서버 경로 커넥터의 가져오는 원천은 서버 폴더다", () => {
    expect(sourceKindLabel(aSource())).toBe("서버 폴더");
  });

  test("이름이 upload 인 밀어 넣는 원천은 파일 올리기다", () => {
    expect(sourceKindLabel(aPushSource("upload"))).toBe("파일 올리기");
  });

  test("그 밖의 밀어 넣는 원천은 수집 API 다", () => {
    expect(sourceKindLabel(aPushSource("groupware-push"))).toBe("수집 API");
    expect(sourceKindLabel(aPushSource("default"))).toBe("수집 API");
  });
});

describe("동기화 기록의 상태", () => {
  test("표시가 있고 running 이면 취소하는 중이다", () => {
    const record = aRecord({ status: "running", cancel_requested_at: at(11, 26, 19, 30) });

    expect(recordStateOf(record)).toBe("cancelling");
  });

  test("표시가 있어도 아직 queued 이면 대기다", () => {
    expect(
      recordStateOf(aRecord({ status: "queued", cancel_requested_at: at(11, 26, 19, 30) })),
    ).toBe("queued");
  });

  test("failure_code 가 sync_cancelled 이면 취소됨이다", () => {
    expect(recordStateOf(aRecord({ status: "failed", failure_code: "sync_cancelled" }))).toBe(
      "cancelled",
    );
  });

  test("다른 까닭으로 실패했으면 실패다", () => {
    expect(recordStateOf(aRecord({ status: "failed", failure_code: "source_unreadable" }))).toBe(
      "failed",
    );
  });

  test("그 밖에는 서버의 상태 그대로다", () => {
    expect(recordStateOf(aRecord({ status: "succeeded" }))).toBe("succeeded");
    expect(recordStateOf(aRecord({ status: "running" }))).toBe("running");
    expect(recordStateOf(aRecord({ status: "not_started" }))).toBe("not_started");
  });

  test("대기 중이거나 도는 기록만 돌고 있다", () => {
    expect(isActive(aRecord({ status: "queued" }))).toBe(true);
    expect(isActive(aRecord({ status: "running" }))).toBe(true);
    expect(isActive(aRecord({ status: "failed" }))).toBe(false);
    expect(isActive(null)).toBe(false);
  });

  test("도는 기록만 그 기록으로 돌려준다", () => {
    const running = aRecord({ status: "running" });

    expect(activeOf(running)).toBe(running);
    expect(activeOf(aRecord({ status: "succeeded" }))).toBeNull();
    expect(activeOf(null)).toBeNull();
  });
});

describe("진행 막대", () => {
  test("목록을 받기 전이면 목록을 받는 중이다", () => {
    expect(progressOf(aRecord({ status: "running", listed: null, processed: null }))).toEqual({
      kind: "listing",
    });
  });

  test("파일이 0 이면 0 으로 나누지 않고 다 찬 막대다", () => {
    expect(progressOf(aRecord({ status: "running", listed: 0, processed: 0 }))).toEqual({
      kind: "empty",
    });
  });

  test("목록이 있고 처리한 수가 있으면 처리한 수 나누기 목록이다", () => {
    expect(progressOf(aRecord({ status: "running", listed: 152, processed: 96 }))).toEqual({
      kind: "bar",
      processed: 96,
      listed: 152,
    });
  });

  test("처리한 수가 없는 옛 기록에는 막대를 그리지 않는다", () => {
    expect(progressOf(aRecord({ status: "running", listed: 152, processed: null }))).toEqual({
      kind: "none",
    });
  });
});

describe("원천의 상태", () => {
  test("지우거나 복구하는 작업이 있으면 그것이 먼저고 남은 문서 수를 든다", () => {
    const change = {
      kind: "delete",
      job_id: "0190f2c1-0000-7000-8000-0000000000c1",
      status: "running",
      remaining_documents: 412,
    } as const;

    expect(sourceStateOf(aSource({ deleted_at: at(11, 26, 9, 0), change }))).toEqual({
      kind: "deleting",
      remaining: 412,
    });
    expect(sourceStateOf(aSource({ change: { ...change, kind: "restore" } }))).toEqual({
      kind: "restoring",
      remaining: 412,
    });
  });

  test("지운 원천은 지움이다", () => {
    expect(sourceStateOf(aSource({ deleted_at: at(11, 12, 9, 0) }))).toEqual({ kind: "deleted" });
  });

  test("밀어 넣는 원천은 동기화가 없다", () => {
    expect(sourceStateOf(aPushSource("upload"))).toEqual({ kind: "push" });
  });

  test("도는 동기화가 있으면 일시 중지보다 먼저 보인다", () => {
    const running = aRecord({ status: "running" });

    expect(sourceStateOf(aSource({ paused: true, last_sync: running }))).toEqual({
      kind: "syncing",
      cancelling: false,
    });
    expect(
      sourceStateOf(
        aSource({
          last_sync: { ...running, cancel_requested_at: at(11, 26, 19, 30) },
        }),
      ),
    ).toEqual({ kind: "syncing", cancelling: true });
  });

  test("일시 중지한 원천은 마지막 결과보다 일시 중지가 먼저다", () => {
    expect(
      sourceStateOf(aSource({ paused: true, last_sync: aRecord({ status: "failed" }) })),
    ).toEqual({ kind: "paused" });
  });

  test("마지막 동기화의 결과로 실패, 취소됨, 성공, 동기화 전이 갈린다", () => {
    expect(sourceStateOf(aSource({ last_sync: aRecord({ status: "failed" }) }))).toEqual({
      kind: "failed",
    });
    expect(
      sourceStateOf(
        aSource({ last_sync: aRecord({ status: "failed", failure_code: "sync_cancelled" }) }),
      ),
    ).toEqual({ kind: "cancelled" });
    expect(sourceStateOf(aSource())).toEqual({ kind: "done" });
    expect(sourceStateOf(aSource({ last_sync: null }))).toEqual({ kind: "never" });
    expect(sourceStateOf(aSource({ last_sync: aRecord({ status: "not_started" }) }))).toEqual({
      kind: "not_started",
    });
  });
});

test("설정에서 폴더 이름을 읽고 글자가 아니면 null 이다", () => {
  expect(folderOf(aSource())).toBe("manuals");
  expect(folderOf(aSource({ config: { folder: 3 } }))).toBeNull();
  expect(folderOf(aSource({ config: null }))).toBeNull();
});

test("사유별 개수는 합쳐 센다", () => {
  expect(sumOf({ a: 2, b: 3 })).toBe(5);
  expect(sumOf({})).toBe(0);
});

describe("원천 거르기", () => {
  const live = aSource({ name: "nas-manuals" });
  const failed = aSource({ name: "nas-handbook", last_sync: aRecord({ status: "failed" }) });
  const syncing = aSource({ name: "nas-wiki", last_sync: aRecord({ status: "running" }) });
  const paused = aSource({ name: "nas-policies", paused: true });
  const upload = aPushSource("upload");
  const api = aPushSource("groupware-push");
  const gone = aSource({ name: "nas-archive", deleted_at: at(11, 12, 9, 0) });
  const deleting = aSource({
    name: "nas-old",
    deleted_at: at(11, 12, 9, 0),
    change: {
      kind: "delete",
      job_id: "0190f2c1-0000-7000-8000-0000000000c1",
      status: "running",
      remaining_documents: 3,
    },
  });
  const all = [live, failed, syncing, paused, upload, api, gone, deleting];
  const none = { name: "", kind: "all", status: "all", showDeleted: false } as const;

  const namesOf = (sources: readonly { readonly name: string }[]) => sources.map((s) => s.name);

  test("지운 원천은 스위치를 켜야 보이지만 지우는 중인 원천은 늘 보인다", () => {
    expect(namesOf(filterSources(all, none))).toEqual([
      "nas-manuals",
      "nas-handbook",
      "nas-wiki",
      "nas-policies",
      "upload",
      "groupware-push",
      "nas-old",
    ]);
    expect(namesOf(filterSources(all, { ...none, showDeleted: true }))).toContain("nas-archive");
  });

  test("이름은 대소문자를 가리지 않고 일부만 맞아도 된다", () => {
    expect(namesOf(filterSources(all, { ...none, name: "HAND" }))).toEqual(["nas-handbook"]);
  });

  test("종류로 거른다", () => {
    expect(namesOf(filterSources(all, { ...none, kind: "upload" }))).toEqual(["upload"]);
    expect(namesOf(filterSources(all, { ...none, kind: "api" }))).toEqual(["groupware-push"]);
    expect(namesOf(filterSources(all, { ...none, kind: "server" }))).toEqual([
      "nas-manuals",
      "nas-handbook",
      "nas-wiki",
      "nas-policies",
      "nas-old",
    ]);
  });

  test("상태로 거른다", () => {
    expect(namesOf(filterSources(all, { ...none, status: "failed" }))).toEqual(["nas-handbook"]);
    expect(namesOf(filterSources(all, { ...none, status: "syncing" }))).toEqual(["nas-wiki"]);
    expect(namesOf(filterSources(all, { ...none, status: "paused" }))).toEqual(["nas-policies"]);
  });
});
