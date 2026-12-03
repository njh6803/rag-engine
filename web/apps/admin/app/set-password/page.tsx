import type { Metadata } from "next";
import { SetPasswordPage } from "../../components/pages/SetPasswordPage";

export const metadata: Metadata = {
  title: "비밀번호 정하기",
};

export default function Page() {
  return <SetPasswordPage />;
}
