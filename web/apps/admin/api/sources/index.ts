// 원천 화면이 서버의 원천 관리 API를 부르는 자리(admin 명세 "화면", 티켓 19). 요청 함수는 성공하면 값을 돌려주고 실패하면
// `RequestFailure` 를 던진다(응답을 받지 못한 것도 포함). 갱신 규칙은 클라이언트 아래(`api/session`)에 있어 여기서는 모른다.
// 클라이언트는 부를 때 만들어지므로 이 함수들은 SWR 의 읽기 함수나 이벤트 처리기에서만 부른다.

import type { components } from "@rag-engine/api-client";
import { failureOf, unreachable } from "../failure";
import { adminClient } from "../session";

export type Source = components["schemas"]["SourceResponse"];
export type SourceChange = components["schemas"]["SourceChangeResponse"];
export type SyncRecord = components["schemas"]["SyncRecordResponse"];

/**
 * 원천 목록. 지운 원천도 함께 읽는다. 지우는 중인 원천은 지움 표시가 서 있어도 진행을 보여야 하고, 어느 원천을 보일지는 화면이
 * 거른다.
 */
export async function readSources(): Promise<readonly Source[]> {
  const { data, error, response } = await adminClient()
    .GET("/api/v1/admin/sources", { params: { query: { include_deleted: true } } })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data.sources;
}

/** 원천 하나. 지운 원천도 읽힌다. */
export async function readSource(name: string): Promise<Source> {
  const { data, error, response } = await adminClient()
    .GET("/api/v1/admin/sources/{name}", { params: { path: { name } } })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data;
}

/** 그 원천의 동기화 기록. 최근 것부터다. */
export async function readSyncRecords(name: string): Promise<readonly SyncRecord[]> {
  const { data, error, response } = await adminClient()
    .GET("/api/v1/admin/sources/{name}/sync-records", { params: { path: { name } } })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data.sync_records;
}

/** 지금 동기화의 옵션. 둘 다 고르지 않으면 거짓이다. */
export interface SyncOptions {
  readonly reread: boolean;
  readonly applyEmpty: boolean;
}

/** 지금 동기화를 시작한다. 같은 원천의 동기화가 돌고 있으면 409 `sync_in_progress` 를 던진다. */
export async function startSync(name: string, options: SyncOptions): Promise<void> {
  const { error, response } = await adminClient()
    .POST("/api/v1/admin/sources/{name}/sync", {
      params: { path: { name } },
      body: { reread: options.reread, apply_empty: options.applyEmpty },
    })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (!response.ok) {
    throw failureOf(response.status, error);
  }
}

/** 도는 동기화 하나를 취소한다. 이미 끝났으면 409 `sync_not_running` 을 던진다. */
export async function cancelSync(name: string, recordId: string): Promise<void> {
  const { error, response } = await adminClient()
    .POST("/api/v1/admin/sources/{name}/sync-records/{record_id}/cancel", {
      params: { path: { name, record_id: recordId } },
    })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (!response.ok) {
    throw failureOf(response.status, error);
  }
}

/** 일정이 와도 동기화를 시작하지 않게 한다. */
export async function pauseSource(name: string): Promise<void> {
  const { error, response } = await adminClient()
    .POST("/api/v1/admin/sources/{name}/pause", { params: { path: { name } } })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (!response.ok) {
    throw failureOf(response.status, error);
  }
}

/** 일시 중지한 원천을 다시 시작한다. */
export async function resumeSource(name: string): Promise<void> {
  const { error, response } = await adminClient()
    .POST("/api/v1/admin/sources/{name}/resume", { params: { path: { name } } })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (!response.ok) {
    throw failureOf(response.status, error);
  }
}

export type ConnectionCheck = components["schemas"]["ConnectionCheckResponse"];

/**
 * 가져오는 원천(서버 폴더)을 만드는 값. 그룹은 고른 그룹의 UUID(`null` 이면 기본 그룹)이고 일정은 다섯 칸 표현식이다. 일정을
 * `null` 로 두면 일정이 없다.
 */
export interface NewFolderSource {
  readonly name: string;
  readonly folder: string;
  readonly group: string | null;
  readonly excludePatterns: readonly string[];
  readonly schedule: string | null;
}

/** 서버 폴더를 읽어 오는 원천을 만든다(201). 이름이 겹치면 409, 폴더가 다른 원천과 겹치면 409 `source_folder_overlap` 이다. */
export async function createFolderSource(input: NewFolderSource): Promise<Source> {
  const { data, error, response } = await adminClient()
    .POST("/api/v1/admin/sources", {
      body: {
        name: input.name,
        kind: "pull",
        connector: "server_path",
        config: { folder: input.folder },
        group: input.group,
        exclude_patterns: [...input.excludePatterns],
        schedule: input.schedule,
      },
    })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data;
}

/** 원천의 설정에서 바꿀 칸. 적은 칸만 고친다. 일정을 `null` 로 적으면 일정을 없앤다. */
export interface SourceSettingsChange {
  readonly folder?: string;
  readonly excludePatterns?: readonly string[];
  readonly schedule?: string | null;
  /** 옮겨 갈 그룹의 UUID. 저장하면 서버가 이 원천의 문서를 그 그룹으로 옮긴다. */
  readonly group?: string;
}

/** 원천의 폴더, 제외 패턴, 일정, 그룹을 고친다. 적지 않은 칸은 그대로다. */
export async function updateSource(source: Source, change: SourceSettingsChange): Promise<Source> {
  const { data, error, response } = await adminClient()
    .PATCH("/api/v1/admin/sources/{name}", {
      params: { path: { name: source.name } },
      body: {
        ...(change.folder === undefined
          ? {}
          : { config: { ...source.config, folder: change.folder } }),
        ...(change.excludePatterns === undefined
          ? {}
          : { exclude_patterns: [...change.excludePatterns] }),
        ...(change.schedule === undefined ? {} : { schedule: change.schedule }),
        ...(change.group === undefined ? {} : { group: change.group }),
      },
    })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data;
}

/** 저장해 둔 설정으로 폴더를 한 번 읽어 본다. 읽지 못해도 요청은 성공이고 `ok` 가 거짓이다. */
export async function checkSource(name: string): Promise<ConnectionCheck> {
  const { data, error, response } = await adminClient()
    .POST("/api/v1/admin/sources/{name}/check", { params: { path: { name } } })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data;
}

/** 원천을 지운다(202). 문서를 옮기는 일은 작업자가 뒤에서 한다. */
export async function deleteSource(name: string): Promise<void> {
  const { error, response } = await adminClient()
    .DELETE("/api/v1/admin/sources/{name}", { params: { path: { name } } })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (!response.ok) {
    throw failureOf(response.status, error);
  }
}

/** 지운 원천을 복구한다(202). 문서를 돌려놓는 일은 작업자가 뒤에서 한다. */
export async function restoreSource(name: string): Promise<void> {
  const { error, response } = await adminClient()
    .POST("/api/v1/admin/sources/{name}/restore", { params: { path: { name } } })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (!response.ok) {
    throw failureOf(response.status, error);
  }
}
