// 운영자 계정의 훅(admin 명세 "계정 관리", 티켓 11). 읽기는 `usePolledRead` 로 30초마다 다시 읽고, 쓰기는 응답 뒤에 읽기를 바로
// 다시 해 화면이 서버의 값을 따라가게 한다. 컴포넌트는 요청 함수를 직접 부르지 않고 이 훅을 쓴다. 이 훅들은 로그인한 화면 안에서만
// 선다(`AdminScreen` 이 "지금 누구인지"를 읽은 뒤에 그린다). 계정 목록은 시스템 관리자만 읽을 수 있어서(권한 `manage_accounts`)
// 이 훅은 시스템 관리자의 화면에서만 부른다.

import {
  createAccount,
  disableAccount,
  enableAccount,
  issueLink,
  readAccounts,
  unlockAccount,
  type AccountCreation,
  type AccountRow,
  type IssuedLink,
} from "../../../api/accounts";
import { type PolledRead, usePolledRead } from "../../usePolledRead";

export const accountKeys = {
  list: () => ["accounts"] as const,
};

/** 계정 목록(비활성 계정도 든다). 읽기가 실패해도 마지막으로 읽은 목록을 그대로 둔다. */
export function useAccounts(): PolledRead<readonly AccountRow[]> {
  return usePolledRead(accountKeys.list(), readAccounts);
}

/** 계정 화면의 쓰기 다섯. 응답이 오면(실패해도) 목록을 바로 다시 읽고, 실패는 그대로 던진다. */
export interface AccountActions {
  readonly create: (name: string) => Promise<AccountCreation>;
  readonly issueLink: (name: string) => Promise<IssuedLink>;
  readonly enable: (name: string) => Promise<void>;
  readonly disable: (name: string) => Promise<void>;
  readonly unlock: (name: string) => Promise<void>;
}

/** 쓰기 다섯을 만든다. `reload` 는 목록을 바로 다시 읽는 함수(`useAccounts().refresh`)다. */
export function accountActions(reload: () => void): AccountActions {
  async function after<T>(request: () => Promise<T>): Promise<T> {
    try {
      return await request();
    } finally {
      reload();
    }
  }
  return {
    create: (name) => after(() => createAccount(name)),
    issueLink: (name) => after(() => issueLink(name)),
    enable: (name) => after(() => enableAccount(name)),
    disable: (name) => after(() => disableAccount(name)),
    unlock: (name) => after(() => unlockAccount(name)),
  };
}
