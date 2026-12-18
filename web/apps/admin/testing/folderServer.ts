// 원천을 만들고 고치는 화면 시험의 가짜 서버(MSW 처리기, 티켓 20). 폴더 목록은 경로마다 시험이 정한 응답을 돌려주고, 화면이 보낸
// 요청의 질의와 본문을 남겨 본다. 응답 본문은 생성 타입의 값이라 계약이 바뀌면 컴파일에서 깨진다.

import type { components } from "@rag-engine/api-client";
import { http, HttpResponse } from "msw";
import type { FolderList, Group } from "../api/folders";
import type { Source } from "../api/sources";
import { aGroupId } from "./ids";
import { api, network, problem } from "./network";
import type { Call } from "./sourceServer";
import { aSource } from "./sources";

/** 화면이 폴더 목록을 읽으며 보낸 질의. */
export interface FolderRead {
  readonly path: string;
  readonly forSource: string | null;
}

export interface FolderServer {
  readonly reads: FolderRead[];
}

/** 경로마다 응답을 정한다. 정하지 않은 경로는 404 `folder_not_found` 다. */
export function serveFolders(tree: Readonly<Record<string, FolderList>>): FolderServer {
  const reads: FolderRead[] = [];
  network.use(
    http.get(api("/admin/source-folders"), ({ request }) => {
      const query = new URL(request.url).searchParams;
      const path = query.get("path") ?? "";
      reads.push({ path, forSource: query.get("for_source") });
      const found = tree[path];
      return found === undefined
        ? HttpResponse.json(problem("folder_not_found", "폴더가 없습니다", 404), { status: 404 })
        : HttpResponse.json(found);
    }),
  );
  return { reads };
}

/** 부모 폴더를 읽지 못해 폴더 목록 읽기가 모두 503 `source_unreadable` 로 실패한다. */
export function failFolders(): void {
  network.use(
    http.get(api("/admin/source-folders"), () =>
      HttpResponse.json(problem("source_unreadable", "읽을 수 없습니다", 503), { status: 503 }),
    ),
  );
}

/** 그룹 목록. UUID 는 이름에서 정한다(`aGroupId`). 기본 그룹은 `defaultName` 이고 적지 않으면 첫 이름이다. */
export function serveGroups(
  names: readonly string[],
  defaultName: string | undefined = names[0],
): void {
  const groups: Group[] = names.map((name) => ({
    id: aGroupId(name),
    name,
    description: "",
    is_default: name === defaultName,
  }));
  network.use(http.get(api("/admin/groups"), () => HttpResponse.json({ groups })));
}

/** 놓아 줄 때까지 응답을 붙잡아 두는 문. 요청이 겹치는 순서를 시험이 정한다. */
export function aGate(): { readonly wait: Promise<void>; readonly release: () => void } {
  let release: () => void = () => undefined;
  const wait = new Promise<void>((resolve) => {
    release = resolve;
  });
  return { wait, release };
}

/** 문이 열린 뒤 늦게 온 응답을 화면이 다 처리할 만큼 기다린다. */
export function settle(): Promise<void> {
  return new Promise((resolve) => {
    setTimeout(resolve, 100);
  });
}

type Check = components["schemas"]["ConnectionCheckResponse"];

interface Edits {
  /** 만들기(POST) 응답. 정하지 않으면 요청 본문대로 만든 원천이다. */
  readonly created?: Source;
  /** 고치기(PATCH) 뒤에 돌려줄 원천. 정하지 않으면 지금 원천에 본문을 입힌 것이다. */
  readonly updated?: (body: Record<string, unknown>) => Source;
  /** 연결 확인(POST) 응답. */
  readonly check?: Check;
}

/** 원천을 만들고 고치고 연결을 확인하는 쓰기 요청을 받아 적는다. 다르게 답할 시험은 뒤에 `network.use` 로 덮는다. */
export function serveEdits(edits: Edits = {}): Call[] {
  const calls: Call[] = [];
  const record = async (request: Request): Promise<Record<string, unknown>> => {
    const body: unknown = await request.json();
    calls.push({ method: request.method, path: new URL(request.url).pathname, body });
    return typeof body === "object" && body !== null
      ? Object.fromEntries(Object.entries(body))
      : {};
  };
  network.use(
    http.post(api("/admin/sources"), async ({ request }) => {
      const body = await record(request);
      return HttpResponse.json(
        edits.created ?? aSource({ name: String(body["name"]), last_sync: null }),
        { status: 201 },
      );
    }),
    http.patch(api("/admin/sources/:name"), async ({ request }) => {
      const body = await record(request);
      return HttpResponse.json(edits.updated?.(body) ?? aSource());
    }),
    http.post(api("/admin/sources/:name/check"), ({ request }) => {
      calls.push({ method: "POST", path: new URL(request.url).pathname, body: null });
      return HttpResponse.json(edits.check ?? { ok: true, code: null });
    }),
  );
  return calls;
}
