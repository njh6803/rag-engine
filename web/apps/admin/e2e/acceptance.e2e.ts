// 수락 장면 하나(admin 23, 명세 "Testing Decisions" ④). 로그인부터 문서를 지운 뒤 그 조각이 검색에 나오지 않는 것까지를 한 번에
// 이어 밟는다. 걸음은 acceptance.ts 에 있고, 설치본 시험(⑤)이 같은 걸음을 단독 compose 의 관리 포트에서 밟는다. 화면마다의 장면은
// 다른 파일에 따로 있다. 실제 서버, 작업자, 임베딩 서버 스텁, `next start` 로 띄운 관리자 페이지, 실제 중계를 지난다(준비는 stack.ts).

import { test } from "@playwright/test";
import { walkAcceptance } from "./acceptance";
import { ACCEPTANCE_SOURCE_FOLDER, ACCOUNT_NAME, ACCOUNT_PASSWORD, ADMIN_URL } from "./env";
import { LOCAL_MCP } from "./mcp";

test("로그인부터 문서를 지운 뒤 그 조각이 검색에 나오지 않는 것까지 이어서 밟는다", async ({
  page,
}) => {
  await walkAcceptance(page, {
    origin: ADMIN_URL,
    account: { name: ACCOUNT_NAME, password: ACCOUNT_PASSWORD },
    mcp: LOCAL_MCP,
    sourceFolder: ACCEPTANCE_SOURCE_FOLDER,
    sourceName: "e2e-acceptance",
    // 스텁의 기다림(2초)과 작업자가 일을 집어 가는 간격, 다시 읽는 간격(5초)이 겹친다. documents.e2e.ts 와 같다.
    ingestMs: 45_000,
  });
});
