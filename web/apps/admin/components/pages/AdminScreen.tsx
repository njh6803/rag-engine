"use client";

// 관리자 페이지의 한 화면이 서는 자리. 로그인한 계정을 읽은 뒤에야 틀(탐색과 계정 자리)과 그 화면의 내용이 선다. 화면마다 이
// 문을 지난다. 로그인 여부는 쿠키가 HttpOnly 라 화면이 직접 알 수 없고, "지금 누구인지"(`GET /api/v1/auth/me`)를 읽어서만 안다.
// 쿠키가 없거나 끝났으면 요청 함수 아래의 갱신 규칙(`api/session`)이 갱신하고, 갱신까지 실패하면 로그인 화면으로 보낸다. 그래서
// 이 문은 읽는 동안 틀만 세우고 본문을 비워 둔다.
//
// 그 읽기를 30초마다 되풀이한다(`hooks/usePolledRead`). 읽기가 실패하면 마지막으로 읽은 계정과 본문을 그대로 둔 채 화면
// 위에 알림을 보인다. 한 번도 읽지 못한 채 실패했으면 틀과 알림만 선다.
//
// "확인 필요"(일정으로 돈 평가의 떨어짐과 실패)가 있으면 메뉴의 "검색 평가"에 경고 세모를 붙인다. 읽는 길은 `attention` 이
// 고른다(`hooks/queries/evaluations/attention.ts`).
//
// pages 가 계정의 값(이름, 단계)을 읽어 organisms 에 props 로 넘긴다. organisms 는 요청 함수와 서버의 값을 읽는 훅을 가져오지 않는다. 메뉴를 여닫는 것 같은 화면
// 동작의 훅(`usePopupMenu`)은 쓴다.
//
// 앱의 전역 CSS(디자인 토큰 CSS 를 들인 것)는 `app/layout.tsx` 가 싣고, 글꼴 CSS 는 로그인 없이 열리는 화면(`LoginPage`)과
// 이 문이 각각 싣는다(`styles/admin.css` 의 머리 주석).

import "@rag-engine/ui/fonts.css";
import { type ReactNode, useState } from "react";
import { describeFailure } from "../../api/failure";
import type { Me } from "../../api/session";
import { useBackupNavigationWarning } from "../../hooks/queries/backups";
import {
  AttentionContext,
  AttentionRefreshContext,
  AttentionReportContext,
  useAttentionRead,
} from "../../hooks/queries/evaluations/attention";
import { useLogOut, useMe } from "../../hooks/queries/session";
import { FailureAlert } from "../molecules/FailureAlert";
import { ReadFailureAlert } from "../molecules/ReadFailureAlert";
import { AccountMenu } from "../organisms/AccountMenu";
import { AdminNav, type Section } from "../organisms/AdminNav";
import { AdminFrame } from "../templates/AdminFrame";

interface AdminScreenProps {
  /** 지금 화면이 든 탐색 항목. 어느 항목에도 들지 않는 화면이면 null 이다. */
  readonly current: Section | null;
  /**
   * "확인 필요"를 읽는 길. 기본은 화면을 열 때 한 번(`once`)이다. 목록을 보이는 화면은 30초마다(`watch`), 자기 응답에 항목이
   * 실려 오는 화면은 읽지 않고 화면이 알려 준다(`reported`).
   */
  readonly attention?: "once" | "watch" | "reported";
  /**
   * 본문. 계정의 값(올릴 수 있는 파일의 상한 같은 것)이 필요한 화면은 함수를 넘긴다. 함수는 계정을 읽은 뒤에만 불리고, 읽는
   * 동안과 읽지 못한 채일 때는 불리지 않는다.
   */
  readonly children: ReactNode | ((me: Me) => ReactNode);
}

export function AdminScreen({ current, attention = "once", children }: AdminScreenProps) {
  const me = useMe();
  const logOut = useLogOut();
  // 계정 줄과 시스템 줄과 백업 줄은 시스템 관리자의 탐색에만 선다. 계정을 읽기 전에는 보이지 않는다. 백업 줄의 경고 세모는 틀이 뜰 때 백업
  // 상태를 한 번 읽어 정하고 스스로 다시 읽지 않는다. 시스템 관리자가 아니면 그 경로를 부르지 않는다.
  const systemAdmin = me.data?.tier === "system_admin";
  const backupWarning = useBackupNavigationWarning(systemAdmin);
  const read = useAttentionRead({
    enabled: me.data !== undefined && attention !== "reported",
    watch: attention === "watch",
  });
  const [reported, setReported] = useState(false);
  const flagged = attention === "reported" ? reported : (read.data?.length ?? 0) > 0;
  const nav = (
    <AdminNav
      current={current}
      showAccounts={systemAdmin}
      showSystem={systemAdmin}
      showBackups={systemAdmin}
      backupWarning={backupWarning}
      evaluationWarning={flagged}
    />
  );

  if (me.data === undefined) {
    if (me.failure === null) {
      // 읽는 중이거나 갱신하는 중이다. 틀만 서고 본문은 비운다.
      return <AdminFrame nav={nav} />;
    }
    // 한 번도 읽지 못한 채 서버에 닿지 못했거나 서버가 오류를 냈다. 로그인하지 않은 것(401)이면 규칙이 로그인 화면으로
    // 보내므로 옮겨 가는 동안만 이 알림이 보인다.
    const { message, requestId } = describeFailure(me.failure.error);
    return (
      <AdminFrame nav={nav}>
        <FailureAlert
          title="로그인한 계정을 읽지 못했습니다"
          message={message}
          requestId={requestId}
        />
      </AdminFrame>
    );
  }
  return (
    <AdminFrame
      nav={nav}
      account={
        <AccountMenu
          name={me.data.name}
          tier={me.data.tier}
          pending={logOut.pending}
          failed={logOut.failed}
          onLogOut={logOut.submit}
        />
      }
    >
      {me.failure === null ? null : (
        <ReadFailureAlert since={me.failure.since} readAt={me.readAt} error={me.failure.error} />
      )}
      <AttentionRefreshContext value={read.refresh}>
        <AttentionReportContext value={setReported}>
          <AttentionContext value={read}>
            {typeof children === "function" ? children(me.data) : children}
          </AttentionContext>
        </AttentionReportContext>
      </AttentionRefreshContext>
    </AdminFrame>
  );
}
