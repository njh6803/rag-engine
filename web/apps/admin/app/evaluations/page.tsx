import type { Metadata } from "next";
import { EvaluationsPage } from "../../components/pages/EvaluationsPage";

export const metadata: Metadata = {
  title: "검색 평가",
};

export default function Page() {
  return <EvaluationsPage />;
}
