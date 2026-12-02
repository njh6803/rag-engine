// 문서 하나를 다시 수집하는 훅(admin 17). 단추는 요청이 가는 동안 막히지만, 그 막힘은 다음 그림부터 서서 같은 틱에 겹친 두 번의
// 호출은 막지 못한다. 그래서 훅을 직접 불러, 겹친 호출이 요청 하나만 보내는지 본다. 화면에 닿는 동작은 `DocumentPage.test.tsx` 가 본다.

import { act, renderHook } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, test, vi } from "vitest";
import { documentRow } from "../../../testing/documents";
import { api, network } from "../../../testing/network";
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

describe("useReingestDocument", () => {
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
