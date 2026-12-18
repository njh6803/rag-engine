// 그룹 화면 시험의 가짜 서버(MSW 처리기). 시험이 서버가 든 그룹을 값으로 정하고, 화면이 보낸 쓰기 요청을 `calls` 에 남겨 본다.
// 서버처럼 만들면 목록에 더하고, 고치면 칸을 바꾸고, 지우면 목록에서 뺀다. 이름이 겹치면 409 `group_name_taken`, 기본 그룹을
// 지우면 409 `group_protected`, 문서나 원천이 남은 그룹을 지우면 409 `group_not_empty` 로 수 넷과 날짜를 본문에 싣는다. 본문은
// 모두 생성 타입의 값이라 계약이 바뀌면 컴파일에서 깨진다. 다르게 답할 시험은 뒤에 `network.use` 로 덮는다.

import { http, HttpResponse } from "msw";
import type { Group, GroupDetail } from "../api/groups";
import { aGroupDetail } from "./groups";
import { api, network, problem } from "./network";
import type { Call } from "./sourceServer";

export interface GroupServer {
  /** 화면이 보낸 쓰기 요청들(읽기는 세지 않는다). */
  readonly calls: Call[];
  /** 지금 서버가 든 그룹들(차례대로). */
  readonly groups: () => readonly GroupDetail[];
  /** 그룹 하나 읽기(`GET /admin/groups/{id}`)의 수. */
  readonly detailReads: () => number;
}

/** 목록의 한 줄. 목록은 삭제 창이 쓰는 수와 날짜를 싣지 않는다. */
function summaryOf(detail: GroupDetail): Group {
  return {
    id: detail.id,
    name: detail.name,
    description: detail.description,
    is_default: detail.is_default,
    knowledge_bases: detail.knowledge_bases,
    document_count: detail.document_count,
    source_count: detail.source_count,
  };
}

/** 앞뒤 공백을 뗀 글자가 모두 같은 이름인가. 대소문자는 가린다(`Sales` 와 `sales` 는 다른 이름이다. 서버의 겹침 판정과 같다). */
function sameName(left: string, right: string): boolean {
  return left.trim() === right.trim();
}

function fieldsIn(body: unknown): { name?: string; description?: string } {
  if (typeof body !== "object" || body === null) {
    return {};
  }
  const name: unknown = Reflect.get(body, "name");
  const description: unknown = Reflect.get(body, "description");
  return {
    ...(typeof name === "string" ? { name } : {}),
    ...(typeof description === "string" ? { description } : {}),
  };
}

/** 그룹을 읽고 만들고 고치고 지우는 서버. 정하지 않은 UUID 의 읽기, 고치기, 지우기는 404 `group_not_found` 다. */
export function serveGroupsApi(initial: readonly GroupDetail[]): GroupServer {
  const calls: Call[] = [];
  let current: readonly GroupDetail[] = initial;
  let detailReads = 0;
  const notFound = HttpResponse.json(problem("group_not_found", "그룹이 없습니다", 404), {
    status: 404,
  });
  const find = (id: unknown): GroupDetail | undefined => current.find((group) => group.id === id);
  const record = (request: Request, body: unknown): void => {
    calls.push({ method: request.method, path: new URL(request.url).pathname, body });
  };

  network.use(
    http.get(api("/admin/groups"), () => HttpResponse.json({ groups: current.map(summaryOf) })),
    http.get(api("/admin/groups/:id"), ({ params }) => {
      detailReads += 1;
      const found = find(params["id"]);
      return found === undefined ? notFound : HttpResponse.json(found);
    }),
    http.post(api("/admin/groups"), async ({ request }) => {
      const body: unknown = await request.json();
      record(request, body);
      const fields = fieldsIn(body);
      const name = fields.name?.trim() ?? "";
      if (current.some((group) => sameName(group.name, name))) {
        return HttpResponse.json(problem("group_name_taken", "같은 이름이 있습니다", 409), {
          status: 409,
        });
      }
      const created = aGroupDetail(name, { description: fields.description ?? "" });
      current = [...current, created];
      return HttpResponse.json(created, { status: 201 });
    }),
    http.patch(api("/admin/groups/:id"), async ({ request, params }) => {
      const body: unknown = await request.json();
      record(request, body);
      const found = find(params["id"]);
      if (found === undefined) {
        return notFound;
      }
      const fields = fieldsIn(body);
      if (
        fields.name !== undefined &&
        current.some((group) => group.id !== found.id && sameName(group.name, fields.name ?? ""))
      ) {
        return HttpResponse.json(problem("group_name_taken", "같은 이름이 있습니다", 409), {
          status: 409,
        });
      }
      const changed: GroupDetail = {
        ...found,
        ...(fields.name === undefined ? {} : { name: fields.name.trim() }),
        ...(fields.description === undefined ? {} : { description: fields.description }),
      };
      current = current.map((group) => (group.id === found.id ? changed : group));
      return HttpResponse.json(changed);
    }),
    http.delete(api("/admin/groups/:id"), ({ request, params }) => {
      record(request, null);
      const found = find(params["id"]);
      if (found === undefined) {
        return notFound;
      }
      if (found.is_default) {
        return HttpResponse.json(problem("group_protected", "기본 그룹입니다", 409), {
          status: 409,
        });
      }
      const left =
        found.document_count +
        found.deleted_document_count +
        found.source_count +
        found.deleted_source_count;
      if (left > 0) {
        return HttpResponse.json(
          {
            ...problem("group_not_empty", "그룹이 비어 있지 않습니다", 409),
            document_count: found.document_count,
            deleted_document_count: found.deleted_document_count,
            source_count: found.source_count,
            deleted_source_count: found.deleted_source_count,
            retention_ends_at: found.retention_ends_at,
          },
          { status: 409 },
        );
      }
      current = current.filter((group) => group.id !== found.id);
      return new HttpResponse(null, { status: 204 });
    }),
  );
  return { calls, groups: () => current, detailReads: () => detailReads };
}
