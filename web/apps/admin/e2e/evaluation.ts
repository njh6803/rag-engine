// 검색 평가의 두 브라우저 장면(evaluation.e2e.ts, evaluation-judgment.e2e.ts)이 같이 쓰는 준비와 정리. 문서 셋을 수집 API 로
// 새 그룹에 넣어 새 지식베이스에서 색인하고, 평가 세트 CSV 를 화면에서 올린다. 장면마다 이름이 다른 그룹, 지식베이스, 세트를 써서
// 서로 섞이지 않고, 끝에(실패해도) 도는 평가와 판정을 취소하고 세트와 지식베이스와 문서를 지운다. 그룹은 남는데, 어느
// 지식베이스에도 들지 않아 뒤 장면의 검색에 섞이지 않는다.
//
// 문서 셋은 조각 열셋이 된다(제목마다 조각 하나). 임베딩과 리랭커 서버 스텁의 규칙(`tests/support/tei_stub.py`)에서 정한다.
// 임베딩은 낱말 주머니 벡터이고 리랭커의 점수는 질의 낱말 가운데 글에 든 비율이다.
//
// - 첫 질의 "숙박비 정산 기한"의 세 낱말은 국내 출장 문서의 조각 하나에만 있다. 모든 단계에서 1위라 찾는다.
// - 둘째 질의 "식대 지급"의 두 낱말은 식대 안내의 조각 열하나에만 있고, 기대 근거(생활 안내)의 조각에는 하나도 없다. 그
//   조각은 벡터 검색에서 열한 조각보다 뒤이고 키워드 검색에는 없으며 리랭커 점수가 0 이라 모든 단계의 10위 밖이다.

import { expect, type Page } from "@playwright/test";
import { ADMIN_URL, SERVER_URL } from "./env";
import { isRecord, LOCAL_MCP, searchHits } from "./mcp";
import { docxBytes } from "./stack";

const DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
const SOURCE = "default";

export const FOUND_FILE = "국내 출장.docx";
export const MISSED_FILE = "생활 안내.docx";
export const DISTRACTOR_FILE = "식대 안내.docx";
export const FOUND_QUERY = "숙박비 정산 기한";
export const MISSED_QUERY = "식대 지급";
const FOUND_PASSAGE = "닷새 안에 낸다";
export const MISSED_PASSAGE = "매달 스무닷새에 급여와 함께";
const DISTRACTOR_SECTIONS = 11;

const DOCUMENTS: ReadonlyArray<{
  readonly file: string;
  readonly outline: ReadonlyArray<string | readonly [number, string]>;
}> = [
  {
    file: FOUND_FILE,
    outline: [[1, "국내 출장"], `숙박비 정산 기한 안내. 출장을 마친 날부터 ${FOUND_PASSAGE}.`],
  },
  {
    file: MISSED_FILE,
    outline: [[1, "끼니 값"], `끼니 값은 ${MISSED_PASSAGE} 넣어 준다.`],
  },
  {
    file: DISTRACTOR_FILE,
    outline: Array.from({ length: DISTRACTOR_SECTIONS }, (_, index) => index + 1).flatMap(
      (number): ReadonlyArray<string | readonly [number, string]> => [
        [1, `식대 지급 안내 ${String(number)}`],
        `${String(number)}번 사업장의 식대 지급 방식을 적는다.`,
      ],
    ),
  },
];

const CSV = [
  "query,group,style,tags,source,key,passage,page",
  `${FOUND_QUERY},,키워드형,,${SOURCE},${FOUND_FILE},${FOUND_PASSAGE},`,
  `${MISSED_QUERY},,키워드형,,${SOURCE},${MISSED_FILE},${MISSED_PASSAGE},`,
  "",
].join("\n");

export const INGEST_MS = 60_000;
export const RUN_MS = 90_000;

/** 장면 하나가 만드는 이름들. 토큰, 그룹, 지식베이스, 평가 세트다. */
export interface SceneNames {
  readonly token: string;
  readonly group: string;
  readonly knowledgeBase: string;
  readonly set: string;
}

/** 장면이 만든 것의 토큰과 ID. 만들기 전이면 `null` 이다. */
interface Made {
  token: string | null;
  knowledgeBaseId: string | null;
  setId: string | null;
}

/** 로그인한 브라우저가 관리 API 를 직접 부른다. 화면을 거치지 않는 준비와 정리, 거부의 확인에 쓴다. */
export async function callAsOperator(
  page: Page,
  method: "GET" | "POST" | "DELETE",
  path: string,
  body: object | null = null,
): Promise<{ readonly status: number; readonly body: unknown }> {
  const answered = await page.evaluate(
    async (sent) => {
      const response = await fetch(sent.path, {
        method: sent.method,
        ...(sent.body === null
          ? {}
          : { headers: { "content-type": "application/json" }, body: sent.body }),
      });
      return { status: response.status, text: await response.text() };
    },
    { method, path, body: body === null ? null : JSON.stringify(body) },
  );
  const parsed: unknown = answered.text === "" ? null : JSON.parse(answered.text);
  return { status: answered.status, body: parsed };
}

/** 201 응답의 글자 칸 하나. */
async function createAsOperator(
  page: Page,
  path: string,
  body: object,
  field: "id" | "token",
): Promise<string> {
  const created = await callAsOperator(page, "POST", path, body);
  expect(created.status).toBe(201);
  const value = isRecord(created.body) ? created.body[field] : undefined;
  if (typeof value !== "string") {
    throw new Error(`${path} 의 응답에 ${field} 가 없다`);
  }
  return value;
}

/** 문서 셋을 수집 API 로 새 그룹에 넣고, 새 지식베이스의 검색에 셋이 모두 나올 때까지 기다린다. */
async function ingestDocuments(page: Page, names: SceneNames, made: Made): Promise<string> {
  const token = await createAsOperator(
    page,
    "/api/v1/admin/tokens",
    { name: names.token, role: "admin" },
    "token",
  );
  made.token = token;
  const groupId = await createAsOperator(page, "/api/v1/admin/groups", { name: names.group }, "id");
  const knowledgeBaseId = await createAsOperator(
    page,
    "/api/v1/admin/knowledge-bases",
    { name: names.knowledgeBase, groups: [groupId] },
    "id",
  );
  made.knowledgeBaseId = knowledgeBaseId;
  for (const { file, outline } of DOCUMENTS) {
    const answered = await page.request.post(`${SERVER_URL}/api/v1/ingest/documents`, {
      headers: { authorization: `Bearer ${token}` },
      multipart: {
        group: groupId,
        file: { name: file, mimeType: DOCX, buffer: docxBytes(outline) },
      },
    });
    expect(answered.status()).toBe(202);
  }
  // 수집이 끝났는지는 그 문서의 낱말로 검색해 본다. 검색에 나오면 평가가 재는 색인에도 들었다. 새 지식베이스는 검색 사본이
  // 채워지기 전의 검색이 오류라, 던지면 곧바로 실패하는 `expect.poll` 이 아니라 `toPass` 로 다시 부른다.
  for (const [query, file] of [
    [FOUND_QUERY, FOUND_FILE],
    ["끼니 값", MISSED_FILE],
    [MISSED_QUERY, DISTRACTOR_FILE],
  ] as const) {
    await expect(async () => {
      const hits = await searchHits(token, query, LOCAL_MCP, knowledgeBaseId);
      expect(hits.map((hit) => hit.key)).toContain(file);
    }).toPass({ timeout: INGEST_MS });
  }
  return knowledgeBaseId;
}

/** 평가 세트 CSV(질의 둘)를 화면에서 올려 그 세트의 화면까지 간다. 평가 세트 목록에서 시작한다. */
async function uploadSet(page: Page, names: SceneNames, made: Made): Promise<void> {
  await page.getByRole("button", { name: "CSV 올리기", exact: true }).click();
  const upload = page.getByRole("dialog", { name: "CSV로 평가 세트 생성" });
  await upload.getByLabel("평가 세트 이름", { exact: true }).fill(names.set);
  await upload
    .getByLabel("올릴 CSV 파일")
    .setInputFiles({ name: "장면.csv", mimeType: "text/csv", buffer: Buffer.from(CSV, "utf-8") });
  // 세트의 ID 는 화면의 주소를 기다리지 않고 응답에서 바로 적어, 뒤의 단계가 실패해도 지운다.
  const imported = page.waitForResponse(
    (found) =>
      found.request().method() === "POST" &&
      new URL(found.url()).pathname === "/api/v1/admin/evaluation-sets/imports",
  );
  await upload.getByRole("button", { name: "올리기", exact: true }).click();
  const result: unknown = await (await imported).json();
  if (isRecord(result) && isRecord(result.evaluation_set)) {
    const { id } = result.evaluation_set;
    made.setId = typeof id === "string" ? id : null;
  }
  const done = page.getByRole("dialog", { name: "올렸습니다" });
  await expect(done).toContainText("2건");
  await done.getByRole("button", { name: "닫기", exact: true }).click();
  await expect(page).toHaveURL(`${ADMIN_URL}/evaluations/sets/${String(made.setId)}`);
}

/**
 * 그 세트의 평가 실행과 판정을 모두 취소한다. 도는 것이 있으면 세트와 지식베이스의 삭제가 거절된다. 끝난 것의 취소는 거절되므로
 * 응답의 상태는 보지 않는다.
 */
async function cancelRunsAndJudgments(page: Page, setId: string): Promise<void> {
  const listed = await callAsOperator(
    page,
    "GET",
    `/api/v1/admin/evaluation-runs?evaluation_set_id=${setId}`,
  );
  const runs = isRecord(listed.body) ? listed.body.evaluation_runs : undefined;
  for (const run of Array.isArray(runs) ? runs : []) {
    if (isRecord(run) && typeof run.id === "string") {
      await callAsOperator(page, "POST", `/api/v1/admin/evaluation-runs/${run.id}/cancel`);
      await callAsOperator(page, "POST", `/api/v1/admin/evaluation-runs/${run.id}/judgment/cancel`);
    }
  }
}

/**
 * 장면 하나가 만드는 것과 그 정리. 만든 것의 ID 를 자기가 들고 있어, 걸음이 중간에 실패해도 `afterEach` 의 `remove` 가
 * 지운다.
 */
export class EvaluationScene {
  private readonly made: Made = { token: null, knowledgeBaseId: null, setId: null };

  readonly names: SceneNames;

  constructor(names: SceneNames) {
    this.names = names;
  }

  /** 올린 평가 세트의 ID. 올리기 전이면 `null` 이다. */
  get setId(): string | null {
    return this.made.setId;
  }

  async ingestDocuments(page: Page): Promise<string> {
    return ingestDocuments(page, this.names, this.made);
  }

  async uploadSet(page: Page): Promise<void> {
    await uploadSet(page, this.names, this.made);
  }

  /** 장면이 만든 것을 지운다. 하나가 실패해도 나머지는 지운다(`expect.soft`). */
  async remove(page: Page): Promise<void> {
    const { token, knowledgeBaseId, setId } = this.made;
    if (setId !== null) {
      await cancelRunsAndJudgments(page, setId);
      const gone = await callAsOperator(page, "DELETE", `/api/v1/admin/evaluation-sets/${setId}`);
      expect.soft(gone.status).toBe(204);
    }
    if (knowledgeBaseId !== null) {
      const gone = await callAsOperator(
        page,
        "DELETE",
        `/api/v1/admin/knowledge-bases/${knowledgeBaseId}`,
      );
      expect.soft(gone.status).toBe(204);
    }
    if (token !== null) {
      for (const { file } of DOCUMENTS) {
        await page.request.delete(`${SERVER_URL}/api/v1/ingest/documents`, {
          headers: { authorization: `Bearer ${token}` },
          params: { key: file },
        });
      }
    }
  }
}
