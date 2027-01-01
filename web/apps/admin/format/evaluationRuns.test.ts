// 평가를 시작하고 지켜보는 화면이 짓는 글(eval-screen 티켓 13). 누가 시작했는지의 세 갈래, 걸린 시간, 실패의 까닭마다의 문장,
// 시작 창의 줄 서기 안내, 삭제 창의 문장을 본다.

import { describe, expect, test } from "vitest";
import {
  blockedSentences,
  cancelledSentence,
  deltaText,
  failureSentences,
  queueSentences,
  queueAheadText,
  roughDuration,
  runsToDeleteText,
  startedSentence,
  startQueueText,
  stageName,
} from "./evaluationRuns";

/** 화면 시간대의 시각을 서버가 주는 꼴로 쓴다. */
const at = (month: number, day: number, hour: number, minute: number): string =>
  new Date(2026, month - 1, day, hour, minute).toISOString();

const STARTED = at(12, 23, 9, 52);

describe("누가 시작했는지", () => {
  test("계정은 이름을 주어로 쓴다", () => {
    expect(startedSentence({ kind: "account", name: "ops-lead" }, STARTED, "running")).toBe(
      "12-23 09:52에 ops-lead가 시작했습니다.",
    );
    expect(startedSentence({ kind: "account", name: "kim.seul" }, STARTED, "running")).toBe(
      "12-23 09:52에 kim.seul이 시작했습니다.",
    );
  });

  test("대기 중이면 계정은 시작을 눌렀다고 쓴다", () => {
    expect(startedSentence({ kind: "account", name: "ops-lead" }, STARTED, "queued")).toBe(
      "12-23 09:52에 ops-lead가 시작을 눌렀습니다.",
    );
  });

  test("일정은 그때의 때를 적는다", () => {
    expect(startedSentence({ kind: "schedule", name: "0 3 * * 1" }, STARTED, "running")).toBe(
      "12-23 09:52에 일정(매주 월요일 03:00)에 따라 시작했습니다.",
    );
    expect(startedSentence({ kind: "schedule", name: "0 3 * * 1" }, STARTED, "queued")).toBe(
      "12-23 09:52에 일정(매주 월요일 03:00)에 따라 대기열에 넣었습니다.",
    );
  });

  test("틀에 없는 일정은 표현식 그대로 적는다", () => {
    expect(startedSentence({ kind: "schedule", name: "17 4 1 * *" }, STARTED, "running")).toBe(
      "12-23 09:52에 일정(17 4 1 * *)에 따라 시작했습니다.",
    );
  });

  test("관리 토큰은 토큰과 토큰의 이름을 적는다", () => {
    expect(startedSentence({ kind: "token", name: "ci-bot" }, STARTED, "queued")).toBe(
      "12-23 09:52에 토큰 ci-bot이 시작했습니다.",
    );
  });

  test("취소한 사람과 때", () => {
    expect(cancelledSentence({ kind: "account", name: "ops-lead" }, at(12, 17, 15, 52))).toBe(
      "ops-lead가 12-17 15:52에 취소했습니다",
    );
    expect(cancelledSentence({ kind: "token", name: "ci-bot" }, at(12, 17, 15, 52))).toBe(
      "토큰 ci-bot이 12-17 15:52에 취소했습니다",
    );
    expect(cancelledSentence(null, at(12, 17, 15, 52))).toBe("12-17 15:52에 취소했습니다");
  });
});

describe("걸린 시간", () => {
  test("초, 분, 시간으로 어림한 길이를 적는다", () => {
    expect(roughDuration(38)).toBe("38초");
    expect(roughDuration(60)).toBe("1분");
    expect(roughDuration(41 * 60 + 20)).toBe("41분");
    expect(roughDuration(3600 + 5 * 60)).toBe("1시간 05분");
  });
});

describe("실패의 까닭", () => {
  const run = (failure_code: string | null, changed: number | null = null) => ({
    failure_code,
    changed_index_version_number: changed,
    settings: { index_version_number: 1 },
    progress: { measured: 31, total: 84 },
  });

  test("색인이 바뀌면 앞뒤의 번호를 적는다", () => {
    const { title, body } = failureSentences(run("index_version_changed", 2));
    expect(title).toBe("평가하는 동안 색인이 바뀌어 멈췄습니다");
    expect(body).toContain("색인 버전이 1에서 2로 바뀌었습니다");
    expect(body).toContain("처음부터 잽니다");
    // 조사는 번호를 읽는 소리에 맞춘다(3은 "삼"이라 "으로").
    expect(failureSentences(run("index_version_changed", 3)).body).toContain("1에서 3으로");
  });

  test("임베딩 서버가 답하지 않으면 멈춘 자리를 적는다", () => {
    const { title, body } = failureSentences(run("embedding_unavailable"));
    expect(title).toBe("임베딩 서버가 답하지 않아 멈췄습니다");
    expect(body).toContain("84건 중 31건에서 멈췄습니다");
  });

  test.each([
    ["worker_lost", "작업자가 멈춰 평가를 마치지 못했습니다"],
    ["reranker_unavailable", "리랭커 서버가 답하지 않아 멈췄습니다"],
    ["reranker_rejected", "리랭커 서버가 요청을 거절해 멈췄습니다"],
    ["search_copy_unavailable", "검색에 쓰는 Qdrant를 쓸 수 없어 멈췄습니다"],
    ["evaluation_settings_changed", "도는 사이에 검색 설정이 바뀌어 멈췄습니다"],
    ["evaluation_set_empty", "평가 세트에 질의가 없어 시작하지 못했습니다"],
    ["knowledge_base_not_indexed", "색인된 버전이 없어 시작하지 못했습니다"],
    ["reranker_not_installed", "리랭커 서버가 없어 시작하지 못했습니다"],
    ["restore_cancelled", "백업 파일로 복원하면서 닫혔습니다"],
  ])("%s 는 제목이 따로 있다", (code, title) => {
    const found = failureSentences(run(code));
    expect(found.title).toBe(title);
    expect(found.body).not.toContain(code);
    expect(found.body).not.toBe("");
  });

  test.each([["internal_error"], ["database_unavailable"]])(
    "%s 는 코드와 함께 서버 로그를 보라고 적는다",
    (code) => {
      const found = failureSentences(run(code));
      expect(found.title).toBe("오류로 멈췄습니다");
      expect(found.body).toContain(code);
      expect(found.body).toContain("서버 로그를 확인하세요");
    },
  );
});

describe("줄 서기", () => {
  test("시작 창은 앞에 선 평가의 수와 지금 도는 수, 기다리는 수를 적는다", () => {
    expect(startQueueText(1, 1)).toEqual({
      title: "앞에 평가가 2건 있습니다",
      body: "작업자마다 평가를 한 번에 하나씩 돌립니다. 지금 도는 1건과 기다리는 1건 다음에 시작합니다.",
    });
    expect(startQueueText(1, 0)?.body).toBe(
      "작업자마다 평가를 한 번에 하나씩 돌립니다. 지금 도는 1건 다음에 시작합니다.",
    );
    expect(startQueueText(0, 3)?.body).toBe(
      "작업자마다 평가를 한 번에 하나씩 돌립니다. 기다리는 3건 다음에 시작합니다.",
    );
    expect(startQueueText(0, 0)).toBeNull();
  });

  const running = (name: string, kind: "evaluation" | "judgment" = "evaluation") => ({
    run_id: name,
    kind,
    evaluation_set_name: name,
    knowledge_base_name: "전사 지식",
    progress: { measured: 124, total: 310 },
  });

  test("대기 중의 화면은 도는 것이 하나, 여럿, 없을 때를 가른다", () => {
    expect(queueSentences({ waiting_ahead: 0, running: [running("사내 규정 질의")] })).toEqual({
      running: [
        {
          runId: "사내 규정 질의",
          name: "사내 규정 질의, 전사 지식",
          rest: "의 평가가 310건 중 124건까지 돌았습니다.",
        },
      ],
      after: "그 평가가 끝나면 이어서 시작합니다.",
    });
    const two = queueSentences({
      waiting_ahead: 0,
      running: [running("ㄱ"), running("ㄴ", "judgment")],
    });
    expect(two.running.map((line) => line.rest)).toEqual([
      "의 평가가 310건 중 124건까지 돌았습니다.",
      "의 판정이 310건 중 124건까지 돌았습니다.",
    ]);
    expect(two.after).toBe("먼저 끝나는 것이 있으면 이어서 시작합니다.");
    expect(queueSentences({ waiting_ahead: 0, running: [] })).toEqual({
      running: [],
      after:
        "지금 도는 평가가 없습니다. 이 화면이 몇 분째 그대로이면 작업자가 켜져 있는지 확인하세요.",
    });
  });

  test("앞에서 기다리는 평가가 있으면 수를 더한다", () => {
    expect(queueAheadText(2)).toBe("앞에 기다리는 평가가 2건 더 있습니다.");
    expect(queueAheadText(0)).toBeNull();
  });
});

describe("삭제 창", () => {
  test("기준 실행이 하나면 시각을, 여럿이면 수만 적는다", () => {
    expect(
      runsToDeleteText({ count: 5, baseline_count: 1, baseline_started_at: at(12, 2, 14, 10) }),
    ).toBe("5건, 기준 실행 12-02 14:10 포함");
    expect(runsToDeleteText({ count: 14, baseline_count: 3, baseline_started_at: null })).toBe(
      "14건, 기준 실행 3건 포함",
    );
    expect(runsToDeleteText({ count: 0, baseline_count: 0, baseline_started_at: null })).toBe(
      "0건",
    );
  });

  const blocker = (status: "queued" | "running", name = "영업 문의 질의") => ({
    run_id: `${name}-${status}`,
    kind: "evaluation" as const,
    evaluation_set_name: name,
    status,
    started_at: status === "running" ? at(12, 23, 9, 52) : null,
    progress: { measured: status === "running" ? 124 : 0, total: 310 },
  });

  test("도는 평가가 있으면 진행을 적고 그 평가를 취소 대상으로 고른다", () => {
    const found = blockedSentences([blocker("queued"), blocker("running")], "set");
    expect(found).toEqual({
      title: "도는 평가가 있어 삭제할 수 없습니다",
      body: "12-23 09:52에 시작한 평가가 310건 중 124건까지 돌았습니다. 먼저 취소한 뒤 삭제하세요. 대기 중이거나 도는 평가가 1건 더 있습니다.",
      target: blocker("running"),
    });
    expect(blockedSentences([blocker("running")], "knowledge-base")?.body).toBe(
      "영업 문의 질의의 평가가 310건 중 124건까지 돌았습니다. 먼저 취소한 뒤 삭제하세요.",
    );
  });

  test("대기 중인 평가만 있으면 수를 적는다", () => {
    expect(blockedSentences([blocker("queued")], "set")).toEqual({
      title: "대기 중인 평가가 1건 있습니다",
      body: "먼저 취소한 뒤 삭제하세요.",
      target: blocker("queued"),
    });
  });

  const judgment = (name = "영업 문의 질의") => ({
    run_id: `${name}-판정`,
    kind: "judgment" as const,
    evaluation_set_name: name,
    status: "completed" as const,
    started_at: at(12, 21, 3, 0),
    progress: { measured: 1140, total: 3060 },
  });

  test("도는 판정은 판정으로 적고 그 진행을 적는다", () => {
    expect(blockedSentences([judgment()], "set")).toEqual({
      title: "도는 판정이 1건 있습니다",
      body: "12-21 03:00에 시작한 평가의 판정이 3,060건 중 1,140건까지 돌았습니다. 먼저 취소한 뒤 삭제하세요.",
      target: judgment(),
    });
    expect(blockedSentences([judgment()], "knowledge-base")?.body).toBe(
      "영업 문의 질의의 판정이 3,060건 중 1,140건까지 돌았습니다. 먼저 취소한 뒤 삭제하세요.",
    );
  });

  test("판정과 평가가 함께 막으면 도는 평가를 먼저 고르고 갈래마다 센다", () => {
    const found = blockedSentences([judgment(), blocker("running")], "knowledge-base");
    expect(found?.target).toEqual(blocker("running"));
    expect(found?.body).toBe(
      "영업 문의 질의의 평가가 310건 중 124건까지 돌았습니다. 먼저 취소한 뒤 삭제하세요. 도는 판정이 1건 더 있습니다.",
    );
    expect(blockedSentences([blocker("queued"), judgment()], "set")?.title).toBe(
      "대기 중인 평가가 1건 있습니다",
    );
  });

  test("막는 것이 없으면 없다", () => {
    expect(blockedSentences([], "set")).toBeNull();
  });
});

describe("지표의 오르내림", () => {
  test("부호와 함께 셋째 자리까지 적고 방향을 고른다", () => {
    expect(deltaText(0.013)).toEqual({ direction: "up", text: "+0.013" });
    expect(deltaText(-0.049)).toEqual({ direction: "down", text: "−0.049" });
    expect(deltaText(0.0001)).toEqual({ direction: "same", text: "0.000" });
  });

  test("단계의 이름", () => {
    expect(stageName("rerank")).toBe("리랭크 뒤 단계");
    expect(stageName("fused")).toBe("합친 뒤 단계");
  });
});
