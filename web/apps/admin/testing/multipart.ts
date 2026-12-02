// 멀티파트 몸을 MSW 로 받는 시험의 도우미. jsdom 이 세운 FormData, Blob, File 은 Node 의 fetch(undici)가 알아보지 못한다
// (몸이 `[object FormData]` 글자로 가거나 읽다가 죽는다). 파일 올리기를 시험하는 파일이 이 함수를 부르면 그 파일에서만 세 이름을
// Node 의 것으로 바꾸고 파일이 끝나면 되돌린다. 모든 시험에 걸지 않는 까닭은 로그인 칸처럼 `new FormData(form)` 으로 DOM 의 폼을
// 읽는 화면이 jsdom 의 FormData 를 써야 하기 때문이다. Node 의 FormData 는 이름이 따로 나오지 않아 `Response` 가 만든 것의
// 생성자를 쓴다.

import { Blob as NodeBlob, File as NodeFile } from "node:buffer";
import { afterAll, beforeAll, vi } from "vitest";

export function useNodeMultipart(): void {
  beforeAll(async () => {
    const nodeFormData = (await new Response(new URLSearchParams()).formData()).constructor;
    vi.stubGlobal("FormData", nodeFormData);
    vi.stubGlobal("Blob", NodeBlob);
    vi.stubGlobal("File", NodeFile);
  });

  afterAll(() => {
    vi.unstubAllGlobals();
  });
}
