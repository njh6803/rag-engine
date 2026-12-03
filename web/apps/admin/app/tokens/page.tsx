import type { Metadata } from "next";
import { TokensPage } from "../../components/pages/TokensPage";

export const metadata: Metadata = {
  title: "토큰",
};

export default function Page() {
  return <TokensPage />;
}
