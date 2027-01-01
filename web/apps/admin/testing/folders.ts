// 폴더 고르기 시험과 견본이 쓰는 서버 응답의 틀(티켓 20). 생성 타입으로 적어 계약이 바뀌면 컴파일에서 깨진다. 가짜 서버(MSW)는
// 끌고 오지 않아 견본도 이 파일을 쓸 수 있다. 서버 쪽은 `folderServer.ts` 에 있다.

import type { Folder, FolderList } from "../api/folders";

/** 폴더 하나. 기본은 아무도 쓰지 않아 고를 수 있는 폴더다. */
export function aFolder(name: string, overrides: Partial<Folder> = {}): Folder {
  return {
    name,
    path: name,
    selectable: true,
    used_by: null,
    contains_used: false,
    ...overrides,
  };
}

/** 폴더 목록 한 단계의 응답. */
export function aFolderList(
  path: string,
  folders: readonly Folder[],
  truncated = false,
): FolderList {
  return { path, source_folders: [...folders], truncated };
}
