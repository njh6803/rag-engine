import type { Metadata } from "next";
import { SourceCreatePage } from "../../components/pages/SourceCreatePage";

export const metadata: Metadata = {
  title: "원천 만들기",
};

export default function Page() {
  return <SourceCreatePage />;
}
