import type { Metadata } from "next";
import { SearchTestPage } from "../../components/pages/SearchTestPage";

export const metadata: Metadata = {
  title: "검색 시험",
};

export default function Page() {
  return <SearchTestPage />;
}
