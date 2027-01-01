// 시스템 화면의 글자(diag-bundle 명세 "화면", 그려 둔 보드 sys-b, Main, sys-m)를 짓는 함수들의 시험. 가장 최근 묶음의 점검
// 결과 상자(표지 셋, `checks` 에 없는 점검, 정상인 점검을 묶은 아래 줄과 조사, 모두 정상일 때의 문장, 백틱을 고정폭으로
// 바꾸는 것)와 목록 줄의 표기(생성 방법, 크기, 시각)를 본다.

import { describe, expect, test } from "vitest";
import type { DiagnosticCheck } from "../api/diagnostics";
import {
  allOkParts,
  bundleRow,
  bundleVia,
  CHECK_ORDER,
  COMMAND_FILE_NAME_SLOT,
  COMMAND_STEPS,
  CREATING_NOTE,
  DIAGNOSTIC_COMMANDS,
  IN_PROGRESS_NOTICE,
  latestResult,
  LOG_WARNING,
  retentionNote,
  splitBackticks,
  TIMEOUT_NOTICE,
  WRITE_FAILED_NOTICE,
} from "./diagnostics";

function check(
  name: string,
  status: DiagnosticCheck["status"] = "ok",
  code = "ok",
  message = "",
): DiagnosticCheck {
  return { name, status, code, message };
}

/** 여덟 점검이 모두 정상이고 리랭커만 쓰지 않는 묶음. 덮어쓸 점검은 이름으로 바꾼다. */
function eightChecks(overrides: readonly DiagnosticCheck[] = []): DiagnosticCheck[] {
  const base = CHECK_ORDER.map((name) =>
    name === "reranker" ? check(name, "unused", "unused") : check(name),
  );
  return base.map((one) => overrides.find((over) => over.name === one.name) ?? one);
}

describe("점검의 차례", () => {
  test("여덟 이름이 정해 둔 차례로 선다", () => {
    expect(CHECK_ORDER).toEqual([
      "database",
      "migration",
      "qdrant",
      "index",
      "embedding",
      "reranker",
      "sources",
      "admin_page",
    ]);
  });
});

describe("상자 머리의 표지", () => {
  test("문제가 있으면 그 수를 붙인 '문제 N' 이다", () => {
    const result = latestResult(
      eightChecks([
        check("embedding", "problem", "embedding_unreachable", "임베딩 서버에 닿지 못했습니다."),
        check("sources", "problem", "source_unreadable", "원천 폴더를 읽을 수 없습니다."),
      ]),
    );

    expect(result.badge).toEqual({ state: "problem", label: "문제 2" });
  });

  test("문제는 없고 확인 못 함이 있으면 '확인 못 함 N' 이다", () => {
    const result = latestResult(
      eightChecks([check("index", "unchecked", "timed_out", "한도 안에 끝내지 못했습니다.")]),
    );

    expect(result.badge).toEqual({ state: "unchecked", label: "확인 못 함 1" });
  });

  test("문제와 확인 못 함이 함께 있으면 문제의 수만 센다", () => {
    const result = latestResult(
      eightChecks([
        check("database", "problem", "database_unreachable", "닿지 못했습니다."),
        check("migration", "unchecked", "blocked_by_database", "확인하지 못했습니다."),
        check("index", "unchecked", "blocked_by_database", "확인하지 못했습니다."),
      ]),
    );

    expect(result.badge).toEqual({ state: "problem", label: "문제 1" });
  });

  test("둘 다 없으면 '정상' 이다", () => {
    expect(latestResult(eightChecks()).badge).toEqual({ state: "ok", label: "정상" });
  });

  test("Qdrant 점검이 없는 옛 묶음은 'Qdrant 연결' 이 확인 못 함으로 선다", () => {
    const result = latestResult(eightChecks().filter((one) => one.name !== "qdrant"));

    expect(result.badge).toEqual({ state: "unchecked", label: "확인 못 함 1" });
    expect(result.lines).toEqual([
      {
        key: "qdrant",
        title: "Qdrant 연결",
        kind: "missing",
        code: null,
        cause: "이 묶음에는 이 점검의 결과가 없습니다.",
      },
    ]);
  });

  test("checks 에 없는 점검은 확인 못 함으로 세어 표지에 넣는다", () => {
    const result = latestResult([check("database"), check("migration")]);

    expect(result.badge).toEqual({ state: "unchecked", label: "확인 못 함 6" });
  });
});

describe("문제와 확인 못 함의 줄", () => {
  test("줄은 점검의 차례대로 서고 문제인 줄은 결과 코드와 원인 문장을 든다", () => {
    const result = latestResult(
      eightChecks([
        check("sources", "problem", "source_unreadable", "원천 폴더를 읽을 수 없습니다."),
        check("embedding", "problem", "embedding_unreachable", "임베딩 서버에 닿지 못했습니다."),
      ]),
    );

    expect(result.lines).toEqual([
      {
        key: "embedding",
        title: "임베딩 서버",
        kind: "problem",
        code: "embedding_unreachable",
        cause: "임베딩 서버에 닿지 못했습니다.",
      },
      {
        key: "sources",
        title: "원천 폴더",
        kind: "problem",
        code: "source_unreadable",
        cause: "원천 폴더를 읽을 수 없습니다.",
      },
    ]);
  });

  test("확인 못 함인 줄은 결과 코드를 보이지 않고 원인 문장을 든다", () => {
    const result = latestResult(
      eightChecks([
        check(
          "migration",
          "unchecked",
          "blocked_by_database",
          "연결하지 못해 확인하지 못했습니다.",
        ),
      ]),
    );

    expect(result.lines).toEqual([
      {
        key: "migration",
        title: "마이그레이션",
        kind: "unchecked",
        code: null,
        cause: "연결하지 못해 확인하지 못했습니다.",
      },
    ]);
  });

  test("checks 에 없는 점검은 확인 못 함인 줄이고 원인 자리에 빠졌다고 적는다", () => {
    const result = latestResult([check("database"), check("migration")]);

    expect(result.lines.map((line) => [line.title, line.kind, line.cause])).toEqual([
      ["Qdrant 연결", "missing", "이 묶음에는 이 점검의 결과가 없습니다."],
      ["색인", "missing", "이 묶음에는 이 점검의 결과가 없습니다."],
      ["임베딩 서버", "missing", "이 묶음에는 이 점검의 결과가 없습니다."],
      ["리랭커", "missing", "이 묶음에는 이 점검의 결과가 없습니다."],
      ["원천 폴더", "missing", "이 묶음에는 이 점검의 결과가 없습니다."],
      ["관리자 페이지 컨테이너", "missing", "이 묶음에는 이 점검의 결과가 없습니다."],
    ]);
  });

  test("이름을 모르는 점검은 보이지 않는다", () => {
    const result = latestResult([
      ...eightChecks(),
      check("disk", "problem", "disk_full", "디스크가 찼습니다."),
    ]);

    expect(result.lines).toEqual([]);
    expect(result.badge.state).toBe("ok");
  });

  test("모르는 결과 코드도 그대로 보인다", () => {
    const result = latestResult(
      eightChecks([check("sources", "problem", "a_new_code", "새 문장입니다.")]),
    );

    expect(result.lines[0]?.code).toBe("a_new_code");
  });
});

describe("상자의 아래 줄", () => {
  test("정상인 점검의 이름을 쉼표로 잇고 리랭커를 쓰지 않으면 그것도 붙인다", () => {
    const result = latestResult(
      eightChecks([
        check("embedding", "problem", "embedding_unreachable", "닿지 못했습니다."),
        check("sources", "problem", "source_unreadable", "읽을 수 없습니다."),
      ]),
    );

    expect(result.foot).toBe(
      "데이터베이스 연결, 마이그레이션, Qdrant 연결, 색인, 관리자 페이지 컨테이너는 정상입니다. 리랭커는 쓰지 않습니다.",
    );
  });

  test("조사는 마지막 이름의 받침에 맞춘다", () => {
    const only = (name: string) =>
      latestResult(
        CHECK_ORDER.map((one) =>
          one === name ? check(one) : check(one, "problem", "x", "문제입니다."),
        ),
      ).foot;

    expect(only("index")).toBe("색인은 정상입니다.");
    expect(only("qdrant")).toBe("Qdrant 연결은 정상입니다.");
    expect(only("embedding")).toBe("임베딩 서버는 정상입니다.");
    expect(only("database")).toBe("데이터베이스 연결은 정상입니다.");
    expect(only("admin_page")).toBe("관리자 페이지 컨테이너는 정상입니다.");
  });

  test("정상인 점검이 없으면 정상 문장을 빼고 쓰지 않음만 적는다", () => {
    const result = latestResult(
      eightChecks(
        CHECK_ORDER.filter((name) => name !== "reranker").map((name) =>
          check(name, "problem", "x", "문제입니다."),
        ),
      ),
    );

    expect(result.foot).toBe("리랭커는 쓰지 않습니다.");
  });

  test("정상인 점검도 쓰지 않는 점검도 없으면 아래 줄을 두지 않는다", () => {
    const result = latestResult(
      CHECK_ORDER.map((name) => check(name, "problem", "x", "문제입니다.")),
    );

    expect(result.foot).toBeNull();
  });
});

describe("모두 정상일 때", () => {
  test("줄이 없고 쓰지 않음 문장이 따로 온다", () => {
    const result = latestResult(eightChecks());

    expect(result.lines).toEqual([]);
    expect(result.unused).toBe("리랭커는 쓰지 않습니다.");
  });

  test("리랭커를 쓰면 쓰지 않음 문장이 없다", () => {
    const result = latestResult(eightChecks([check("reranker")]));

    expect(result.unused).toBeNull();
  });

  test("문장은 생성 시각을 사이에 두고 이어진다", () => {
    const [before, after] = allOkParts("리랭커는 쓰지 않습니다.");

    expect(`${before}12-10 09:05${after}`).toBe(
      "가장 최근 묶음(12-10 09:05)은 점검이 모두 정상입니다. 리랭커는 쓰지 않습니다.",
    );
  });

  test("쓰지 않는 점검이 없으면 문장이 점검이 모두 정상이라는 데서 끝난다", () => {
    const [before, after] = allOkParts(null);

    expect(`${before}12-10 09:05${after}`).toBe(
      "가장 최근 묶음(12-10 09:05)은 점검이 모두 정상입니다.",
    );
  });
});

describe("원인 문장의 백틱", () => {
  test("백틱으로 싼 부분만 고정폭이 되고 백틱은 보이지 않는다", () => {
    expect(splitBackticks("먼저 `docker compose ps`로 컨테이너를 보세요.")).toEqual([
      { text: "먼저 ", code: false },
      { text: "docker compose ps", code: true },
      { text: "로 컨테이너를 보세요.", code: false },
    ]);
  });

  test("백틱이 없으면 한 덩어리의 글이다", () => {
    expect(splitBackticks("그대로 보입니다.")).toEqual([{ text: "그대로 보입니다.", code: false }]);
  });

  test("짝이 없는 백틱은 글로 둔다", () => {
    expect(splitBackticks("끝이 `열린 글")).toEqual([{ text: "끝이 `열린 글", code: false }]);
  });

  test("여러 쌍이 있어도 쌍마다 나눈다", () => {
    expect(splitBackticks("`a`와 `b`")).toEqual([
      { text: "a", code: true },
      { text: "와 ", code: false },
      { text: "b", code: true },
    ]);
  });

  test("빈 글은 빈 목록이다", () => {
    expect(splitBackticks("")).toEqual([]);
  });
});

describe("명령으로 생성하는 법", () => {
  test("명령 글자는 이 상수에 적힌 대로다", () => {
    expect(DIAGNOSTIC_COMMANDS).toEqual({
      create: "docker compose run --rm --no-deps server rag-engine diag create",
      list: "docker compose run --rm --no-deps server rag-engine diag list",
      eject: "docker compose cp server:/diag/<파일 이름> ./",
      status: "docker compose ps -a",
      logs: "docker compose logs --tail 200",
    });
  });

  test("꺼내는 명령의 파일 이름 자리는 둘째 단계에서 본 이름을 넣으라는 표시다", () => {
    expect(DIAGNOSTIC_COMMANDS.eject).toContain(COMMAND_FILE_NAME_SLOT);
    expect(COMMAND_FILE_NAME_SLOT).toBe("<파일 이름>");
  });

  test("단계는 넷이고 단계마다 글과 명령이 있다", () => {
    expect(COMMAND_STEPS.map((step) => step.commands)).toEqual([
      [DIAGNOSTIC_COMMANDS.create],
      [DIAGNOSTIC_COMMANDS.list],
      [DIAGNOSTIC_COMMANDS.eject],
      [DIAGNOSTIC_COMMANDS.status, DIAGNOSTIC_COMMANDS.logs],
    ]);
    expect(COMMAND_STEPS.map((step) => step.text)).toEqual([
      "진단 묶음을 생성합니다. 데이터베이스가 꺼져 있어도 됩니다.",
      "생성한 묶음의 이름을 봅니다.",
      "묶음을 서버 밖으로 꺼냅니다. <파일 이름> 자리에 앞에서 본 이름을 넣습니다.",
      "컨테이너의 상태와 로그도 함께 보냅니다. 진단 묶음에는 로그가 담기지 않습니다.",
    ]);
  });

  test("로그를 보내기 전에 훑어보라는 주의 한 줄이 있다", () => {
    expect(LOG_WARNING).toBe(
      "로그에는 문서의 파일 경로와 접속 주소가 실릴 수 있습니다. 보내기 전에 훑어보세요.",
    );
  });
});

describe("생성의 글", () => {
  test("생성하는 중에는 30초까지 걸릴 수 있다고 알린다", () => {
    expect(CREATING_NOTE).toBe("점검하는 중입니다. 30초까지 걸릴 수 있습니다.");
  });

  test("시간 초과의 제목과 본문은 명세의 글이다", () => {
    expect(TIMEOUT_NOTICE).toEqual({
      title: "30초 안에 답을 받지 못했습니다",
      body: "서버가 아직 점검하는 중일 수 있습니다. 잠시 뒤 '새로 고침'을 눌러 목록에 새 묶음이 생겼는지 보세요. 생기지 않았다면 서버에서 명령으로 생성하세요.",
      link: "명령으로 생성하는 법",
    });
  });

  test("이미 생성하는 중과 파일을 쓰지 못함의 글은 명세의 글이다", () => {
    expect(IN_PROGRESS_NOTICE.body).toBe(
      "이미 진단 묶음을 생성하는 중입니다. 잠시 뒤 '새로 고침'을 누르세요.",
    );
    expect(WRITE_FAILED_NOTICE.body).toBe(
      "진단 묶음 파일을 쓰지 못했습니다. 서버의 디스크에 남은 자리가 있는지 보세요.",
    );
  });
});

describe("목록의 줄", () => {
  test("생성 방법은 screen 이 화면, command 가 명령이다", () => {
    expect(bundleVia("screen")).toBe("화면");
    expect(bundleVia("command")).toBe("명령");
  });

  test("시각은 서버의 시간대로, 크기는 KB 단위로 쓴다", () => {
    expect(
      bundleRow(
        {
          name: "rag-engine-diag-20261213-1020.json",
          created_at: "2026-12-13T01:20:00Z",
          created_via: "screen",
          size_bytes: 96 * 1024,
        },
        "Asia/Seoul",
      ),
    ).toEqual({
      name: "rag-engine-diag-20261213-1020.json",
      when: "12-13 10:20",
      via: "화면",
      size: "96.0 KB",
    });
  });

  test("목록 아래의 글은 남길 개수를 넣어 적는다", () => {
    expect(retentionNote(10)).toBe(
      "최근 10개까지 남깁니다. 새로 생성하면 가장 오래된 것부터 삭제합니다. 명령으로 생성한 묶음도 함께 셉니다.",
    );
  });
});
