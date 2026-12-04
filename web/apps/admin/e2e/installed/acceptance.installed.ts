// 설치본의 수락 장면(⑤의 첫째, admin 23). 단독 compose 의 관리 포트로 연 브라우저가 ④의 수락 장면(`../acceptance.ts`)을 처음부터 끝까지
// 밟는다. 달라지는 것은 프록시와 이미지가 끼는 길, 진짜 임베딩 서버, 443 의 MCP 뿐이다.

import { readFileSync } from "node:fs";
import { test } from "@playwright/test";
import { walkAcceptance } from "../acceptance";
import {
  INSTALLED_ACCOUNT,
  INSTALLED_CA_PATH,
  INSTALLED_FOLDER,
  INSTALLED_INGEST_MS,
  INSTALLED_MCP_URL,
  INSTALLED_ORIGIN,
  INSTALLED_PASSWORD,
} from "./env";

test("관리 포트에서 로그인부터 문서를 지운 뒤 그 조각이 검색에 나오지 않는 것까지 이어서 밟는다", async ({
  page,
}) => {
  await walkAcceptance(page, {
    origin: INSTALLED_ORIGIN,
    account: { name: INSTALLED_ACCOUNT, password: INSTALLED_PASSWORD },
    // 443 은 설치의 `RAG_ALLOWED_HOSTS` 에 든 이름으로만 받는다. 주소는 인증서의 IP 항목에 맞게 127.0.0.1 로 둔다.
    mcp: {
      url: INSTALLED_MCP_URL,
      host: new URL(INSTALLED_ORIGIN).hostname,
      ca: readFileSync(INSTALLED_CA_PATH, "utf8"),
    },
    sourceFolder: INSTALLED_FOLDER,
    sourceName: "browser-manuals",
    // 진짜 임베딩 서버(CPU 에서 도는 TEI)로 수집한다. 단독 compose 시험의 `INDEX_SECONDS`(600초)와 같다.
    ingestMs: INSTALLED_INGEST_MS,
  });
});
