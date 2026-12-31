import type { Metadata } from "next";
import { EvaluationComparePage } from "../../../components/pages/EvaluationComparePage";

export const metadata: Metadata = {
  title: "검색 평가",
};

export default function Page() {
  return <EvaluationComparePage />;
}
