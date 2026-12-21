// 문서 요청의 시험. 질의 칸이 화면의 거르기 그대로 나가는지, 올리기의 멀티파트가 수집 API의 모양인지(`metadata` 는 JSON 글자),
// 서버의 거절이 RequestFailure 로 오는지, 끊으면 요청이 끊기는지를 본다. HTTP 만 MSW 가 받는다.

import { http, HttpResponse } from "msw";
import { describe, expect, test } from "vitest";
import { RequestFailure } from "../failure";
import { adminClient } from "../session";
import { documentRow } from "../../testing/documents";
import { useNodeMultipart } from "../../testing/multipart";
import { api, network, problem } from "../../testing/network";
import { signedIn } from "../../testing/session";
import {
  type DocumentQuery,
  deleteDocument,
  documentQueryOf,
  extensionOf,
  ingestForm,
  readDocuments,
  readSources,
  reingestDocument,
  restoreDocument,
  uploadDocument,
} from ".";

useNodeMultipart();

const FIRST_PAGE: DocumentQuery = {
  search: "",
  source: null,
  group: null,
  status: null,
  includeDeleted: false,
  after: null,
};

const GROUP_ID = "0190f2c1-0000-7000-8000-0000000000a1";

describe("문서 목록의 질의 칸", () => {
  test("모든 상태이고 지운 문서를 가리면 지우지 않은 여섯 상태를 모두 적는다", () => {
    expect(documentQueryOf(FIRST_PAGE)).toEqual({
      overall_status: ["waiting", "ingesting", "indexed", "no_knowledge_base", "skipped", "failed"],
      source: undefined,
      group: undefined,
      q: undefined,
      after: undefined,
      limit: 50,
    });
  });

  test("그룹을 고르면 그 UUID 를 싣고, 모든 그룹이면 싣지 않는다", () => {
    expect(documentQueryOf({ ...FIRST_PAGE, group: GROUP_ID }).group).toBe(GROUP_ID);
    expect(documentQueryOf(FIRST_PAGE).group).toBeUndefined();
  });

  test("지운 문서도 보면 상태로 거르지 않는다", () => {
    expect(documentQueryOf({ ...FIRST_PAGE, includeDeleted: true }).overall_status).toBeUndefined();
  });

  test("상태 하나를 고르면 그 상태만 적는다(지운 문서를 보는 중이어도)", () => {
    expect(documentQueryOf({ ...FIRST_PAGE, status: "failed" }).overall_status).toEqual(["failed"]);
    expect(
      documentQueryOf({ ...FIRST_PAGE, status: "failed", includeDeleted: true }).overall_status,
    ).toEqual(["failed"]);
  });

  test("원천과 찾는 글과 이어서 읽을 자리를 싣는다", () => {
    expect(
      documentQueryOf({
        ...FIRST_PAGE,
        source: "upload",
        search: "점검",
        after: "0190f2c1-0000-7000-8000-000000000001",
      }),
    ).toMatchObject({
      source: "upload",
      q: "점검",
      after: "0190f2c1-0000-7000-8000-000000000001",
    });
  });
});

describe("목록 읽기", () => {
  test("질의 칸대로 서버에 보내고 문서와 전체 수를 돌려준다", async () => {
    signedIn();
    let seen = "";
    network.use(
      http.get(api("/admin/documents"), ({ request }) => {
        seen = new URL(request.url).search;
        return HttpResponse.json({ documents: [], total: 0 });
      }),
    );

    const list = await readDocuments({
      ...FIRST_PAGE,
      status: "waiting",
      source: "upload",
      group: GROUP_ID,
    });

    expect(list).toEqual({ documents: [], total: 0 });
    const params = new URLSearchParams(seen);
    expect(params.getAll("overall_status")).toEqual(["waiting"]);
    expect(params.get("source")).toBe("upload");
    expect(params.get("group")).toBe(GROUP_ID);
    expect(params.get("limit")).toBe("50");
    expect(params.has("q")).toBe(false);
  });

  test("서버의 오류는 RequestFailure 로 던진다", async () => {
    network.use(
      http.get(api("/admin/documents"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }),
      ),
    );

    await expect(readDocuments(FIRST_PAGE)).rejects.toBeInstanceOf(RequestFailure);
  });

  test("원천 목록은 이름과 갈래를 읽는다", async () => {
    network.use(http.get(api("/admin/sources"), () => HttpResponse.json({ sources: [] })));

    await expect(readSources()).resolves.toEqual([]);
  });
});

describe("올리기", () => {
  function pdf(name: string): File {
    return new File(["%PDF-1.7 본문"], name, { type: "application/pdf" });
  }

  test("파일 하나가 멀티파트 요청 하나이고 원천은 upload, 키는 파일 이름이다", async () => {
    let fields: Record<string, string> = {};
    let fileName = "";
    network.use(
      http.post(api("/ingest/documents"), async ({ request }) => {
        const form = await request.formData();
        fields = {};
        for (const [name, value] of form.entries()) {
          if (typeof value === "string") {
            fields[name] = value;
          }
        }
        const file = form.get("file");
        fileName = file instanceof File ? file.name : "";
        return HttpResponse.json(
          { action: "created", document_id: "0190f2c1-0000-7000-8000-000000000001", job_id: null },
          { status: 202 },
        );
      }),
    );

    await uploadDocument(pdf("점검 일지 2026-11.pdf"), new AbortController().signal, null);

    // 그룹을 고르지 않으면 `group` 칸을 싣지 않아 서버가 기본 그룹에 넣는다.
    expect(fields).toEqual({ key: "점검 일지 2026-11.pdf", source: "upload" });
    expect(fileName).toBe("점검 일지 2026-11.pdf");
  });

  test("고른 그룹의 UUID 를 수집 API 의 group 칸에 싣는다", async () => {
    let group: FormDataEntryValue | null = null;
    network.use(
      http.post(api("/ingest/documents"), async ({ request }) => {
        group = (await request.formData()).get("group");
        return HttpResponse.json(
          { action: "created", document_id: "0190f2c1-0000-7000-8000-000000000001", job_id: null },
          { status: 202 },
        );
      }),
    );

    await uploadDocument(pdf("a.pdf"), new AbortController().signal, GROUP_ID);

    expect(group).toBe(GROUP_ID);
  });

  test("서버가 받으면 200과 202 모두 올린 것이다", async () => {
    network.use(
      http.post(api("/ingest/documents"), () =>
        HttpResponse.json(
          {
            action: "unchanged",
            document_id: "0190f2c1-0000-7000-8000-000000000001",
            job_id: null,
          },
          { status: 200 },
        ),
      ),
    );

    await expect(
      uploadDocument(pdf("a.pdf"), new AbortController().signal, null),
    ).resolves.toBeUndefined();
  });

  test("413과 415는 상태를 가진 RequestFailure 로 던진다", async () => {
    network.use(
      http.post(api("/ingest/documents"), () =>
        HttpResponse.json(problem("upload_too_large", "너무 큼", 413), { status: 413 }),
      ),
    );

    const failure = await uploadDocument(pdf("a.pdf"), new AbortController().signal, null).catch(
      (error: unknown) => error,
    );

    expect(failure).toBeInstanceOf(RequestFailure);
    expect(failure instanceof RequestFailure && failure.status).toBe(413);
  });

  test("signal 로 끊으면 요청이 끊기고 RequestFailure 로 바꾸지 않는다", async () => {
    const controller = new AbortController();
    network.use(
      http.post(api("/ingest/documents"), async () => {
        await new Promise((resolve) => setTimeout(resolve, 2_000));
        return HttpResponse.json({}, { status: 202 });
      }),
    );

    const pending = uploadDocument(pdf("a.pdf"), controller.signal, null).then(
      () => "성공" as const,
      (error: unknown) => error,
    );
    controller.abort();

    const outcome = await pending;
    // 끊긴 요청이 성공으로 끝나면 이 시험이 끊김을 보지 못한 것이다.
    expect(outcome).not.toBe("성공");
    expect(outcome).not.toBeInstanceOf(RequestFailure);
    expect(controller.signal.aborted).toBe(true);
  });
});

describe("수집 요청의 몸(metadata 칸)", () => {
  test("metadata 객체는 JSON 글자로 실린다([object Object] 가 가지 않는다)", () => {
    const form = ingestForm({
      file: new Blob(["x"]),
      key: "a.pdf",
      metadata: { 부서: "설비", 쪽수: 3 },
    });

    expect(form.get("metadata")).toBe('{"부서":"설비","쪽수":3}');
    expect(form.get("metadata")).not.toContain("[object Object]");
  });

  test("서버는 그 글자를 JSON 객체로 푼다", async () => {
    let received: unknown = null;
    network.use(
      http.post(api("/ingest/documents"), async ({ request }) => {
        const form = await request.formData();
        const text = form.get("metadata");
        received = typeof text === "string" ? JSON.parse(text) : null;
        return HttpResponse.json(
          { action: "created", document_id: "0190f2c1-0000-7000-8000-000000000001", job_id: null },
          { status: 202 },
        );
      }),
    );

    await adminClient().POST("/api/v1/ingest/documents", {
      body: { file: new Blob(["x"]), key: "a.pdf", metadata: { 부서: "설비" } },
      bodySerializer: ingestForm,
    });

    expect(received).toEqual({ 부서: "설비" });
  });

  test("칸을 비운 것은 싣지 않는다", () => {
    const form = ingestForm({ file: new Blob(["x"]), key: "a.pdf" });

    expect([...form.keys()].sort()).toEqual(["file", "key"]);
  });
});

describe("지우기와 복구", () => {
  test("지우기는 원천과 키를 질의로 보내고 204 로 끝난다", async () => {
    let seen = "";
    network.use(
      http.delete(api("/ingest/documents"), ({ request }) => {
        seen = new URL(request.url).search;
        return new HttpResponse(null, { status: 204 });
      }),
    );

    await deleteDocument("upload", "점검 일지.pdf");

    const params = new URLSearchParams(seen);
    expect(params.get("source")).toBe("upload");
    expect(params.get("key")).toBe("점검 일지.pdf");
  });

  test("이미 지운 문서의 지우기가 409 면 RequestFailure 다", async () => {
    network.use(
      http.delete(api("/ingest/documents"), () =>
        HttpResponse.json(problem("source_deleted", "지운 원천", 409), { status: 409 }),
      ),
    );

    await expect(deleteDocument("upload", "a.pdf")).rejects.toBeInstanceOf(RequestFailure);
  });

  test("복구는 문서 식별자의 경로로 보낸다", async () => {
    let path = "";
    network.use(
      http.post(api("/admin/documents/:id/restore"), ({ request }) => {
        path = new URL(request.url).pathname;
        return HttpResponse.json({ document: {}, job_id: null });
      }),
    );

    await restoreDocument("0190f2c1-0000-7000-8000-000000000009");

    expect(path).toBe("/api/v1/admin/documents/0190f2c1-0000-7000-8000-000000000009/restore");
  });
});

describe("다시 수집", () => {
  const ID = "0190f2c1-0000-7000-8000-000000000009";

  test("문서 식별자의 경로로 보내고 202 의 문서를 돌려준다", async () => {
    let path = "";
    const row = documentRow({ id: ID, overall_status: "waiting", indexes: [] });
    network.use(
      http.post(api("/admin/documents/:id/reingest"), ({ request }) => {
        path = new URL(request.url).pathname;
        return HttpResponse.json(
          { document: row, job_id: "0190f2c1-0000-7000-8000-0000000000bb" },
          { status: 202 },
        );
      }),
    );

    const reingested = await reingestDocument(ID);

    expect(path).toBe(`/api/v1/admin/documents/${ID}/reingest`);
    expect(reingested).toEqual(row);
  });

  test("409 는 서버가 준 오류 코드를 가진 RequestFailure 로 던진다", async () => {
    network.use(
      http.post(api("/admin/documents/:id/reingest"), () =>
        HttpResponse.json(problem("document_not_retryable", "다시 수집할 수 없다", 409), {
          status: 409,
        }),
      ),
    );

    const failure = await reingestDocument(ID).catch((error: unknown) => error);

    expect(failure).toBeInstanceOf(RequestFailure);
    expect(failure instanceof RequestFailure && failure.status).toBe(409);
    expect(failure instanceof RequestFailure && failure.problem?.code).toBe(
      "document_not_retryable",
    );
  });

  test("서버에 닿지 못하면 RequestFailure 로 던진다", async () => {
    network.use(http.post(api("/admin/documents/:id/reingest"), () => HttpResponse.error()));

    await expect(reingestDocument(ID)).rejects.toBeInstanceOf(RequestFailure);
  });
});

describe("확장자", () => {
  test("소문자로 읽고 점이 없으면 빈 글이다", () => {
    expect(extensionOf("계약서.PDF")).toBe(".pdf");
    expect(extensionOf("a.b.docx")).toBe(".docx");
    expect(extensionOf("README")).toBe("");
  });
});
