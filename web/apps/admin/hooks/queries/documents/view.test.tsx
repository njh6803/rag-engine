// 문서 하나를 다시 수집하는 훅(admin 17). 단추는 요청이 가는 동안 막히지만, 그 막힘은 다음 그림부터 서서 같은 틱에 겹친 두 번의
// 호출은 막지 못한다. 그래서 훅을 직접 불러, 겹친 호출이 요청 하나만 보내는지 본다. 거절된 실패가 문서의 상태에 딸려 있는지도 여기서
// 본다. 문서가 다른 상태를 거쳐 다시 실패하는 데는 시간이 걸려 화면 시험으로는 읽은 값을 순서대로 바꾸기 어렵다. 화면에 닿는 동작은
// `DocumentPage.test.tsx` 가 본다.

import { act, renderHook } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, test, vi } from "vitest";
import { documentRow } from "../../../testing/documents";
import { api, network, problem } from "../../../testing/network";
import { signedIn } from "../../../testing/session";
import type { PolledRead } from "../../usePolledRead";
import type { DocumentRow } from "../../../api/documents";
import { useReingestDocument } from "./view";

const ID = "0190f2c1-0000-7000-8000-0000000000aa";

/** 읽은 값 자리의 가짜. 훅이 부르는 두 함수를 따로 돌려줘 불린 횟수를 본다. */
function stubRead() {
  const set = vi.fn<(data: DocumentRow) => void>();
  const refresh = vi.fn<() => void>();
  const read: PolledRead<DocumentRow> = {
    data: undefined,
    readAt: null,
    failure: null,
    isValidating: false,
    refresh,
    set,
  };
  return { read, set, refresh };
}

/** `data` 를 읽은 값으로 가진 가짜. 다시 그릴 때마다 새 값을 넣어 문서의 상태가 달라지는 것을 흉내 낸다. */
function readWith(data: DocumentRow): PolledRead<DocumentRow> {
  return { ...stubRead().read, data };
}

describe("useReingestDocument", () => {
  const FAILED = documentRow({
    id: ID,
    overall_status: "failed",
    overall_error_code: "parse_timeout",
    indexes: [],
  });
  const WAITING = documentRow({ id: ID, overall_status: "waiting", indexes: [] });

  /** 다시 수집 요청에 409 로 답하게 하고, 훅이 첫 읽은 값 `FAILED` 로 그 요청을 한 번 보낸 상태에서 시작한다. */
  async function rejected(code: Parameters<typeof problem>[0]) {
    signedIn();
    network.use(
      http.post(api("/admin/documents/:id/reingest"), () =>
        HttpResponse.json(problem(code, "다시 수집할 수 없다", 409), {
          status: 409,
          headers: { "content-type": "application/problem+json" },
        }),
      ),
    );
    const view = renderHook(({ read }) => useReingestDocument(ID, read), {
      initialProps: { read: readWith(FAILED) },
    });
    await act(async () => {
      await view.result.current.run();
    });
    return view;
  }

  test("거절된 뒤 문서의 상태가 달라지면 그 실패를 걷고, 다시 실패해도 되살리지 않는다", async () => {
    const { result, rerender } = await rejected("document_not_retryable");
    expect(result.current.failure).not.toBeNull();

    // 다른 운영자가 먼저 눌러 문서가 대기로 바뀌었다.
    rerender({ read: readWith(WAITING) });
    expect(result.current.failure).toBeNull();

    // 그 수집이 실패해 문서가 다시 실패 상태가 되어도, 이 시도의 낡은 실패는 돌아오지 않는다.
    rerender({ read: readWith(FAILED) });
    expect(result.current.failure).toBeNull();
  });

  test("걷힌 뒤 새 상태에서 다시 눌러 거절되면 그 실패는 서고, 그 상태가 이어지는 동안 남는다", async () => {
    const SKIPPED = documentRow({
      id: ID,
      overall_status: "skipped",
      skip_reason: "encrypted",
      indexes: [],
    });
    const { result, rerender } = await rejected("document_not_retryable");

    // 다른 운영자가 눌러 대기가 되었다가 건너뜀으로 끝났다. 낡은 실패는 이미 걷혔다.
    rerender({ read: readWith(WAITING) });
    rerender({ read: readWith(SKIPPED) });
    expect(result.current.failure).toBeNull();

    // 건너뜀 상태에서 다시 눌러 거절된다. 이 실패는 건너뜀에 딸려 서야 하므로, 요청을 보낼 때의 상태가 `FAILED` 로 굳어 있으면 곧바로 걷힌다.
    await act(async () => {
      await result.current.run();
    });
    expect(result.current.failure).not.toBeNull();
  });

  test("거절된 뒤에도 문서의 상태가 그대로면 실패를 남긴다", async () => {
    const { result, rerender } = await rejected("source_deleted");
    expect(result.current.failure).not.toBeNull();

    // 문서를 다시 읽었지만 여전히 실패다. 거절의 까닭은 그대로 유효하다.
    rerender({ read: readWith(FAILED) });
    expect(result.current.failure).not.toBeNull();
  });

  test("같은 틱에 겹친 두 호출은 요청 하나만 보내고 둘째는 false 를 돌려준다", async () => {
    signedIn();
    let posts = 0;
    let release: () => void = () => undefined;
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    network.use(
      http.post(api("/admin/documents/:id/reingest"), async () => {
        posts += 1;
        await gate;
        return HttpResponse.json(
          {
            document: documentRow({ id: ID, overall_status: "waiting", indexes: [] }),
            job_id: "0190f2c1-0000-7000-8000-0000000000bb",
          },
          { status: 202 },
        );
      }),
    );
    const { read, set } = stubRead();
    const { result } = renderHook(() => useReingestDocument(ID, read));

    let results: boolean[] = [];
    await act(async () => {
      const both = Promise.all([result.current.run(), result.current.run()]);
      release();
      results = await both;
    });

    expect(posts).toBe(1);
    expect(results).toEqual([true, false]);
    expect(set).toHaveBeenCalledTimes(1);
  });

  test("끝난 뒤에는 다시 보낼 수 있다", async () => {
    signedIn();
    let posts = 0;
    network.use(
      http.post(api("/admin/documents/:id/reingest"), () => {
        posts += 1;
        return HttpResponse.json(
          {
            document: documentRow({ id: ID, overall_status: "waiting", indexes: [] }),
            job_id: "0190f2c1-0000-7000-8000-0000000000bb",
          },
          { status: 202 },
        );
      }),
    );
    const { read } = stubRead();
    const { result } = renderHook(() => useReingestDocument(ID, read));

    await act(async () => {
      await result.current.run();
    });
    await act(async () => {
      await result.current.run();
    });

    expect(posts).toBe(2);
    expect(result.current.pending).toBe(false);
  });
});
