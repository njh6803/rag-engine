"use client";

// 대시보드(`/`). 이 티켓에서는 화면의 틀만 선다. 문서와 조각의 수, 원천의 마지막 동기화 같은 값은 대시보드를 짓는 티켓이 이
// 자리에 채운다.

import { AdminScreen } from "./AdminScreen";
import { ScreenHeader } from "../molecules/ScreenHeader";

export function DashboardPage() {
  return (
    <AdminScreen current="dashboard">
      <ScreenHeader title="대시보드" />
      <p className="text-body text-text-muted">이 화면은 아직 비어 있습니다.</p>
    </AdminScreen>
  );
}
