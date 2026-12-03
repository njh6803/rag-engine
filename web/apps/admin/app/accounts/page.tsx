import type { Metadata } from "next";
import { AccountsPage } from "../../components/pages/AccountsPage";

export const metadata: Metadata = {
  title: "운영자 계정",
};

export default function Page() {
  return <AccountsPage />;
}
