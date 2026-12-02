import type { Metadata } from "next";
import { PasswordPage } from "../../components/pages/PasswordPage";

export const metadata: Metadata = {
  title: "비밀번호 바꾸기",
};

export default function Page() {
  return <PasswordPage />;
}
