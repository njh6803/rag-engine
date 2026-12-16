// 시스템 화면 시험의 가짜 서버(MSW 처리기). 시험이 서버의 응답을 값으로 정하고, 화면이 보낸 요청을 남겨 본다. 서버처럼 삭제하면
// 목록에서 그 줄이 빠진다. 묶음이 모두 없어지면 `latest` 도 null 이 되고, 맨 앞 묶음을 지워도 `latest` 는 시험이 정한 값
// 그대로다(남은 묶음으로 옮겨 가지 않는다). 본문은 모두 생성 타입의 값이다.

import { http, HttpResponse } from "msw";
import type { DiagnosticBundle, DiagnosticBundleList, ReleaseInfo } from "../api/diagnostics";
import { aBundleList, aRelease } from "./diagnostics";
import { api, network, problem } from "./network";

export interface DiagnosticServer {
  /** 화면이 보낸 쓰기 요청들(`DELETE /diagnostic-bundles/<이름>`). 읽기는 세지 않는다. */
  readonly writes: string[];
  /** 목록과 릴리스를 읽은 수. */
  readonly reads: () => { readonly list: number; readonly release: number };
}

export interface Served {
  /** 목록 응답. 기본은 모두 정상인 가장 최근 묶음과 줄 둘이다. */
  readonly list?: DiagnosticBundleList;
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
    http.delete(api("/admin/diagnostic-bundles/:name"), ({ params }) => {
      const name = String(params["name"]);
      writes.push(`DELETE /diagnostic-bundles/${name}`);
      const items: DiagnosticBundle[] = current.items.filter((item) => item.name !== name);
      current = {
        ...current,
        items,
        latest: items.length === 0 ? null : current.latest,
      };
      return new HttpResponse(null, { status: 204 });
    }),
  );
  return { writes, reads: () => ({ list, release }) };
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
