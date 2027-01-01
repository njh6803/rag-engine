// 시스템 화면 시험과 견본이 쓰는 서버 응답의 틀. 생성 타입으로 적어 계약이 바뀌면 컴파일에서 깨진다. 기본값은 그려 둔 보드(sys-b,
// Main)의 표본 값이다. 시험이 필요한 칸만 덮는다. 견본(Storybook)은 브라우저에서 도므로 이 파일은 `msw` 를 가져오지 않는다. 가짜
// 서버는 `diagnosticServer.ts` 에 있다.

import type {
  CreatedDiagnosticBundle,
  DiagnosticBundle,
  DiagnosticBundleList,
  DiagnosticCheck,
  LatestDiagnosticBundle,
  ReleaseInfo,
} from "../api/diagnostics";

const KB = 1024;

/** 점검 하나의 결과. 기본은 정상이다. */
export function aCheck(name: string, overrides: Partial<DiagnosticCheck> = {}): DiagnosticCheck {
  return { name, status: "ok", code: "ok", message: "정상입니다.", ...overrides };
}

/** 여덟 점검 모두 정상이고 리랭커만 쓰지 않는 결과. 보드의 "모두 정상" 표본이다. */
export function allOkChecks(): DiagnosticCheck[] {
  return [
    aCheck("database"),
    aCheck("migration"),
    aCheck("qdrant"),
    aCheck("index"),
    aCheck("embedding"),
    aCheck("reranker", { status: "unused", code: "unused", message: "리랭커를 쓰지 않습니다." }),
    aCheck("sources"),
    aCheck("admin_page"),
  ];
}

/** 보드 표본 a: 임베딩 서버와 원천 폴더에 문제가 있다(문제 2). 리랭커는 쓰지 않는다. */
export function problemChecks(): DiagnosticCheck[] {
  return allOkChecks().map((check) => {
    if (check.name === "embedding") {
      return aCheck("embedding", {
        status: "problem",
        code: "embedding_unreachable",
        message:
          "임베딩 서버(embedding:80)에 닿지 못했습니다(연결 거부). 모델 폴더 `models/embedding/`이 비어 임베딩 서버가 다시 뜨기를 되풀이하는지 먼저 보세요.",
      });
    }
    if (check.name === "sources") {
      return aCheck("sources", {
        status: "problem",
        code: "source_unreadable",
        message:
          "원천 shared-docs의 폴더 `/sources/shared`를 읽을 수 없습니다. 공유 폴더가 서버와 작업자에 붙었는지 보세요.",
      });
    }
    return check;
  });
}

/**
 * 보드 표본 b를 명세에 맞춘 것: 데이터베이스에 닿지 못해 마이그레이션, 색인, 원천 폴더를 확인하지 못했다(문제 1, 확인 못 함 3).
 * 보드는 원천 폴더를 정상으로 그렸으나 명세는 이 셋이 `blocked_by_database` 라고 정한다.
 */
export function databaseDownChecks(): DiagnosticCheck[] {
  return allOkChecks().map((check) => {
    if (check.name === "database") {
      return aCheck("database", {
        status: "problem",
        code: "database_unreachable",
        message:
          "데이터베이스(postgres:5432)에 연결하지 못했습니다(연결 거부). `docker compose ps`로 postgres 컨테이너가 떠 있는지 보세요.",
      });
    }
    if (check.name === "migration" || check.name === "index" || check.name === "sources") {
      return aCheck(check.name, {
        status: "unchecked",
        code: "unchecked",
        message: "데이터베이스에 연결하지 못해 확인하지 못했습니다.",
      });
    }
    return check;
  });
}

/** 묶음 한 줄. 기본은 12-13 10:20(서울)에 화면에서 만든 96 KB 묶음이다. */
export function aBundle(overrides: Partial<DiagnosticBundle> = {}): DiagnosticBundle {
  return {
    name: "rag-engine-diag-20261213-0120.json",
    created_at: "2026-12-13T01:20:00Z",
    created_via: "screen",
    size_bytes: 96 * KB,
    ...overrides,
  };
}

/** 명령으로 만든 묶음. 12-12 22:10(서울)이다. */
export function aCommandBundle(overrides: Partial<DiagnosticBundle> = {}): DiagnosticBundle {
  return aBundle({
    name: "rag-engine-diag-20261212-1310.json",
    created_at: "2026-12-12T13:10:00Z",
    created_via: "command",
    size_bytes: 14 * KB,
    ...overrides,
  });
}

/** 화면에서 방금 만든 묶음의 201 응답. 12-13 12:00(서울)이고 점검은 모두 정상이다. */
export function aCreated(
  overrides: Partial<CreatedDiagnosticBundle> = {},
): CreatedDiagnosticBundle {
  return {
    name: "rag-engine-diag-20261213-0300.json",
    created_at: "2026-12-13T03:00:00Z",
    created_via: "screen",
    size_bytes: 98 * KB,
    checks: allOkChecks(),
    ...overrides,
  };
}

/** 가장 최근 묶음의 점검 결과. 이름과 시각은 목록의 첫 줄(`aBundle`)과 맞춘다. */
export function aLatest(
  checks: readonly DiagnosticCheck[] | null = allOkChecks(),
  overrides: Partial<LatestDiagnosticBundle> = {},
): LatestDiagnosticBundle {
  return {
    name: "rag-engine-diag-20261213-0120.json",
    created_at: "2026-12-13T01:20:00Z",
    checks: checks === null ? null : [...checks],
    ...overrides,
  };
}

/** 목록 응답. 최근 묶음이 맨 앞이다. `latest` 의 기본은 모두 정상인 결과이고, 줄이 없으면 null 이다. */
export function aBundleList(
  items: readonly DiagnosticBundle[] = [aBundle(), aCommandBundle()],
  overrides: Partial<DiagnosticBundleList> = {},
): DiagnosticBundleList {
  return {
    diagnostic_bundles: [...items],
    retention: 10,
    timezone: "Asia/Seoul",
    latest: items.length === 0 ? null : aLatest(),
    ...overrides,
  };
}

/** 릴리스 응답. 계약마다의 이름은 `rag-engine --version` 이 찍는 한국어 이름이다. */
export function aRelease(overrides: Partial<ReleaseInfo> = {}): ReleaseInfo {
  return {
    release: "1.4.0",
    contracts: [
      { name: "검색 도구", version: "1" },
      { name: "수집 API", version: "1" },
      { name: "커넥터", version: "1" },
      { name: "색인 형식", version: "2" },
    ],
    ...overrides,
  };
}
