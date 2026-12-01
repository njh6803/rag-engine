import type { Metadata } from "next";
import { LoginPage } from "../../components/pages/LoginPage";

export const metadata: Metadata = {
  title: "로그인",
};

export default function Page() {
  return <LoginPage />;
}
