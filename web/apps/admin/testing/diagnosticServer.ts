// 시스템 화면 시험의 가짜 서버(MSW 처리기). 시험이 서버의 응답을 값으로 정하고, 화면이 보낸 요청을 남겨 본다. 서버처럼 삭제하면
// 목록에서 그 줄이 빠진다. 묶음이 모두 없어지면 `latest` 도 null 이 되고, 맨 앞 묶음을 지워도 `latest` 는 시험이 정한 값
// 그대로다(남은 묶음으로 옮겨 가지 않는다). 본문은 모두 생성 타입의 값이다.

import { http, HttpResponse } from "msw";
import type {
  CreatedDiagnosticBundle,
  DiagnosticBundle,
  DiagnosticBundleList,
  ReleaseInfo,
} from "../api/diagnostics";
import { aBundleList, aCreated, aRelease } from "./diagnostics";
import { api, network, problem } from "./network";

export interface DiagnosticServer {
  /** 화면이 보낸 쓰기 요청들(`POST /diagnostic-bundles`, `DELETE /diagnostic-bundles/<이름>`). 읽기는 세지 않는다. */
  readonly writes: string[];
  /** 목록과 릴리스를 읽은 수. */
  readonly reads: () => { readonly list: number; readonly release: number };
}

export interface Served {
  /** 목록 응답. 기본은 모두 정상인 가장 최근 묶음과 줄 둘이다. */
  readonly list?: DiagnosticBundleList;
  /** 묶음을 만들면 받는 201 응답. 기본은 모두 정상인 새 묶음이다. */
  readonly created?: CreatedDiagnosticBundle;
  readonly release?: ReleaseInfo;
}

/** 시스템 화면이 읽는 둘(목록, 릴리스)에 답하고 삭제를 받는 서버. 다르게 답할 시험은 뒤에 `network.use` 로 덮는다. */
export function serveDiagnostics(served: Served = {}): DiagnosticServer {
  const writes: string[] = [];
  let list = 0;
  let release = 0;
  let current = served.list ?? aBundleList();
  network.use(
    http.get(api("/admin/diagnostic-bundles"), () => {
      list += 1;
      return HttpResponse.json(current);
    }),
    http.get(api("/admin/release"), () => {
      release += 1;
      return HttpResponse.json(served.release ?? aRelease());
    }),
    // 서버처럼 새 묶음을 맨 위에 두고 가장 최근 묶음의 점검 결과를 그 묶음의 것으로 바꾼다.
    http.post(api("/admin/diagnostic-bundles"), () => {
      writes.push("POST /diagnostic-bundles");
      const created = served.created ?? aCreated();
      const { checks, ...row } = created;
      current = {
        ...current,
        diagnostic_bundles: [row, ...current.diagnostic_bundles],
        latest: { name: created.name, created_at: created.created_at, checks: [...checks] },
      };
      return HttpResponse.json(created, { status: 201 });
    }),
    http.delete(api("/admin/diagnostic-bundles/:name"), ({ params }) => {
      const name = String(params["name"]);
      writes.push(`DELETE /diagnostic-bundles/${name}`);
      const items: DiagnosticBundle[] = current.diagnostic_bundles.filter(
        (item) => item.name !== name,
      );
      current = {
        ...current,
        diagnostic_bundles: items,
        latest: items.length === 0 ? null : current.latest,
      };
      return new HttpResponse(null, { status: 204 });
    }),
  );
  return { writes, reads: () => ({ list, release }) };
}

/** 묶음을 만드는 요청이 시험이 정한 응답을 받게 한다. 응답을 늦추려면 `gate` 를 준다(풀기 전까지 응답하지 않는다). */
export function creatingDiagnosticBundle(
  respond: () => Response,
  gate: Promise<void> = Promise.resolve(),
): void {
  network.use(
    http.post(api("/admin/diagnostic-bundles"), async () => {
      await gate;
      return respond();
    }),
  );
}

/** 서버가 문제 응답 모양으로 답한 실패. 만드는 요청이 쓰는 코드마다 시험이 이것으로 답하게 한다. */
export function failingWith(code: Parameters<typeof problem>[0], status: number): () => Response {
  return () => HttpResponse.json(problem(code, "진단 묶음 생성 실패", status), { status });
}

/** 관리자 페이지의 중계가 한도를 넘긴 요청에 30.1초 만에 내는 응답: 본문이 글자뿐인 500(admin 프로브 `admin_port_relay`). */
export function relayTimedOut(): () => Response {
  return () =>
    new HttpResponse("Internal Server Error", {
      status: 500,
      headers: { "content-type": "text/plain" },
    });
}

/** 목록을 읽을 때 묶음 폴더가 없다고 답하게 한다(503 `diagnostic_folder_unavailable`). */
export function withoutDiagnosticFolder(): void {
  network.use(
    http.get(api("/admin/diagnostic-bundles"), () =>
      HttpResponse.json(
        problem("diagnostic_folder_unavailable", "진단 묶음을 둘 폴더가 없습니다", 503),
        { status: 503 },
      ),
    ),
  );
}

/** 삭제 요청이 이 묶음은 이미 없다고 답하게 한다(404 `diagnostic_bundle_not_found`). */
export function refusingBundleGone(): void {
  network.use(
    http.delete(api("/admin/diagnostic-bundles/:name"), () =>
      HttpResponse.json(
        problem("diagnostic_bundle_not_found", "그 진단 묶음이 이미 없습니다", 404),
        { status: 404 },
      ),
    ),
  );
}
