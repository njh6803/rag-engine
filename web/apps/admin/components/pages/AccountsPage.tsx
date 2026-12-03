"use client";

// 운영자 계정 화면(`/accounts`, admin 명세 "계정 관리"). 시스템 관리자만 연다(권한 `manage_accounts`). 관리자가 주소로 열면
// 서버에 묻지 않고 "이 계정으로는 볼 수 없습니다" 한 줄만 보인다. 계정 목록은 30초마다 다시 읽고, 읽기가 실패하면 마지막 값을 둔
// 채 알림을 보인다. 계정의 이름과 로그인 유지 시간(`token_minutes`)은 화면 문(`AdminScreen`)이 읽은 계정에서 받는다.

import { setPasswordAddress, type Me } from "../../api/session";
import { accountActions, useAccounts } from "../../hooks/queries/accounts";
import { ReadFailureAlert } from "../molecules/ReadFailureAlert";
import { AccountList } from "../organisms/AccountList";
import { AdminScreen } from "./AdminScreen";

/** 시스템 관리자의 화면. 계정 목록은 이 단계만 읽을 수 있어서 이 부품이 설 때만 읽는다. */
function ConnectedAccounts({ me }: { readonly me: Me }) {
  const accounts = useAccounts();
  return (
    <AccountList
      accounts={accounts.data ?? null}
      reading={accounts.failure === null}
      notice={
        accounts.failure === null ? null : (
          <ReadFailureAlert
            since={accounts.failure.since}
            readAt={accounts.readAt}
            error={accounts.failure.error}
          />
        )
      }
      now={accounts.readAt ?? new Date()}
      currentName={me.name}
      tokenMinutes={me.token_minutes}
      actions={accountActions(accounts.refresh)}
      addressOf={setPasswordAddress}
      onRefresh={accounts.refresh}
    />
  );
}

export function AccountsPage() {
  return (
    <AdminScreen current="accounts">
      {(me) =>
        me.tier === "system_admin" ? (
          <ConnectedAccounts me={me} />
        ) : (
          <p className="text-body text-text-muted">이 계정으로는 볼 수 없습니다</p>
        )
      }
    </AdminScreen>
  );
}
