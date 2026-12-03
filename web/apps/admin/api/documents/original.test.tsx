// 원본 탭의 주소와 요청의 시험(admin 18). 뷰어 주소가 원본 경로 하나만 `file=` 로 싣는지, 쪽 번호와 누름 순번이 해시로 붙는지,
// 불러 보기가 실패를 RequestFailure 로 던지고 끊으면 그 오류를 그대로 던지는지를 본다. HTTP 만 MSW 가 받는다.

import { http, HttpResponse } from "msw";
import { describe, expect, test } from "vitest";
import { RequestFailure } from "../failure";
import { api, network, problem } from "../../testing/network";
import { signedIn } from "../../testing/session";
import {
  fileNameOf,
  isPdf,
  originalPath,
  probeOriginal,
  VIEWER_PATH,
  viewerAddress,
} from "./original";

const ID = "0190f2c1-0000-7000-8000-0000000000aa";

describe("원본의 주소", () => {
  test("원본 경로는 문서 식별자 하나를 싣는다", () => {
    expect(originalPath(ID)).toBe(`/api/v1/admin/documents/${ID}/original`);
  });

  test("뷰어 주소는 원본 경로 하나를 file 로 싣고 고른 조각이 없으면 해시가 없다", () => {
    expect(viewerAddress(ID, null)).toBe(
      `${VIEWER_PATH}?file=${encodeURIComponent(originalPath(ID))}`,
    );
  });

  test("고른 조각이 있으면 쪽 번호와 누름 순번을 해시로 붙인다", () => {
    expect(viewerAddress(ID, { page: 12, serial: 3 })).toMatch(/#page=12&pick=3$/u);
  });

  test("PDF 만 뷰어로 띄운다", () => {
    expect(isPdf({ mime: "application/pdf" })).toBe(true);
    expect(
      isPdf({ mime: "application/vnd.openxmlformats-officedocument.wordprocessingml.document" }),
    ).toBe(false);
    expect(isPdf({ mime: "text/html" })).toBe(false);
  });

  test("파일 이름은 키의 마지막 토막이다", () => {
    expect(fileNameOf("규정/하위/2026 출장 규정.docx")).toBe("2026 출장 규정.docx");
    expect(fileNameOf("규정.pdf")).toBe("규정.pdf");
  });
});

describe("원본 불러 보기", () => {
  test("200 이면 돌아온다", async () => {
    signedIn();
    network.use(
      http.get(
        api("/admin/documents/:id/original"),
        () => new HttpResponse(new Uint8Array([37, 80, 68, 70])),
      ),
    );

    await expect(probeOriginal(ID, new AbortController().signal)).resolves.toBeUndefined();
  });

  test("409 는 코드를 실은 RequestFailure 로 던진다", async () => {
    signedIn();
    network.use(
      http.get(api("/admin/documents/:id/original"), () =>
        HttpResponse.json(problem("original_changed", "바뀜", 409), { status: 409 }),
      ),
    );

    const failure: unknown = await probeOriginal(ID, new AbortController().signal).catch(
      (error: unknown) => error,
    );

    expect(failure).toBeInstanceOf(RequestFailure);
    expect(failure instanceof RequestFailure && failure.status).toBe(409);
    expect(failure instanceof RequestFailure && failure.problem?.code).toBe("original_changed");
  });

  test("서버에 닿지 못하면 응답이 없는 RequestFailure 로 던진다", async () => {
    signedIn();
    network.use(http.get(api("/admin/documents/:id/original"), () => HttpResponse.error()));

    const failure: unknown = await probeOriginal(ID, new AbortController().signal).catch(
      (error: unknown) => error,
    );

    expect(failure).toBeInstanceOf(RequestFailure);
    expect(failure instanceof RequestFailure && failure.status).toBeNull();
  });

  test("끊으면 RequestFailure 가 아니라 끊긴 오류를 그대로 던진다", async () => {
    signedIn();
    network.use(
      http.get(api("/admin/documents/:id/original"), async () => {
        await new Promise<void>(() => undefined);
        return new HttpResponse();
      }),
    );
    const controller = new AbortController();

    const settled: unknown = probeOriginal(ID, controller.signal).then(
      () => "끝남",
      (error: unknown) => error,
    );
    controller.abort();

    const outcome = await settled;
    expect(outcome).not.toBe("끝남");
    expect(outcome).not.toBeInstanceOf(RequestFailure);
    expect(outcome).toMatchObject({ name: "AbortError" });
  });
});
