// 화면을 그린다. SWR 캐시를 그릴 때마다 새로 두어 앞 시험이 읽은 값이 다음 시험에 남지 않는다(`provider`). 한 시험 안에서 화면을
// 옮겨 다니는 운영자를 재려면 캐시 하나를 여러 번의 그리기에 넘긴다. 실제 앱에서 화면을 옮겨도 SWR 의 캐시는 하나로 남는다.
//
// 읽기가 실패해도 SWR 이 스스로 다시 읽지 않게 한다(`shouldRetryOnError`). 기본은 몇 초 뒤부터 간격을 두 배씩 늘려 다시 읽는데, 그
// 순간이 시험 파일이 끝난 뒤에 걸리면 SWR 이 이미 사라진 `document` 를 읽다가 처리되지 않은 오류가 되어 시험 전체가 빨개진다
// (`render.test.tsx`). 시험은 다시 읽기를 기다리지 않고, 관리 화면의 주기 읽기(`usePolledRead`)는 실패를 값으로 돌려줘 SWR 에게는
// 언제나 성공한 읽기라 이 설정과 관계없이 돈다.

import { render, type RenderResult } from "@testing-library/react";
import type { ReactElement } from "react";
import { type Cache, SWRConfig } from "swr";

export function renderPage(page: ReactElement, cache: Cache = new Map()): RenderResult {
  return render(
    <SWRConfig value={{ provider: () => cache, shouldRetryOnError: false }}>{page}</SWRConfig>,
  );
}
