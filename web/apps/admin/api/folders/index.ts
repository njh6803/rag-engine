// 서버 폴더 목록과 그룹 이름 목록을 부르는 자리(admin 명세 "폴더 목록", "화면이 쓰는 조회", 티켓 09, 20). 요청 함수는 성공하면
// 값을 돌려주고 실패하면 `RequestFailure` 를 던진다. 폴더 목록의 `path` 는 서버의 요청 로그에 실리지 않지만 중계가 서버에 닿지
// 못할 때의 오류 줄에는 실릴 수 있어, 화면은 이 값을 주소의 질의로만 보낸다(명세 "로그").

import type { components } from "@rag-engine/api-client";
import { failureOf, unreachable } from "../failure";
import { adminClient } from "../session";

export type FolderList = components["schemas"]["SourceFolderListResponse"];
export type Folder = components["schemas"]["SourceFolderResponse"];
export type Group = components["schemas"]["GroupResponse"];

/**
 * 부모 폴더 아래 한 단계의 폴더 목록. `path` 가 빈 글자이면 부모 폴더 자신이다. `forSource` 에 적은 원천은 쓰는 것으로 세지
 * 않으므로, 그 원천의 폴더를 고칠 때 자기 폴더가 막히지 않는다.
 */
export async function readFolders(path: string, forSource: string | null): Promise<FolderList> {
  const { data, error, response } = await adminClient()
    .GET("/api/v1/admin/source-folders", {
      params: { query: { path, ...(forSource === null ? {} : { for_source: forSource }) } },
    })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data;
}

/** 원천 만들기 창의 그룹 칸이 고를 그룹 이름들. */
export async function readGroups(): Promise<readonly Group[]> {
  const { data, error, response } = await adminClient()
    .GET("/api/v1/admin/groups")
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data.groups;
}
