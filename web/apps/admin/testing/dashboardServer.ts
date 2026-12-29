// 대시보드 시험의 가짜 서버(MSW 처리기). 대시보드가 읽는 셋(집계, 원천 목록, 지식베이스 목록)에 답한다. 응답 본문은 생성 타입의
// 값이라 계약이 바뀌면 컴파일에서 깨진다. 견본(Storybook)은 브라우저에서 도므로 `msw` 를 가져오는 이 파일을 쓰지 않고 틀
// (`dashboard.ts`)만 쓴다.

import { http, HttpResponse } from "msw";
import type { Dashboard, KnowledgeBase } from "../api/dashboard";
import type { Installation } from "../api/knowledgeBases";
import type { Source } from "../api/sources";
import { aDashboard, aKnowledgeBase } from "./dashboard";
import { anInstallation } from "./knowledgeBases";
import { api, network } from "./network";

interface Served {
  readonly dashboard?: Dashboard;
  readonly sources?: readonly Source[];
  readonly knowledgeBases?: readonly KnowledgeBase[];
  readonly installation?: Installation;
}

export interface DashboardServer {
  /** 집계 읽기의 수. 주기를 볼 때 쓴다. */
  readonly reads: () => number;
}

/** 대시보드가 읽는 셋에 답한다. */
export function serveDashboard(served: Served = {}): DashboardServer {
  let reads = 0;
  network.use(
    http.get(api("/admin/dashboard"), () => {
      reads += 1;
      return HttpResponse.json(served.dashboard ?? aDashboard());
    }),
    http.get(api("/admin/sources"), () => HttpResponse.json({ sources: served.sources ?? [] })),
    http.get(api("/admin/knowledge-bases"), () =>
      HttpResponse.json({
        knowledge_bases: served.knowledgeBases ?? [aKnowledgeBase()],
        installation: served.installation ?? anInstallation(),
      }),
    ),
  );
  return { reads: () => reads };
}
