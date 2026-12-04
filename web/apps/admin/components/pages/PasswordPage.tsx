"use client";

// 내 비밀번호 바꾸기 화면(`/password`, admin 명세 "비밀번호 링크와 내 비밀번호 바꾸기"). 계정 자리의 메뉴("비밀번호
// 바꾸기")로 열고 탐색의 어느 항목에도 들지 않는다. 누구나 자기 비밀번호를 바꿀 수 있다. 계정의 이름과 "길어야 N분 안에
// 끊깁니다"의 N(`token_minutes`)은 화면 문(`AdminScreen`)이 읽은 계정에서 받는다. 같은 읽기를 이 화면이 한 번 더 하지 않는다.

import type { Me } from "../../api/session";
import { useChangePassword } from "../../hooks/queries/session";
import { ChangePasswordForm } from "../organisms/ChangePasswordForm";
import { AdminScreen } from "./AdminScreen";

function Content({ me }: { readonly me: Me }) {
  const attempt = useChangePassword();
  return (
    <ChangePasswordForm
      name={me.name}
      state={attempt}
      tokenMinutes={me.token_minutes}
      onSubmit={attempt.submit}
    />
  );
}

export function PasswordPage() {
  return <AdminScreen current={null}>{(me) => <Content me={me} />}</AdminScreen>;
}
